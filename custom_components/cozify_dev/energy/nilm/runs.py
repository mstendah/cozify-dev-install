"""Runs: the steps of one load joined into one session, with its rhythm.

An appliance rarely makes one step. A sauna heater heats for half an hour and then pulses on and off for hours; a car
charges in one long block. Seen one step at a time they look alike; seen as a run they do not. Pure functions on plain
data: no Home Assistant, no state, nothing stored. The caller decides what to do with a run.
"""
from __future__ import annotations

import bisect
import statistics
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .signatures import active_lines, even_split, lines_text

HOLD_S = 1200.0          # a step this soon after the last one of the run (20 min) is the same run: thermostat pauses are short
POWER_TOL = 0.15         # ... if its power is this close to the run's median: the same load, not another one on the phase
STEADY_DUTY = 0.9        # on this much of the time is one block, however many steps the meter cut it into
CYCLE_MIN_STEPS = 3      # fewer than this is no rhythm yet: two steps have one gap, which is nothing to compare
PERIOD_SPREAD = 0.35     # a thermostat is regular: the gaps between starts differ from their median by at most this much
PATTERN_TOL = 0.10       # runs of one pattern have a median power this close: a pattern is stricter than a run
SMALL_PATTERN_TOL = 0.25  # ... but a small load wanders more in watts (82, 98 and 101 W are one fridge-sized load) ...
SMALL_W = 300.0          # ... under this power
KNOWN_SOURCES = ("user", "metered")      # names that are certain; the learning's own guesses are not


@dataclass
class Step:
    """One on/off event of one load, as the runs see it."""
    id: object
    start: float
    end: float
    dp: tuple[float, float, float]
    label: str | None = None

    @property
    def length(self) -> float:
        return max(self.end - self.start, 0.0)

    @property
    def total_w(self) -> float:
        return sum(abs(x) for x in self.dp)

    @property
    def lines(self) -> frozenset[int]:
        return active_lines(self.dp)


def step_of(event) -> Step:
    """A Step from a dict (start, end, dp or dp1..dp3, optional id and label), a Cycle or a Step."""
    if isinstance(event, Step):
        return event
    get = (lambda k, d=None: event.get(k, d)) if isinstance(event, dict) else (lambda k, d=None: getattr(event, k, d))
    dp = get("dp")
    if dp is None:
        dp = [get("dp1") or 0.0, get("dp2") or 0.0, get("dp3") or 0.0]
    start = float(get("start"))
    end = get("end")
    return Step(get("id"), start, start if end is None else float(end), tuple(float(x or 0.0) for x in dp), get("label"))


@dataclass
class Run:
    """Steps of one load on one set of phases, each starting within HOLD_S of the one before it ended."""
    lines: frozenset[int]
    steps: list[Step] = field(default_factory=list)
    parts: list[Step] = field(default_factory=list)       # half-caught pulses of the same heater: energy, but no rhythm
    _powers: list[float] = field(default_factory=list, repr=False)
    _last: float = field(default=float("-inf"), repr=False)

    def add(self, step: Step) -> None:
        self.steps.append(step)
        self._last = max(self._last, step.end)
        bisect.insort(self._powers, step.total_w)

    @property
    def ids(self) -> list:
        return [s.id for s in sorted(self.steps + self.parts, key=_order)]

    @property
    def first(self) -> float:
        return min(s.start for s in self.steps)

    @property
    def last(self) -> float:
        return self._last                       # kept as steps are added: asked for every step of every run

    @property
    def power_w(self) -> float:
        n = len(self._powers)           # kept sorted, so the middle is read, not worked out again for every step
        return self._powers[n // 2] if n % 2 else (self._powers[n // 2 - 1] + self._powers[n // 2]) / 2.0

    @property
    def plateau_s(self) -> float:
        """How long the first step lasted: the heat-up of a heater, the whole block of a steady load."""
        return min(self.steps, key=_order).length

    @property
    def pulse_s(self) -> float:
        """The usual length of a step after the first (of the only step, when there is one)."""
        later = sorted(self.steps, key=_order)[1:]
        return statistics.median(s.length for s in later) if later else self.plateau_s

    @property
    def periods(self) -> list[float]:
        starts = sorted(s.start for s in self.steps)
        return [b - a for a, b in zip(starts, starts[1:])]

    @property
    def period_s(self) -> float | None:
        return statistics.median(self.periods) if self.periods else None

    @property
    def duty(self) -> float:
        """The share of the run's time the load was on (steps that overlap count once)."""
        span, on, reach = self.last - self.first, 0.0, None
        for s in sorted(self.steps, key=_order):
            lo = s.start if reach is None else max(s.start, reach)
            on += max(s.end - lo, 0.0)
            reach = s.end if reach is None else max(reach, s.end)
        return min(on / span, 1.0) if span > 0 else 1.0

    @property
    def kwh(self) -> float:
        return sum(s.total_w * s.length for s in self.steps + self.parts) / 3.6e6

    @property
    def even(self) -> bool:
        """Spread evenly over three phases (the mean of the steps)."""
        per = [statistics.fmean(abs(s.dp[i]) for s in self.steps) for i in range(3)]
        total = sum(per)
        return bool(total) and even_split([x / total for x in per])

    @property
    def text_lines(self) -> str:
        return lines_text([1.0 if i in self.lines else 0.0 for i in range(3)])

    @property
    def rhythm(self) -> str:
        return rhythm(self)


def _order(s: Step) -> tuple:
    return (s.start, s.end, str(s.id))


def rhythm(run: Run) -> str:
    """"steady" (one block), "cycling" (regular pulses, as a thermostat makes them) or "bursts" (anything else)."""
    if len(run.steps) == 1 or run.duty >= STEADY_DUTY:
        return "steady"
    gaps = run.periods
    if len(run.steps) >= CYCLE_MIN_STEPS and gaps:
        mid = statistics.median(gaps)
        if mid > 0 and statistics.median(abs(g - mid) for g in gaps) <= PERIOD_SPREAD * mid:
            return "cycling"
    return "bursts"


def build_runs(events: Iterable, hold_s: float = HOLD_S, power_tol: float = POWER_TOL,
               is_part: Callable[[Run, Step], bool] | None = None) -> list[Run]:
    """Join steps into runs. Steps of other loads in between do not break a run: runs are kept per phases and power, and
    several are open at once. `is_part(run, step)` says a step that fits no run is a half-caught pulse of the heater
    that run is (for example the engine's `is_part`): it joins that run as a part and does not start one of its own.
    The same steps in any order give the same runs."""
    done: list[Run] = []
    open_runs: list[Run] = []
    for step in sorted((step_of(e) for e in events), key=_order):
        for run in [r for r in open_runs if step.start - r.last > hold_s]:
            open_runs.remove(run)
            done.append(run)
        fits = [r for r in open_runs if r.lines == step.lines and abs(step.total_w - r.power_w) <= power_tol * r.power_w]
        if fits:
            min(fits, key=lambda r: (abs(step.total_w - r.power_w), -r.last)).add(step)
            continue
        owner = next((r for r in open_runs if is_part and is_part(r, step)), None)
        if owner is not None:
            owner.parts.append(step)
            continue
        run = Run(step.lines)
        run.add(step)
        open_runs.append(run)
    return sorted(done + open_runs, key=lambda r: (r.first, sorted(r.lines)))


@dataclass
class Pattern:
    """Runs that look alike: the same phases, the same rhythm and about the same power."""
    lines: frozenset[int]
    rhythm: str
    runs: list[Run] = field(default_factory=list)
    _powers: list[float] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        for r in self.runs:
            bisect.insort(self._powers, r.power_w)

    def add(self, run: Run) -> None:
        self.runs.append(run)
        bisect.insort(self._powers, run.power_w)

    @property
    def power_w(self) -> float:
        n = len(self._powers)           # kept sorted: asked for every run that is placed
        return self._powers[n // 2] if n % 2 else (self._powers[n // 2 - 1] + self._powers[n // 2]) / 2.0

    @property
    def kwh(self) -> float:
        return sum(r.kwh for r in self.runs)


def patterns(runs: Iterable[Run], power_tol: float = PATTERN_TOL, small_tol: float = SMALL_PATTERN_TOL) -> list[Pattern]:
    """Group runs into patterns, the biggest energy first. The same runs in any order give the same patterns."""
    found: list[Pattern] = []
    for run in sorted(runs, key=lambda r: (sorted(r.lines), r.rhythm, r.power_w, r.first)):
        for p in found:
            tol = small_tol if p.power_w < SMALL_W else power_tol
            if p.lines == run.lines and p.rhythm == run.rhythm and abs(run.power_w - p.power_w) <= tol * p.power_w:
                p.add(run)
                break
        else:
            found.append(Pattern(run.lines, run.rhythm, [run]))
    return sorted(found, key=lambda p: -p.kwh)
