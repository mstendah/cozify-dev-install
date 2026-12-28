"""'Turn it on now': a guided teaching session, the pure part.

The owner picks or types an appliance and switches it on. This watches the live readings (about one every 10 s),
sees the step against the quiet of the last two minutes, follows the run until it is off and hands back what it saw:
the level on each phase, how long, how fast it rose, and for an appliance that pulses (hob, oven, coffee machine)
the whole run as one changing load. No fixed limit in watts: the step has to stand out from the noise of the last
minute (four times its spread, never under FLOOR_W), so a 57 W fan is seen in a quiet home and a kettle is seen in a
noisy one. When a step is too small to be told from the noise, the answer is that, not a guess.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

FLOOR_W = 25.0              # the smallest step that is ever believed
SPREAD_K = 4.0              # a step is this many times the noise of the last minute
BASE_S = 120.0              # the quiet that the step is measured against
CONFIRM = 2                 # readings in a row above the limit (one very big reading counts at once: BIG_K times the limit)
BIG_K = 2.0
QUIET_S = 90.0              # off this long after a run: it is done
QUIET_PULSING_S = 300.0     # a pulsing appliance is off for longer between its pulses
WAIT_S = 600.0              # nothing seen after this long: give up
MAX_RUN_S = 3600.0          # a run longer than this is cut and offered as it is
NOISY_W = 300.0             # the home is too noisy right now to see small things

WAITING, RUNNING, DONE, NOT_SEEN, TOO_SMALL, NOISY, CANCELLED, TIMEOUT = (
    "waiting", "running", "done", "not_seen", "too_small", "noisy", "cancelled", "timeout")
FINAL = (DONE, NOT_SEEN, TOO_SMALL, NOISY, CANCELLED, TIMEOUT)


def baseline(samples: list[tuple[float, float]], now: float) -> tuple[float, float]:
    """(level, limit) from (ts, total residual power) readings of the last minute before `now`."""
    vals = [w for t, w in samples if now - BASE_S <= t <= now]
    if len(vals) < 3:
        return (statistics.median(vals) if vals else 0.0), 40.0
    level = statistics.median(vals)
    spread = max(statistics.pstdev(vals), 1.4826 * statistics.median(abs(v - level) for v in vals))
    return level, max(FLOOR_W, SPREAD_K * spread)


@dataclass
class Session:
    name: str
    started: float
    level: float                    # the quiet total power before it was switched on
    limit: float                    # a step must stand out by this much
    state: str = WAITING
    pulsing_hint: bool = False
    rows: list[tuple[float, list[float], list[float]]] = field(default_factory=list)    # (ts, delta per phase, delta q) while on
    trace: list[tuple[float, float]] = field(default_factory=list)                       # (ts, delta total) all readings, for the live line
    on_at: float | None = None
    off_at: float | None = None
    peak: float = 0.0
    segments: int = 0
    _above: int = 0
    _cand: list = field(default_factory=list)
    _below: int = 0
    _last_ts: float = 0.0
    _was_on: bool = False
    _phase_base: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    _q_base: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])

    @classmethod
    def start(cls, name: str, now: float, history: list[tuple[float, list[float], list[float]]]) -> "Session":
        """`history`: the recent (ts, residual per phase, q per phase) readings kept by the runtime."""
        level, limit = baseline([(t, sum(p)) for t, p, _ in history], now)
        sess = cls(name=name, started=now, level=level, limit=limit)
        recent = [h for h in history if now - BASE_S <= h[0] <= now]
        if recent:
            sess._phase_base = [statistics.median(h[1][i] for h in recent) for i in range(3)]
            sess._q_base = [statistics.median((h[2] or [0.0] * 3)[i] for h in recent) for i in range(3)]
        if sess.limit >= NOISY_W:
            sess.state = NOISY
        return sess

    @property
    def final(self) -> bool:
        return self.state in FINAL

    def feed(self, ts: float, p: list[float], q: list[float] | None) -> None:
        if self.final or ts < self.started:
            return
        q = q or [0.0, 0.0, 0.0]
        delta = [p[i] - self._phase_base[i] for i in range(3)]
        dq = [q[i] - self._q_base[i] for i in range(3)]
        total = sum(delta)
        self._last_ts = ts
        self.trace.append((ts, total))
        if len(self.trace) > 400:
            del self.trace[:100]
        on = total >= self.limit
        if self.state == WAITING:
            self._cand = self._cand + [(ts, delta, dq)] if on else []
            self._above = len(self._cand)
            if self._above >= CONFIRM or total >= BIG_K * self.limit * 2:
                self.state, self.on_at = RUNNING, self._cand[0][0] if self._cand else ts
                self.rows = list(self._cand) or [(ts, delta, dq)]
                self.peak = max(sum(r[1]) for r in self.rows)
                self.segments = 1
                self._was_on = True
                self._below = 0
            elif ts - self.started >= WAIT_S:
                self.state = TOO_SMALL if self.limit >= 60.0 else NOT_SEEN
            return
        # running: follow it until it has been quiet for long enough
        self.rows.append((ts, delta, dq))
        self.peak = max(self.peak, total)
        if total >= self._keep():
            if not self._was_on:
                self.segments += 1
                self._was_on = True
            self._below = 0
            self.off_at = None
        else:
            self._below += 1
            if self._was_on and self._below >= CONFIRM:
                self._was_on = False
                self.off_at = ts
        if self.off_at is not None:
            quiet = QUIET_PULSING_S if self.segments >= 2 else QUIET_S
            if ts - self.off_at >= quiet:
                self.state = DONE
        if self.on_at is not None and ts - self.on_at >= MAX_RUN_S:
            self.finish()

    def _keep(self) -> float:
        """Still on above this: half of what it has been drawing (never under half the limit), so the noise on a small
        load is not taken for it switching on again."""
        recent = [sum(r[1]) for r in self.rows[-12:] if sum(r[1]) >= self.limit]
        return max(self.limit / 2, 0.5 * statistics.median(recent)) if recent else self.limit / 2

    def finish(self) -> None:
        """The owner says it is off (or the run is too long): what was seen is the result."""
        if self.state == RUNNING:
            self.state = DONE
            if self.off_at is None:
                self.off_at = self._last_ts

    def cancel(self) -> None:
        if not self.final:
            self.state = CANCELLED

    def expire(self, now: float) -> None:
        """Nothing came in (the meter went quiet) for a long time: stop."""
        if not self.final and now - max(self.started, self._last_ts) > WAIT_S:
            self.state = TIMEOUT

    def result(self) -> dict | None:
        """What a finished run looks like, or None when nothing steady enough was seen. `pulsing`: more than one
        on-period, or a level that moves a lot; then the run is one changing load with its mean power."""
        if self.state != DONE or self.on_at is None or not self.rows:
            return None
        on_rows = [r for r in self.rows if sum(r[1]) >= self.limit]
        if not on_rows:
            return None
        settled = on_rows[CONFIRM:] or on_rows                        # the first readings are the rise
        phases = [statistics.median(r[1][i] for r in settled) for i in range(3)]
        reactive = [statistics.median(r[2][i] for r in settled) for i in range(3)]
        totals = [sum(r[1]) for r in settled]
        mid = statistics.median(totals)
        moving = (max(totals) - min(totals)) / mid > 0.35 if mid > 0 and len(totals) >= 4 else False
        pulsing = self.segments >= 2 or moving
        end = self.off_at or self._last_ts
        rise = 0.0
        if len(on_rows) >= 2:
            rise = max(0.0, on_rows[min(len(on_rows) - 1, 1)][0] - self.on_at)
        mean = sum(totals) / len(totals) if pulsing else mid
        if pulsing:                                                   # the whole run, kept as one changing load
            span = [r for r in self.rows if r[0] <= end]
            mean = sum(sum(r[1]) for r in span) / max(1, len(span))
            share = [sum(r[1][i] for r in span) / max(1, len(span)) for i in range(3)]
            phases = share
        return {"pulsing": pulsing, "start": self.on_at, "end": end, "duration_s": round(max(0.0, end - self.on_at)),
                "power_w": round(mean), "phases": [round(x, 1) for x in phases], "reactive": [round(x, 1) for x in reactive],
                "rise_s": round(rise, 1), "segments": self.segments, "peak_w": round(self.peak)}

    def view(self, now: float) -> dict:
        """What the panel shows: plain facts and the live line (seconds ago, watts above the quiet)."""
        live = [[round(t - now, 1), round(w)] for t, w in self.trace[-60:]]
        return {"name": self.name, "state": self.state, "limit_w": round(self.limit), "quiet_w": round(self.level),
                "since_s": round(now - self.started), "segments": self.segments, "peak_w": round(self.peak),
                "live": live, "on_for_s": round((self._last_ts - self.on_at)) if self.on_at else 0}
