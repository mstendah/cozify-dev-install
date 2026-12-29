"""'Test it': a short guided test that shows for certain whether a small load in the meter is a given appliance, the pure part.

The owner cannot know which consumption pattern belongs to which appliance, but the appliance can be made to change its draw
on purpose: a freezer on fast freeze runs its compressor without a pause, so the phase it sits on steps up by about the load's
own size and stays up. This watches the live phase readings through the steps of the test, one at a time:

  waiting   the load is running now (or the phase is not steady): wait for its pause; the test needs a quiet, steady phase
  ready     the load is in its pause and the phase has been steady for a few minutes: the owner switches the boost on and taps
  watching  after the tap: look for a step of about the load's size on that phase within WATCH_S
  holding   the step came: leave it on for the test length (a load that boosts runs without its usual pause)
  done      the verdict, in numbers: proven, no_change or unclear (with the reason)

No fixed limit in watts: the step has to stand out from the noise of the phase before the tap (three times its spread, never
under FLOOR_W, and at least half the load's size). A phase too noisy to see a step of this size ends as unclear, not as a guess.
Nothing here names an appliance by itself without the measured step.
"""
from __future__ import annotations

import json
import statistics
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "nilm" / "library" / "test_it.json"

FLOOR_W = 12.0              # the smallest step that is ever believed
SPREAD_K = 3.0              # a step is this many times the noise of the phase before the tap
HALF = 0.5                  # ... and at least this part of the load's own size
STEADY_S = 120.0            # the phase must have been steady this long (in the load's pause) before the owner acts
BASE_S = 120.0              # the quiet the step is measured against
CONFIRM = 2                 # readings in a row beyond the limit
WATCH_S = 120.0             # the step has to come within this long after the tap
LOW_S = 90.0                # back down this long during the hold: the boost is not what moved the phase
SIZE_LO, SIZE_HI = 0.5, 1.8  # the seen step compared with the load's size
EXPIRE_S = 1800.0           # a test ends by itself this long after the tap
MIN_PROOF_S = 600.0         # stopped early: at least this long without a pause still proves it
MAX_READINGS = 1500

WAITING, READY, WATCHING, HOLDING = "waiting", "ready", "watching", "holding"
DONE, CANCELLED = "done", "cancelled"
FINAL = (DONE, CANCELLED)
PROVEN, NO_CHANGE, UNCLEAR = "proven", "no_change", "unclear"


@lru_cache(maxsize=1)
def _data() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def info(kind: str | None, language: str = "en") -> dict | None:
    """The test of a kind of appliance in the owner's language (None: this kind has no test)."""
    k = (_data().get("kinds") or {}).get(kind or "")
    if not k or kind == "generic":
        return None
    pick = lambda d: (d or {}).get(language) or (d or {}).get("en") or ""   # noqa: E731
    return {"minutes": int(k.get("minutes") or 20), "effect": k.get("effect") or "up", "start": k.get("start") or "pause",
            "instruction": pick(k.get("instruction")), "off": pick(k.get("off")),
            "title": pick(_data().get("notify_title")) or "Test finished"}


@dataclass
class Session:
    key: str
    name: str
    kind: str
    phase: int | None               # 0-based index of the phase the load sits on (None: one phase or unknown: the total)
    step_w: float                   # the load's own size (what the meter shows when it runs)
    on_min: float
    period_min: float
    minutes: int
    effect: str = "up"
    start_state: str = "pause"
    started: float = 0.0
    state: str = WAITING
    series: deque = field(default_factory=lambda: deque(maxlen=MAX_READINGS))      # (ts, [watts per phase])
    ready_at: float | None = None
    pause_age_s: float | None = None
    tap_at: float | None = None
    base: list = field(default_factory=list)
    limit: float = 0.0
    on_at: float | None = None
    seen_w: float | None = None
    hold_until: float | None = None
    result: dict | None = None
    saved: bool = False
    _run: list = field(default_factory=list)
    _low_since: float | None = None
    _other: list = field(default_factory=list)

    @classmethod
    def start(cls, key: str, name: str, kind: str, phase: int | None, step_w: float, on_min: float, period_min: float,
              spec: dict, now: float, history: list) -> "Session":
        """history: the recent (ts, residual per phase, q) readings the runtime keeps."""
        s = cls(key=key, name=name, kind=kind, phase=phase, step_w=float(step_w), on_min=float(on_min or 0),
                period_min=float(period_min or 0), minutes=int(spec.get("minutes") or 20), effect=spec.get("effect") or "up",
                start_state=spec.get("start") or "pause", started=now)
        for h in history:
            if h[0] <= now:
                s.series.append((h[0], list(h[1])))
        s._update_ready(now)
        return s

    # ---- readings ---------------------------------------------------------------------------------------------------
    def _w(self, p: list[float]) -> float:
        if self.phase is not None and self.phase < len(p):
            return p[self.phase]
        return sum(p)

    def _col(self, since: float) -> list[tuple[float, float]]:
        out = []
        for t, p in reversed(self.series):
            if t < since:
                break
            out.append((t, self._w(p)))
        out.reverse()
        return out

    @property
    def final(self) -> bool:
        return self.state in FINAL

    def feed(self, ts: float, p: list[float]) -> None:
        if self.final:
            return
        if self.series and ts <= self.series[-1][0]:
            return
        self.series.append((ts, list(p)))
        if self.state in (WAITING, READY):
            self._update_ready(ts)
        elif self.state == WATCHING:
            self._watch(ts)
        elif self.state == HOLDING:
            self._hold(ts)

    # ---- waiting / ready --------------------------------------------------------------------------------------------
    def _update_ready(self, ts: float) -> None:
        """Ready when the phase has been steady for STEADY_S and the load is in the state the test needs: in its pause (a down
        step of about its size came just before the steady time), or, for a load that must be on, after an up step."""
        tol = max(8.0, 0.35 * self.step_w)
        win = self._col(ts - 3600.0)
        if len(win) < 3:
            self._set_wait()
            return
        cur = win[-1][1]
        t0, idx = win[-1][0], len(win) - 1
        while idx > 0 and abs(win[idx - 1][1] - cur) <= tol:
            idx -= 1
            t0 = win[idx][0]
        steady_s = ts - t0
        before = [w for t, w in win[:idx] if t0 - 90.0 <= t < t0]
        edge = False
        if before:
            diff = (max(before) - cur) if self.start_state == "pause" else (cur - min(before))
            edge = diff >= 0.6 * self.step_w
        long_enough = steady_s >= max(self.on_min * 60.0 * 1.1, 900.0) and self.start_state == "pause"
        ok = steady_s >= STEADY_S and (edge or long_enough)
        if ok:
            if self.state != READY:
                self.state, self.ready_at = READY, ts
            self.pause_age_s = steady_s if edge else None
        else:
            self._set_wait()

    def _set_wait(self) -> None:
        if self.state == READY:
            self.state, self.ready_at, self.pause_age_s = WAITING, None, None

    def waited_too_long(self, ts: float) -> bool:
        return self.state == WAITING and ts - self.started > (self.on_min + 10.0) * 60.0

    # ---- the tap ----------------------------------------------------------------------------------------------------
    def tap(self, ts: float) -> bool:
        """The owner did it. Only when ready (the page only offers the button then)."""
        if self.state != READY:
            return False
        recent = [p for t, p in self.series if ts - BASE_S <= t <= ts]
        if len(recent) < 3:
            return False
        n = max(len(p) for p in recent)
        self.base = [statistics.median(p[i] if i < len(p) else 0.0 for p in recent) for i in range(n)]
        own = [self._w(p) for p in recent]
        level = statistics.median(own)
        spread = max(statistics.pstdev(own), 1.4826 * statistics.median(abs(v - level) for v in own))
        self.limit = max(FLOOR_W, SPREAD_K * spread, HALF * self.step_w)
        self.tap_at, self.state = ts, WATCHING
        if self.limit > 1.3 * self.step_w:                  # the noise hides a step of this size
            self._finish(ts, UNCLEAR, "noisy")
        return True

    def _delta(self, p: list[float], i: int | None = None) -> float:
        sign = 1.0 if self.effect == "up" else -1.0
        if i is None:
            cur = self._w(p)
            base = self._w(self.base)
        else:
            cur = p[i] if i < len(p) else 0.0
            base = self.base[i] if i < len(self.base) else 0.0
        return sign * (cur - base)

    # ---- watching ---------------------------------------------------------------------------------------------------
    def _watch(self, ts: float) -> None:
        t, p = self.series[-1]
        if t < self.tap_at:
            return
        d = self._delta(p)
        self._run = self._run + [(t, d)] if d >= self.limit else []
        if len(self._run) >= CONFIRM:
            self.on_at = self._run[0][0]
            self.seen_w = statistics.median(x for _, x in self._run)
            self.state = HOLDING
            self.hold_until = self.tap_at + self.minutes * 60.0
            self._low_since = None
            return
        if self.phase is not None:                          # a step on another phase
            for i in range(len(p)):
                if i != self.phase and self._delta(p, i) >= self.limit:
                    self._other = [(t, i)] + [x for x in self._other if t - x[0] <= 30.0 and x[1] == i]
                    if len(self._other) >= CONFIRM:
                        self._finish(ts, UNCLEAR, "other_phase", other=i + 1)
                        return
        if ts - self.tap_at >= WATCH_S:
            self._finish(ts, NO_CHANGE, None)

    # ---- holding ----------------------------------------------------------------------------------------------------
    def _hold(self, ts: float) -> None:
        t, p = self.series[-1]
        d = self._delta(p)
        if self.seen_w is not None and d < HALF * self.seen_w:
            self._low_since = self._low_since if self._low_since is not None else t
            if t - self._low_since >= LOW_S:
                self._finish(ts, UNCLEAR, "stopped")
                return
        else:
            self._low_since = None
        if ts >= (self.hold_until or ts + 1):
            self._conclude(ts)

    def _natural_start_unlikely(self) -> bool:
        """The step came while the load's own pause was young: it would not have started by itself yet."""
        pause_len = max(0.0, self.period_min - self.on_min) * 60.0
        if self.pause_age_s is None or not pause_len:
            return False
        delay = (self.on_at or 0.0) - (self.tap_at or 0.0)
        return self.pause_age_s + max(0.0, delay) < 0.6 * pause_len

    def _conclude(self, ts: float) -> None:
        held = ts - (self.tap_at or ts)
        if self.seen_w is not None and not (SIZE_LO * self.step_w <= self.seen_w <= SIZE_HI * self.step_w):
            self._finish(ts, UNCLEAR, "size")
            return
        pause_len = max(0.0, self.period_min - self.on_min) * 60.0
        covers = held >= pause_len > 0 or held >= MIN_PROOF_S
        if self._low_since is None and (covers or self._natural_start_unlikely()):
            self._finish(ts, PROVEN, None, held=held)
        else:
            self._finish(ts, UNCLEAR, "maybe_own_start" if not covers else "stopped", held=held)

    def stop(self, ts: float) -> None:
        """The owner ends the test: in the hold it still counts when the boost ran long enough, else it is dropped."""
        if self.final:
            return
        if self.state == HOLDING and ts - (self.tap_at or ts) >= MIN_PROOF_S:
            self._conclude(ts)
        elif self.state == HOLDING:
            self._finish(ts, UNCLEAR, "stopped_early", held=ts - (self.tap_at or ts))
        else:
            self.state = CANCELLED

    def expire(self, ts: float) -> None:
        """Called from the page's reads and the end timer: the end of the hold, the time limit, a meter that went quiet."""
        if self.final:
            return
        if self.state == HOLDING and self.hold_until is not None and ts >= self.hold_until:
            self._conclude(ts)
        elif self.state == WATCHING and self.tap_at is not None and ts - self.tap_at >= WATCH_S + 30.0:
            self._finish(ts, NO_CHANGE if self.series and ts - self.series[-1][0] < 60.0 else UNCLEAR,
                         None if self.series and ts - self.series[-1][0] < 60.0 else "no_data")
        elif self.state in (WAITING, READY) and self.waited_too_long(ts):
            self._finish(ts, UNCLEAR, "no_pause")
        elif self.tap_at is not None and ts - self.tap_at > EXPIRE_S:
            self._finish(ts, UNCLEAR, "timeout")

    def _finish(self, ts: float, verdict: str, reason: str | None, held: float | None = None, other: int | None = None) -> None:
        self.state = DONE
        delay = None if self.on_at is None or self.tap_at is None else max(0, round(self.on_at - self.tap_at))
        self.result = {"verdict": verdict, "reason": reason, "delay_s": delay,
                       "step_w": None if self.seen_w is None else round(self.seen_w),
                       "phase": None if self.phase is None else self.phase + 1, "other_phase": other,
                       "held_min": None if held is None else round(held / 60.0), "at": ts}

    # ---- what the page shows ----------------------------------------------------------------------------------------
    def view(self, ts: float) -> dict:
        out = {"state": self.state, "key": self.key, "name": self.name, "kind": self.kind, "minutes": self.minutes,
               "wait_min": round(self.on_min) if self.on_min else None,
               "phase": None if self.phase is None else self.phase + 1}
        if self.state == WATCHING and self.tap_at is not None:
            out["watch_s"] = max(0, round(ts - self.tap_at))
        if self.state == HOLDING:
            out.update(ends_at=self.hold_until, delay_s=round((self.on_at or 0) - (self.tap_at or 0)),
                       step_w=None if self.seen_w is None else round(self.seen_w))
        if self.state == DONE:
            out["result"] = self.result
        return out
