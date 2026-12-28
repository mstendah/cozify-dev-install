"""A debugging aid for pauses of the whole of Home Assistant: who holds the interpreter while the event loop waits.

OFF by default and not shown to users. It is switched on by setting ENABLED below to True or by the environment variable
COZIFY_STALL_WATCH=1 for the Home Assistant process. When it is on:
  - a small task on the event loop writes a time stamp every 100 ms;
  - a separate daemon thread (never the loop) looks at that time stamp every 100 ms. When it is older than LATE_S, the thread
    writes the stack of every thread to the log at warning level, at most once per MIN_GAP_S.
The thread only reads a number and writes to the log, so it cannot block the loop; if the loop is stuck for seconds the dump
shows what each thread was doing at that moment (the stack of the main thread is what is holding up the loop).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

_LOGGER = logging.getLogger(__name__)

ENABLED = False             # set True (or COZIFY_STALL_WATCH=1) to collect stack dumps of pauses
BEAT_S = 0.1                # the loop's time stamp, and how often the thread looks
LATE_S = 0.5                # a time stamp older than this is a pause
MIN_GAP_S = 60.0            # at most one dump per minute
MAX_CHARS = 12000           # a dump is cut at this size


def wanted() -> bool:
    return ENABLED or os.environ.get("COZIFY_STALL_WATCH", "") in ("1", "true", "yes")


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

    def start(self) -> None:
        self.last = self.clock()
        self._unsub = async_track_time_interval(self.hass, self._beat, timedelta(seconds=self.beat_s))
        self._thread = threading.Thread(target=self._run, name="cozify-stall-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._unsub:
            self._unsub()
            self._unsub = None

    def _beat(self, _now=None) -> None:
        self.last = self.clock()

    def check(self) -> bool:
        """One look from the watching thread: dump when the loop is late and the last dump is old enough."""
        now = self.clock()
        late = now - self.last
        if late <= self.late_s or now - self._last_dump < self.min_gap_s:
            return False
        self._last_dump = now
        self.dumps += 1
        names = {t.ident: t.name for t in threading.enumerate()}
        self.sink(dump(dict(sys._current_frames()), names, late))
        return True

    def _run(self) -> None:
        while not self._stop.wait(self.beat_s):
            try:
                self.check()
            except Exception:  # noqa: BLE001 - a debugging aid never raises
                _LOGGER.debug("stall watch failed", exc_info=True)
