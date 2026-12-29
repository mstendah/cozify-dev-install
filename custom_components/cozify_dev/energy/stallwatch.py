"""A debugging aid for pauses of the whole of Home Assistant: who holds the interpreter while the event loop waits.

OFF by default and not shown to users. It is switched on by setting ENABLED below to True or by the environment variable
COZIFY_STALL_WATCH=1 for the Home Assistant process, or (on a Home Assistant OS box, where no environment variable can be
set) by an empty file named `cozify_stall_watch` in the configuration folder (next to configuration.yaml), checked once when the
integration starts. Delete the file and restart to switch it off. When it is on:
  - a small task on the event loop writes a time stamp every 100 ms;
  - a separate daemon thread (never the loop) looks at that time stamp every 100 ms. When it is older than LATE_S, the thread
    writes the stack of every thread to the log at warning level, at most once per MIN_GAP_S.
The thread only reads a number and writes to the log, so it cannot block the loop; if the loop is stuck for seconds the dump
shows what each thread was doing at that moment (the stack of the main thread is what is holding up the loop).
"""
from __future__ import annotations

import gc
import logging
import os
import sys
import threading
import time
import traceback
from datetime import timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

_LOGGER = logging.getLogger(__name__)

ENABLED = False             # set True (or COZIFY_STALL_WATCH=1) to collect stack dumps of pauses
BEAT_S = 0.1                # the loop's time stamp, and how often the thread looks
LATE_S = 0.5                # a time stamp older than this is a pause
MIN_GAP_S = 60.0            # at most one dump per minute
MAX_CHARS = 12000           # a dump is cut at this size
GC_SLOW_S = 0.5             # a garbage collection that takes longer than this is logged (at most one line a minute)
TYPES_AT_S = 1800.0         # once, this long after start: what kinds of objects the interpreter holds (counted in the watching thread)
TYPES_TOP, MODULES_TOP = 40, 30
CENSUS_EVERY_S = 600.0      # the exact number of gc-tracked objects is counted at most this often (counting them takes time itself)


FLAG_FILE = "cozify_stall_watch"


def module_key(module: str | None) -> str:
    """The module a type belongs to, for counting: the top-level package, except that an integration stays apart
    (custom_components.<name>, homeassistant.components.<name>)."""
    parts = (module if isinstance(module, str) and module else "?").split(".")
    if parts[0] == "custom_components":
        return ".".join(parts[:2])
    if parts[0] == "homeassistant" and len(parts) > 2 and parts[1] == "components":
        return ".".join(parts[:3])
    return parts[0]


def type_census(objects=None) -> str:
    """One line: the gc-tracked objects by type (top TYPES_TOP) and by module (top MODULES_TOP), with how long counting took.
    Only type names and numbers: no references are followed and no value is read or logged."""
    t = time.perf_counter()
    by_type: dict[str, int] = {}
    by_module: dict[str, int] = {}
    total = 0
    for o in (gc.get_objects() if objects is None else objects):
        tp = type(o)
        mod = tp.__module__
        if not isinstance(mod, str):      # some types carry a descriptor here, not text
            mod = None
        key = f"{mod}.{tp.__qualname__}" if mod not in ("builtins", None) else tp.__qualname__
        by_type[key] = by_type.get(key, 0) + 1
        mk = module_key(mod)
        by_module[mk] = by_module.get(mk, 0) + 1
        total += 1
    top = lambda d, n: ", ".join(f"{k}={v}" for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:n])  # noqa: E731
    took = time.perf_counter() - t
    return (f"Object census (once, {took:.1f} s to count, {total} gc-tracked objects). By type: {top(by_type, TYPES_TOP)}. "
            f"By module: {top(by_module, MODULES_TOP)}.")


def wanted(hass: HomeAssistant | None = None) -> bool:
    if ENABLED or os.environ.get("COZIFY_STALL_WATCH", "") in ("1", "true", "yes"):
        return True
    try:
        return bool(hass is not None and os.path.exists(hass.config.path(FLAG_FILE)))
    except Exception:  # noqa: BLE001 - never fails the start
        return False


def dump(frames: dict[int, object], names: dict[int, str], late_s: float) -> str:
    """The text of one dump: every thread's stack, the main thread (the event loop) first."""
    main = threading.main_thread().ident
    out = [f"Home Assistant's event loop has not run for {late_s:.1f} s. Thread stacks now:"]
    for ident in sorted(frames, key=lambda i: (i != main, names.get(i, ""))):
        out.append(f"--- {names.get(ident, ident)}{' (event loop)' if ident == main else ''}")
        out.append("".join(traceback.format_stack(frames[ident])[-8:]).rstrip())
    return "\n".join(out)[:MAX_CHARS]


class StallWatch:
    def __init__(self, hass: HomeAssistant, *, late_s: float = LATE_S, beat_s: float = BEAT_S, min_gap_s: float = MIN_GAP_S,
                 clock=time.monotonic, sink=None) -> None:
        self.hass, self.late_s, self.beat_s, self.min_gap_s, self.clock = hass, late_s, beat_s, min_gap_s, clock
        self.sink = sink or (lambda text: _LOGGER.warning("%s", text))
        self.last = clock()
        self.dumps = 0
        self._last_dump = -1e12
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._unsub = None
        self.beat_thread = None
        self.gc_lines = 0
        self._gc_start: float | None = None
        self._gc_logged = -1e12
        self._pending_gc: str | None = None
        self._census_at = -1e12
        self._census_n: int | None = None
        self._census_took = 0.0
        self.started = clock()
        self.types_done = True   # the one-time object count has done its job (it took several seconds): off

    def start(self) -> None:
        self.last = self.started = self.clock()
        self._unsub = async_track_time_interval(self.hass, self._beat, timedelta(seconds=self.beat_s))
        self._thread = threading.Thread(target=self._run, name="cozify-stall-watch", daemon=True)
        self._thread.start()
        gc.callbacks.append(self._gc)           # only observes: no gc setting is changed

    def stop(self) -> None:
        self._stop.set()
        if self._gc in gc.callbacks:
            gc.callbacks.remove(self._gc)
        if self._unsub:
            self._unsub()
            self._unsub = None

    def _gc(self, phase: str, info: dict) -> None:
        """Called by the interpreter around every garbage collection: how long did it hold everything?"""
        try:
            if phase == "start":
                self._gc_start = self.clock()
                return
            started, self._gc_start = self._gc_start, None
            if started is None:
                return
            took, now = self.clock() - started, self.clock()
            if took > GC_SLOW_S and now - self._gc_logged >= self.min_gap_s and self._pending_gc is None:
                self._gc_logged = now
                self.gc_lines += 1
                # only remembered here: the watching thread writes the line (and counts the objects), never this callback
                self._pending_gc = (f"Garbage collection of generation {info.get('generation')} took {took:.1f} s "
                                    f"(collected {info.get('collected')}, uncollectable {info.get('uncollectable')}).")
        except Exception:  # noqa: BLE001 - a debugging aid never raises
            pass

    def census(self) -> str:
        """What the interpreter holds, for a pause line. Runs in the watching thread, never on the loop. The exact number of
        gc-tracked objects is counted at most every CENSUS_EVERY_S (the count takes time itself and holds the interpreter);
        the other figures are free to read. No gc setting is read for change or changed."""
        try:
            now = self.clock()
            if now - self._census_at >= CENSUS_EVERY_S:
                t = time.perf_counter()
                self._census_n = len(gc.get_objects())
                self._census_took = time.perf_counter() - t
                self._census_at = now
            stats = "; ".join(f"gen{i}: {g.get('collections')} runs, {g.get('collected')} collected" for i, g in enumerate(gc.get_stats()))
            return (f"gc-tracked objects {self._census_n} (counted in {self._census_took:.2f} s, {now - self._census_at:.0f} s ago); "
                    f"allocated blocks {sys.getallocatedblocks()}; pending per generation {gc.get_count()}; since start {stats}")
        except Exception:  # noqa: BLE001 - a debugging aid never raises
            return "gc figures not available"

    def _flush_gc(self) -> bool:
        text, self._pending_gc = self._pending_gc, None
        if not text:
            return False
        self.sink(f"{text} {self.census()}")
        return True

    @callback
    def _beat(self, _now=None) -> None:
        """Runs on the event loop (a callback, not a job on a worker thread): the time stamp is the loop's own."""
        self.beat_thread = threading.current_thread()
        self.last = self.clock()

    def check(self) -> bool:
        """One look from the watching thread: dump when the loop is late and the last dump is old enough."""
        flushed = self._flush_gc()
        now = self.clock()
        if not self.types_done and now - self.started >= TYPES_AT_S:
            self.types_done = True          # once only: counting holds the interpreter for a second or two
            try:
                self.sink(type_census())
            except Exception:  # noqa: BLE001  a failed count must be seen, and must never stop the watching
                _LOGGER.warning("Object census failed", exc_info=True)
        late = now - self.last
        if late <= self.late_s or now - self._last_dump < self.min_gap_s:
            return False
        self._last_dump = now
        self.dumps += 1
        names = {t.ident: t.name for t in threading.enumerate()}
        self.sink(dump(dict(sys._current_frames()), names, late) + "\n--- " + self.census())
        return True

    def _run(self) -> None:
        while not self._stop.wait(self.beat_s):
            try:
                self.check()
            except Exception:  # noqa: BLE001 - a debugging aid never raises
                _LOGGER.debug("stall watch failed", exc_info=True)
