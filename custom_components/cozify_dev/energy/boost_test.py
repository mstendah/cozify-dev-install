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
UNSTEADY_S = 300.0          # how far back the wait looks to say the phase is too unsteady
BASE_S = 120.0              # the quiet the step is measured against
CONFIRM = 2                 # readings in a row beyond the limit
WATCH_S = 120.0             # the step has to come within this long after the tap
LOW_S = 90.0                # back down this long during the hold: the boost is not what moved the phase
SIZE_LO, SIZE_HI = 0.5, 1.8  # the seen step compared with the load's size
EXPIRE_S = 1800.0           # a test ends by itself this long after the tap
MIN_PROOF_S = 600.0         # stopped early: at least this long without a pause still proves it
TAP_GRACE_S = 90.0          # the owner taps after doing it: the step may be a few seconds older than the tap
STAGE2_K = 1.35             # a second up-step: the phase rises to this many times the first level (a boost's second stage)
PEAK_HI = 2.5               # the phase never rises beyond this many times the load's own size, else something else came on
YOUNG = 0.6                 # a pause younger than this part of the usual pause would not have ended by itself yet
MAX_READINGS = 1500
MARK_S = 75.0               # the owner says when they did it: the meter is read from a little before that time to this long after it
MARK_BASE_S = 150.0         # ... against the quiet before it
MARK_PRE_S = 30.0

WAITING, READY, WATCHING, HOLDING = "waiting", "ready", "watching", "holding"
DONE, CANCELLED = "done", "cancelled"
FINAL = (DONE, CANCELLED)
PROVEN, NO_CHANGE, UNCLEAR = "proven", "no_change", "unclear"
RETURN_GRACE_S = 600.0      # a plug pulled for the test may be put back this long after the hold's time
UNPLUG_MIN_S = 240.0        # a plug pulled for less than this proves nothing
GAP_K = 1.2                 # ... and it must stay out longer than this many times the load's own pause
WAYS = ("unplug",)          # ways to test that the owner can ask for in words instead of the one of the appliance's kind

_SAY = {
    "en": {"ready": "{0}: it is ready. Now {1}, then tap \u201cI did it\u201d on its card under Appliances. I watch the meter and tell you what I saw.",
           "waiting": "I started the test of {0}. I wait for the moment it is {2}, then I tell you when to {1}. Up to {3} minutes."},
    "sv": {"ready": "{0}: den är redo. {1} nu och tryck sedan på \u201cJag gjorde det\u201d på dess kort under Apparater. Jag följer mätaren och säger vad jag såg.",
           "waiting": "Jag startade testet av {0}. Jag väntar på att den {2}, sedan säger jag när du ska {1}. Upp till {3} minuter."},
    "fi": {"ready": "{0}: valmis. {1} nyt ja napauta sitten \u201dTein sen\u201d sen kortissa Laitteet-sivulla. Seuraan mittaria ja kerron, mitä näin.",
           "waiting": "Aloitin laitteen {0} testin. Odotan, että se {2}, sitten kerron, milloin sinun pitää {1}. Enintään {3} minuuttia."},
}
_STATE = {"pause": {"en": "is in its pause", "sv": "är i sin paus", "fi": "on tauollaan"},
          "running": {"en": "is running", "sv": "går", "fi": "käy"}}


_BUSY = {"en": "I cannot start that test now: another test is running, or that appliance is no longer a suggestion.",
         "sv": "Jag kan inte starta det testet nu: ett annat test pågår, eller så är apparaten inte längre ett förslag.",
         "fi": "En voi aloittaa sitä testiä nyt: toinen testi on käynnissä tai laite ei ole enää ehdotus."}


def say_busy(language: str) -> str:
    return _BUSY.get((language or "en")[:2]) or _BUSY["en"]


def say_start(language: str, name: str, state: str, instruction: str, minutes: int, start: str) -> str:
    """The one line the chat answers after it started a test: what happens now."""
    lang = (language or "en")[:2] if (language or "en")[:2] in _SAY else "en"
    text = _SAY[lang]["ready" if state == READY else "waiting"]
    when = _STATE.get(start, _STATE["pause"])[lang]
    instruction = (instruction or "")[:1].upper() + (instruction or "")[1:] if state == READY else instruction
    return text.replace("{0}", name).replace("{1}", instruction).replace("{2}", when).replace("{3}", str(minutes))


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
    _ready_base: list = field(default_factory=list)       # the steady level per phase when it was last ready
    _ready_seen_at: float | None = None
    _ready_age: float | None = None                       # how long the load had been in its state then
    _peak_w: float = 0.0
    _stage2: list = field(default_factory=list)
    unsteady: bool = False                                # now: the phase is too unsteady to see a step of this size (it keeps waiting)
    unsteady_seen: bool = False                           # it was, at some time during the wait
    stage2: bool = False
    way: str = ""               # the way the owner asked to test it ("unplug", ...): empty = the way of its kind
    marks: list = field(default_factory=list)      # what the owner said they did, and when: {"kind", "at", "done", "seen"}

    @classmethod
    def start(cls, key: str, name: str, kind: str, phase: int | None, step_w: float, on_min: float, period_min: float,
              spec: dict, now: float, history: list, way: str = "", minutes: int | None = None) -> "Session":
        """history: the recent (ts, residual per phase, q) readings the runtime keeps."""
        s = cls(key=key, name=name, kind=kind, phase=phase, step_w=float(step_w), on_min=float(on_min or 0),
                period_min=float(period_min or 0), minutes=int(minutes or spec.get("minutes") or 20), effect=spec.get("effect") or "up",
                start_state=spec.get("start") or "pause", started=now, way=way)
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
        self._eval_marks(ts)

    # ---- what the owner says they did, and when ----------------------------------------------------------------------
    def mark(self, kind: str, at: float, ts: float) -> dict:
        """The owner says they did it (did), put it back (back) or noticed the appliance do something (heard) at this time. The time they
        state is the best evidence there is: the meter is read around it, on every phase, not only where the suggestion sits. Returns the mark."""
        m = {"kind": kind, "at": at, "done": False, "seen": None}
        if not self.final:
            self.marks = (self.marks + [m])[-6:]
            self._eval_marks(ts)
        return m

    def _mark_sign(self, kind: str) -> float:
        own = -1.0 if self.effect == "down" else 1.0
        return -own if kind == "back" else 1.0 if kind == "heard" else own

    def _find_step(self, at: float, sign: float) -> dict | None:
        """A step of about the load's size that starts within a minute of this time on any phase: {"phase" (1-based), "w", "at", "base", "limit"}."""
        rows = list(self.series)
        quiet = [p for t, p in rows if at - MARK_BASE_S <= t <= at - 15.0]
        win = [(t, p) for t, p in rows if at - MARK_PRE_S <= t <= at + MARK_S]
        if len(quiet) < 3 or not win:
            return None
        n = max(len(p) for _, p in rows[-60:])
        base, found = [], []
        for i in range(n):
            vals = [p[i] if i < len(p) else 0.0 for p in quiet]
            level = statistics.median(vals)
            base.append(level)
            spread = max(statistics.pstdev(vals), 1.4826 * statistics.median(abs(v - level) for v in vals))
            limit = max(FLOOR_W, SPREAD_K * spread, HALF * self.step_w)
            run = []
            for t, p in win:
                d = sign * ((p[i] if i < len(p) else 0.0) - level)
                run = run + [(t, d)] if d >= limit else []
                if len(run) >= CONFIRM:
                    found.append({"phase": i + 1, "w": round(statistics.median(x for _, x in run)), "at": run[0][0], "limit": limit})
                    break
        if not found:
            return None
        own = None if self.phase is None else self.phase + 1
        best = max(found, key=lambda c: (c["w"] * (1.25 if c["phase"] == own else 1.0)))        # the biggest step; on the phase looked at it wins a near tie
        return {**best, "base": base}

    def _eval_marks(self, ts: float) -> None:
        for m in self.marks:
            if m["done"] or ts < m["at"] + MARK_S:
                continue
            m["done"] = True
            m["seen"] = got = self._find_step(m["at"], self._mark_sign(m["kind"]))
            if m["kind"] != "did" or self.state not in (WAITING, READY):
                continue                                   # a put-back or a noticed start is evidence to say, the test goes on as it is
            own = None if self.phase is None else self.phase + 1
            if got is None:
                self._finish(ts, UNCLEAR, "no_step")
            elif own is not None and got["phase"] != own:
                self._finish(ts, UNCLEAR, "other_phase", other=got["phase"])
                self.result.update(other_w=got["w"], other_at=got["at"])
            else:                                          # the step is where it was looked for: the test counts from the moment they did it
                self.base, self.limit = list(got["base"]), got["limit"]
                self.tap_at, self.on_at, self.seen_w = m["at"], got["at"], float(got["w"])
                self.state, self.hold_until, self._low_since, self._peak_w = HOLDING, m["at"] + self.minutes * 60.0, None, float(got["w"])

    # ---- waiting / ready --------------------------------------------------------------------------------------------
    def _update_ready(self, ts: float) -> None:
        """Ready when the phase has been steady for STEADY_S and the load is in the state the test needs: in its pause (a down
        step of about its size came just before the steady time), or, for a load that must be on, after an up step."""
        tol = max(8.0, 0.35 * self.step_w)
        self._check_unsteady(ts)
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
            recent = [p for t, p in self.series if ts - STEADY_S <= t <= ts]
            n = max((len(p) for p in recent), default=0)
            self._ready_base = [statistics.median(p[i] if i < len(p) else 0.0 for p in recent) for i in range(n)]
            self._ready_seen_at, self._ready_age = ts, self.pause_age_s
        else:
            self._set_wait()

    def _check_unsteady(self, ts: float) -> None:
        """While waiting: the phase swings by more than a step of this size can be told from (something big switching on and off on it).
        The same measure as at the tap, so what is said here is what the tap would end with: the test keeps waiting, the owner is told why."""
        recent = [self._w(p) for t, p in self.series if ts - UNSTEADY_S <= t <= ts]
        if len(recent) < 4 or self.state not in (WAITING, READY):
            self.unsteady = False
            return
        level = statistics.median(recent)
        spread = max(statistics.pstdev(recent), 1.4826 * statistics.median(abs(v - level) for v in recent))
        self.unsteady = max(FLOOR_W, SPREAD_K * spread, HALF * self.step_w) > 1.3 * self.step_w
        self.unsteady_seen = self.unsteady_seen or self.unsteady

    def _set_wait(self) -> None:
        if self.state == READY:
            self.state, self.ready_at, self.pause_age_s = WAITING, None, None

    def waited_too_long(self, ts: float) -> bool:
        return self.state == WAITING and ts - self.started > (self.on_min + 10.0) * 60.0

    # ---- the tap ----------------------------------------------------------------------------------------------------
    def tap(self, ts: float) -> bool:
        """The owner did it. Only when ready, or a moment after it was (the owner taps after switching the boost on, so the
        step can be a few seconds older than the tap: the level before the step is the base, and the readings since are read
        as if they had come after the tap)."""
        if self.state == READY:
            pass
        elif not (self.state == WAITING and self._ready_seen_at is not None and ts - self._ready_seen_at <= TAP_GRACE_S):
            return False
        ref = self._ready_seen_at
        recent = [p for t, p in self.series if ref - BASE_S <= t <= ref]
        if len(recent) < 3 or not self._ready_base:
            return False
        self.base = list(self._ready_base)
        own = [self._w(p) for p in recent]
        level = statistics.median(own)
        spread = max(statistics.pstdev(own), 1.4826 * statistics.median(abs(v - level) for v in own))
        self.limit = max(FLOOR_W, SPREAD_K * spread, HALF * self.step_w)
        self.pause_age_s = self._ready_age
        self.tap_at, self.state = ts, WATCHING
        if self.limit > 1.3 * self.step_w:                  # the noise hides a step of this size
            self._finish(ts, UNCLEAR, "noisy")
            return True
        for t, p in [(t, p) for t, p in self.series if t > ref]:     # what came between the last quiet reading and the tap
            if self.state != WATCHING:
                break
            self._watch_one(t, p, ts)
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
        self._watch_one(t, p, ts)

    def _watch_one(self, t: float, p: list[float], ts: float) -> None:
        d = self._delta(p)
        self._run = self._run + [(t, d)] if d >= self.limit else []
        if len(self._run) >= CONFIRM:
            self.on_at = self._run[0][0]
            self.seen_w = statistics.median(x for _, x in self._run)
            self.state = HOLDING
            self.hold_until = self.tap_at + self.minutes * 60.0
            self._low_since = None
            self._peak_w = max(x for _, x in self._run)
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
        self._peak_w = max(self._peak_w, d)
        if self.seen_w is not None:
            # a second stage (the boost goes on to a higher level): up again, and it stays; not "something else"
            self._stage2 = self._stage2 + [t] if d >= STAGE2_K * self.seen_w else []
            if len(self._stage2) >= CONFIRM:
                self.stage2 = True
            if d < HALF * self.seen_w:
                self._low_since = self._low_since if self._low_since is not None else t
                if t - self._low_since >= LOW_S:
                    self._back_down(ts)
                    return
            else:
                self._low_since = None
        if self._hold_over(ts):
            self._conclude(ts)

    def _hold_over(self, ts: float) -> bool:
        """The hold has run its time. A plug pulled for the test gets a little longer to be put back (the return is part of the proof)."""
        end = self.hold_until
        if end is None:
            return False
        if self.effect == "down" and self.way and self._low_since is None:
            end += RETURN_GRACE_S
        return ts >= end

    def _back_down(self, ts: float) -> None:
        """The phase fell back: the owner switching the boost off (when it ran long enough to tell), else it stopped on its own."""
        held = (self._low_since or ts) - (self.tap_at or ts)
        if self.effect == "down" and self.way:
            self._conclude(ts)
        elif self._runs_long_enough(held):
            self._conclude(ts)
        else:
            self._finish(ts, UNCLEAR, "stopped", held=held)

    def _pause_len(self) -> float:
        """The usual length, in seconds, of the load's state at the start (its pause; for a load that must be on, its run)."""
        return (max(0.0, self.period_min - self.on_min) if self.start_state == "pause" else self.on_min) * 60.0

    def _runs_long_enough(self, held: float) -> bool:
        pl = self._pause_len()
        return held >= MIN_PROOF_S or (pl > 0 and held >= pl)

    def _natural_start_unlikely(self) -> bool:
        """The step came while the load's own pause was young: it would not have started by itself yet."""
        pl = self._pause_len()
        if self._ready_age is None or not pl or self._ready_seen_at is None or self.on_at is None:
            return False
        return self._ready_age + max(0.0, self.on_at - self._ready_seen_at) < YOUNG * pl

    def _conclude(self, ts: float) -> None:
        held = ((self._low_since if self._low_since is not None else ts) - (self.tap_at or ts))
        if self.seen_w is not None and (not (SIZE_LO * self.step_w <= self.seen_w <= SIZE_HI * self.step_w) or self._peak_w > PEAK_HI * self.step_w):
            self._finish(ts, UNCLEAR, "size", held=held)
            return
        if self.effect == "down" and self.way:
            # the plug was pulled: proven by the fall, the cycle that did not come (it was gone for longer than its own pause lasts)
            # and the return when it was plugged back in. No return seen = unclear (it may not have been plugged in again).
            if self._low_since is None:
                self._finish(ts, UNCLEAR, "no_return", held=held)
                return
            gap = max(0.0, self.period_min - self.on_min) * 60.0
            if held >= max(UNPLUG_MIN_S, GAP_K * gap):
                self._finish(ts, PROVEN, None, held=held)
            else:
                self._finish(ts, UNCLEAR, "too_short", held=held)
            return
        long_enough = self._runs_long_enough(held)
        unlikely = self._natural_start_unlikely()
        # a boost is told from a start by itself by a young pause, or by a second stage that a plain start does not have
        if (long_enough or unlikely) and (unlikely or self.stage2):
            self._finish(ts, PROVEN, None, held=held)
        else:
            self._finish(ts, UNCLEAR, "maybe_own_start", held=held)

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
        if self.state == HOLDING and self._hold_over(ts):
            self._conclude(ts)
        elif self.state == WATCHING and self.tap_at is not None and ts - self.tap_at >= WATCH_S + 30.0:
            self._finish(ts, NO_CHANGE if self.series and ts - self.series[-1][0] < 60.0 else UNCLEAR,
                         None if self.series and ts - self.series[-1][0] < 60.0 else "no_data")
        elif self.state in (WAITING, READY) and self.waited_too_long(ts):
            # the reason in plain words: the phase was too unsteady, or the load did not start in time (a test that waits for it to run), or no pause
            self._finish(ts, UNCLEAR, "unsteady" if self.unsteady_seen else "no_start" if self.start_state == "running" else "no_pause")
        elif self.tap_at is not None and ts - self.tap_at > EXPIRE_S:
            self._finish(ts, UNCLEAR, "timeout")

    def _finish(self, ts: float, verdict: str, reason: str | None, held: float | None = None, other: int | None = None) -> None:
        self.state = DONE
        delay = None if self.on_at is None or self.tap_at is None else round(self.on_at - self.tap_at)        # negative: the step came just before the tap
        self.result = {"verdict": verdict, "reason": reason, "delay_s": delay,
                       "step_w": None if self.seen_w is None else round(self.seen_w),
                       "phase": None if self.phase is None else self.phase + 1, "other_phase": other,
                       "held_min": None if held is None else round(held / 60.0), "at": ts, "way": self.way}

    # ---- what the page shows ----------------------------------------------------------------------------------------
    def view(self, ts: float) -> dict:
        out = {"state": self.state, "key": self.key, "name": self.name, "kind": self.kind, "way": self.way, "start": self.start_state, "minutes": self.minutes,
               **({"marks": [{"kind": m["kind"], "at": m["at"], "seen": None if not m["seen"] else {k: m["seen"][k] for k in ("phase", "w", "at")}} for m in self.marks]} if self.marks else {}),
               "wait_min": round(self.on_min) if self.on_min else None,
               "phase": None if self.phase is None else self.phase + 1}
        if self.state == WAITING and self.unsteady:
            out["unsteady"] = True
        if self.state == WATCHING and self.tap_at is not None:
            out["watch_s"] = max(0, round(ts - self.tap_at))
        if self.state == HOLDING:
            out.update(ends_at=self.hold_until, delay_s=round((self.on_at or 0) - (self.tap_at or 0)),
                       step_w=None if self.seen_w is None else round(self.seen_w))
        if self.state == DONE:
            out["result"] = self.result
        return out
