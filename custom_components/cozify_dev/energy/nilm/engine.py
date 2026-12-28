"""Ties detector, pairing, matching and store together."""
from __future__ import annotations

import re
import time

import logging
from bisect import bisect_left, bisect_right
from itertools import combinations
from dataclasses import dataclass

from .detector import Event, StepDetector
from .model import Model
from .signatures import Cycle, Library, Signature, active_lines, name_fits, whole_load
from .meters import cycle_bucket
from .store import Store, signature_id

_LOGGER = logging.getLogger(__name__)

MODEL_CONFIDENT = 0.6   # the trained model must be at least this sure to override the rules
CLOSE = 0.1             # starter guesses this close in score are not told apart by power
BIG_W = 3000.0          # from here on a load is a sauna, a charger or a water heater: the evidence decides
CONFIDENT = 0.55        # at or above: auto-labelled
UNRELIABLE_MIN = 30      # a device that changed this often ...
UNRELIABLE_SHARE = 0.08  # ... with a power event next to fewer than this share of changes is not on this meter
AUTO_HINT_N = 5         # a discovered hint names cycles itself after this many co-occurrences
AUTO_HINT_SHARE = 0.8   # ... and when it accounts for at least this share of them
SHORT_S = 15.0          # an on/off blip this short is easy to mix up (a kettle, a coffee machine, a toaster)
SHORT_EXAMPLES = 3      # so it is named automatically only from a signature the user has named this often
ONE_EXAMPLE_SCORE = 0.65    # a signature from one single example needs a clearer fit than a borderline one
MAX_OPEN_S = 12 * 3600  # an unmatched on-step older than this is dropped
GONE_FRACTION = 0.25    # an open on-step is gone when the house draws less than this share of it on its phases ...
GONE_MIN_STEP_W = 300.0 # (the phases it moved by at least this much count) ...
GONE_ON_FRACTION = 0.6  # (a reading with most phases above this share of the step proves it is on and starts the count again;
                        # in between, e.g. another load pulsing on one phase, proves nothing either way)
GONE_READINGS = 5       # ... for this many readings ...
GONE_S = 30.0           # ... over at least this long (a pulsing load is off for under a minute between pulses)
STAGGER_S = 60          # on-steps this close together may belong to one 3-phase load
PARTIAL_S = 1200        # a heater that ended a cycle this recently is still running (between thermostat pulses)
CAUGHT_S = 30.0         # a pulse this short can be caught half way by the readings
PARTIAL_TOL = 0.15      # one element's power, per phase
OFF_STAGGER_S = 30      # off-steps this close together may be the phases of one load
PAIR_TOL = 0.2          # relative tolerance for pairing on and off steps
DIP_S = 30.0            # an off-step that the same power undoes this soon, while a bigger load is on, is a dip in that load
LONE_OFF_S = 900.0      # an off-step that undid nothing is kept this long: a load that ends in several steps (two elements)
CHAIN_MAX = 2           # ... a load may end in up to this many steps (the two elements of a heater) ...
CHAIN_MIN = 0.25        # ... each at least this share of the on-step (a load that steps down in small stages is not one) ...
CHAIN_TOL = 0.1         # ... and together within this share of it
STALE_PAIRS = 3         # an on-step is not paired past this many later pairs of its size with the meter back at the base
STALE_KEEP = 40         # (how many closed pairs are remembered for that)
PERSONAL_POWER_REL = 0.2    # a name the user taught is never given to an event whose power differs by more than this share
SPLIT_MIN_W = 80.0         # a change on another phase this big, at the same moment, is a step of its own
VARY_MIN_S = 120.0      # a load that changes level and is kept as one event: on for at least this long ...
VARY_MIN_W = 300.0      # ... at least this far above its base on average (after the paired events inside it) ...
VARY_BASE_S = 90.0      # ... the base is the level just before it (this long) ...
VARY_BACK_W = 150.0     # ... and the phases are back within this of it when it ends
CHANGING_EXAMPLES = 3   # a load that changes level is named by itself once the user has named this many of its runs
VARY_DIP_W = 100.0      # a reading this near the base inside it is a pause: a pulsing heater has many, a hob none
VARY_DIP_SHARE = 0.15   # more than this share of pauses is not one load
OFF_CHECK_S = 60.0      # a pair further apart than this is one load only if the meter carried its power in between ...
OFF_FRACTION = 0.5      # ... a reading below this share of the step on most of its phases is one without the load ...
OFF_READINGS = 3        # ... and this many of them, over VARY_DIP_SHARE of all, say it was off in between


@dataclass
class Result:
    cycle_id: int
    cycle: Cycle
    sig: Signature | None
    score: float
    label: str | None
    alternatives: list[tuple[Signature, float]]
    status: str = "new"            # new / auto / masked
    source: str | None = None      # where the label came from (auto:seed, auto:personal, auto:model, context)
    varied: bool = False           # a load that changed level: one event with its own mean power, never a signature


def _moved(ev: Event, p: list[float]) -> list[int]:
    return [i for i in range(min(len(p), len(ev.dp))) if ev.dp[i] >= GONE_MIN_STEP_W]


def far_below(ev: Event, p: list[float]) -> bool:
    """The house draws clearly less than this on-step on most of the phases it moved: it cannot be on.

    Most, not all: another load on one phase (an oven pulsing, a car) must not keep a stopped three-phase load alive
    while the other two phases prove it is off. A phase that exports counts for nothing (see drop_gone).
    """
    if any(x < 0 for x in p) or sum(ev.dp) <= 0:
        return False
    ph = _moved(ev, p)
    return bool(ph) and 2 * sum(p[i] < GONE_FRACTION * ev.dp[i] for i in ph) > len(ph)


def clearly_on(ev: Event, p: list[float]) -> bool:
    """Most of the phases it moved carry most of the step: it is really on (only this starts the count again)."""
    ph = _moved(ev, p)
    return bool(ph) and 2 * sum(p[i] >= GONE_ON_FRACTION * ev.dp[i] for i in ph) > len(ph)


def is_part(sig: Signature, cyc: Cycle) -> bool:
    """Whether the phases that rose are a part of a three-phase heater: one or two at one element's power each, or a short
    pulse on all three with less than that on some (the meter reads every ten seconds and caught it half way)."""
    per, top = sig.power_w / 3.0, max(abs(x) for x in cyc.dp)
    active = [abs(x) for x in cyc.dp if abs(x) >= 0.25 * top]
    if cyc.n_phases == 3:
        return (cyc.duration or 0.0) <= CAUGHT_S and all(a <= (1 + PARTIAL_TOL) * per for a in active)
    return all(abs(a - per) <= PARTIAL_TOL * per for a in active)


class NilmEngine:
    def __init__(self, store: Store, library: Library | None = None, threshold_w: float = 80.0,
                 mask_pred=None, model: Model | None = None):
        self.store = store
        self.library = library or Library.load_seed()
        self.detector = StepDetector(threshold_w=threshold_w)
        self.open: list[Event] = []
        self.offs: list[Event] = []         # recent off-steps that undid nothing by themselves
        self.model = model
        self.mask_pred = mask_pred          # callable(ts, step_w) -> bool, true while a known load runs (EV)
        self.local_hour = None              # callable(timestamp) -> hour of the day where the home is
        self.last_end: dict[str, float] = {}    # when each named appliance last ended a cycle
        self.judge = None                   # callable(signature, cycle) -> None (fine), "new" or "masked"
        self.namer = None                   # callable(cycle) -> name of a metered device, [(name, dp)] for several, or None
        self.measured = None                # callable() -> the names of the devices that measure themselves
        self.trim = None                    # callable(cycle, name) -> when the metered device's own power ended a long event, or None
        self.hint_name = lambda e: e        # entity id -> name to show for a hint
        self.trusted_hints: set[str] = set()  # hint devices the user listed in the options
        self.unreliable: set[str] = set()     # devices whose changes the meter never answers
        self.skip_existing = False          # history replay: do not store a cycle twice
        self._low: dict[int, tuple[int, float]] = {}    # open on-step -> (readings in a row far below it, since when)
        self.lone_offs: list[Event] = []                # off-steps that undid nothing (a load that ends in several steps)
        self._closed: list[tuple[float, float, list[float]]] = []   # the last closed pairs: (start, end, step)
        self.trace: list[tuple[float, float]] = []      # (time, load W after the measured devices) of the last hours
        self.phase_trace: list[tuple[float, tuple[float, ...]]] = []    # the same per phase
        self.raw_trace: list[tuple[float, tuple[float, ...]]] = []      # the meter's own power, nothing taken off
        self.gone_since: dict[int, float] = {}          # a step just dropped as gone -> when the house power fell away
        self.skipped = 0                    # cycles not stored because they already were
        self.refresh_personal()

    def drop_gone(self, ts: float, p: list[float]) -> list[Event]:
        """The open on-steps that the house power says cannot be on any more (nothing is stored for them).

        An on-step whose off-step was missed or merged stays open for hours. It is on only while its phases carry
        its power: when the meter's own power (before anything measured is taken off, so a charger or a group circuit
        cannot hide a load) stays under a quarter of the step on most of the phases it moved (another load on one phase
        does not keep it alive), for several readings over half a minute, it is gone. Readings that are neither clearly
        low nor clearly on (another load pulsing) neither count nor reset. Export (a negative phase)
        proves nothing, since the sun may be carrying the load:
        the count starts again.
        """
        if any(x < 0 for x in p):
            self._low.clear()
            return []
        self.raw_trace.append((ts, tuple(p)))
        while ts - self.raw_trace[0][0] > MAX_OPEN_S:
            self.raw_trace.pop(0)
        out = []
        seen: set[int] = set()
        for ev in self.open:
            key = id(ev)
            seen.add(key)
            if not far_below(ev, p):
                if clearly_on(ev, p):
                    self._low.pop(key, None)
                continue
            n, since = self._low.get(key, (0, ts))
            n += 1
            self._low[key] = (n, since)
            if n >= GONE_READINGS and ts - since >= GONE_S:
                out.append(ev)
        self._low = {k: v for k, v in self._low.items() if k in seen}
        for ev in out:
            self.open.remove(ev)
            self.gone_since[id(ev)] = self._low.pop(id(ev), (0, ts))[1]
        return out

    def keep_varying(self, gone: list[Event], ts: float) -> tuple[Cycle, float, bool] | None:
        """One event for a load that changed level and never paired its off-step (an induction hob), or None.

        Only when it is clear: on for VARY_MIN_S or more, VARY_MIN_W above the level before it on average (after the
        energy of the events that did pair inside it), no pause back at the base inside it (a pulsing heater is many
        loads), the load back at its base when it ended, and not a load a known device explains. Returns the cycle
        (start, the time it was back at its base, the steps added up), its mean power above the base and whether its
        level varied.
        """
        if not gone or not self.phase_trace:
            return None
        steps = [e for e in gone if sum(e.dp) > 0]
        if not steps:
            return None
        start = min(e.ts for e in steps)
        end = min(self.gone_since.get(id(e), ts) for e in gone)
        for e in gone:
            self.gone_since.pop(id(e), None)
        if end - start < VARY_MIN_S:
            return None
        # Only the phases this load is on: an oven that comes on on another phase meanwhile is not part of it.
        dp = [sum(e.dp[i] for e in steps) for i in range(3)]
        lines = active_lines(dp)
        trace = self._trace_on(lines)
        before = sorted(w for t, w in trace if start - VARY_BASE_S <= t < start)
        if not before:
            return None                 # not seen before it began (a restart): nothing to measure it against
        base = before[len(before) // 2]
        inside = [(t, w) for t, w in trace if start <= t <= end]
        after = [w for t, w in trace if end <= t <= ts][-3:]
        if len(inside) < 4 or not after or sum(after) / len(after) > base + VARY_BACK_W:
            return None
        if sum(w <= base + VARY_DIP_W for _t, w in inside) > VARY_DIP_SHARE * len(inside):
            return None
        wh = sum(max(0.0, (a[1] + b[1]) / 2 - base) * (b[0] - a[0]) for a, b in zip(inside, inside[1:])) / 3600.0
        wh = max(0.0, wh - self.store.wh_inside(start, end, lines))      # what paired events inside it already count
        mean = wh * 3600.0 / (end - start)
        if mean < VARY_MIN_W or self.store.has_masked_between(start, end):
            return None
        if self.mask_pred is not None and self.mask_pred(start, mean):
            return None
        levels = sorted(w for _t, w in inside)
        spread = (levels[int(0.9 * (len(levels) - 1))] - levels[int(0.1 * (len(levels) - 1))]) / max(mean, 1.0)
        dp = [x if i in lines else 0.0 for i, x in enumerate(dp)]
        scale = mean / max(sum(abs(x) for x in dp), 1.0)
        cyc = Cycle(start, end, [x * scale for x in dp], [0.0, 0.0, 0.0], max(e.rise_s for e in steps), True)
        return cyc, mean, spread > 0.3

    def _trace_on(self, lines) -> list[tuple[float, float]]:
        """The load of the last hours on some of the phases only."""
        return [(t, sum(p[i] for i in lines if i < len(p))) for t, p in self.phase_trace]

    def store_varying(self, kept: tuple[Cycle, float, bool]) -> Result | None:
        """Store a load that changed level as one event. It gets the name of the user's own appliance that changes level on
        the same phases once enough of its runs were named; before that it is a suggestion in the list of events."""
        cyc, mean, varied = kept
        if self.skip_existing and self.store.has_cycle_near(cyc):
            self.skipped += 1
            return None
        top = self.library.match(cyc)
        sig, sc = top[0] if top else (None, 0.0)
        sure = sig is not None and sig.changing and sig.n >= CHANGING_EXAMPLES and sc >= CONFIDENT and not any(
            o.changing and o.name != sig.name and v >= sc - CLOSE for o, v in top[1:])
        label, src, status = (sig.name, "auto:personal", "auto") if sure else (None, None, "new")
        cid = self.store.add_cycle(cyc, sig.id if sig else None, sc, label, src, status, mean_w=mean, varied=varied)
        return Result(cid, cyc, sig, sc, label, top, status, src, varied=True)

    def refresh_personal(self) -> None:
        personal = self.store.personal_signatures()
        if self.measured is not None:
            # an appliance that a plug or a meter of its own measures now is named by that, not by what it once was taught as
            gone = {w for n in self.measured() for w in [frozenset(re.findall(r"[^\W_]+", n.casefold()))] if w}
            personal = [sg for sg in personal
                        if not (words := frozenset(re.findall(r"[^\W_]+", sg.name.casefold()))) or not any(words <= g for g in gone)]
        self.library.sigs = [s for s in self.library.sigs if s.source != "personal"] + personal

    # ------------------------------------------------------------------
    def feed(self, ts: float, p: list[float], q: list[float] | None = None) -> list[Result]:
        results: list[Result] = []
        self.trace.append((ts, sum(max(0.0, x) for x in p)))
        self.phase_trace.append((ts, tuple(max(0.0, x) for x in p)))
        for kept in (self.trace, self.phase_trace):
            while kept and ts - kept[0][0] > MAX_OPEN_S:
                kept.pop(0)
        for ev in self.detector.feed(ts, p, q):
            r = self._handle(ev)
            if isinstance(r, list):
                results.extend(r)
            elif r:
                results.append(r)
        self.open = [e for e in self.open if ts - e.ts < MAX_OPEN_S]
        return results

    def _pairs(self, on: Event, off: Event) -> bool:
        for a, b in zip(on.dp, off.dp):
            if abs(a) < 1 and abs(b) < 1:
                continue
            if abs(a + b) > max(40.0, PAIR_TOL * max(abs(a), abs(b))):
                return False
        return True

    @staticmethod
    def _similar(a: list[float], b: list[float]) -> bool:
        return all(abs(x - y) <= max(40.0, PAIR_TOL * max(abs(x), abs(y))) for x, y in zip(a, b))

    def _stale(self, on: Event, off_ts: float) -> bool:
        """Pairing this on-step with an off-step now would span several later pairs of its own size, with the meter back
        at the base between them: its own off-step was lost, and the pulses in between are not part of it."""
        later = [c for c in self._closed if c[0] > on.ts and c[1] < off_ts and self._similar(c[2], on.dp)]
        if len(later) < STALE_PAIRS:
            return False
        before = sorted(w for t, w in self.trace if on.ts - VARY_BASE_S <= t < on.ts)
        if not before:
            return True
        base = before[len(before) // 2]
        back = sum(1 for t, w in self.trace if on.ts < t < off_ts and w <= base + max(VARY_BACK_W, 0.25 * on.total))
        return back >= STALE_PAIRS

    def _was_off(self, dp: list[float], start: float, end: float) -> bool:
        """Between an on-step and an off-step the meter often showed less than the load itself draws: they are the start of
        one pulse and the end of a later one (a sauna's thermostat), not one load. Measured on the meter's own power, so
        that no other load and no measured device can make a running load look off; too few readings prove nothing."""
        if end - start <= OFF_CHECK_S:
            return False
        lines = active_lines(dp)
        first = bisect_right(self.raw_trace, start, key=lambda x: x[0])     # twelve hours of readings: only look between
        last = bisect_left(self.raw_trace, end, key=lambda x: x[0])
        inside = [p for _t, p in self.raw_trace[first:last]]
        low = sum(2 * sum(p[i] < OFF_FRACTION * abs(dp[i]) for i in lines if i < len(p)) > len(lines) for p in inside)
        return low >= OFF_READINGS and low > VARY_DIP_SHARE * len(inside)

    def _is_dip_end(self, ev: Event) -> bool:
        """An on-step that undoes an off-step of the same size seconds ago, while a bigger load is on, is the end of a
        dip in that load (an element switching off for a moment): neither step is an event."""
        if not any(o.total > 1.2 * ev.total for o in self.open):
            return False
        for e in reversed(self.lone_offs):
            if 0 <= ev.ts - e.ts <= DIP_S and self._pairs(ev, e):
                self.lone_offs.remove(e)
                return True
        return False

    def _back_at_base(self, on: Event) -> bool:
        """The load is back at the level it started from (what the meter showed just before the on-step)."""
        before = sorted(w for t, w in self.trace if on.ts - VARY_BASE_S <= t < on.ts)
        if not before or not self.trace:
            return False
        base = before[len(before) // 2]
        return self.trace[-1][1] <= base + max(VARY_BACK_W, 0.25 * on.total)

    def _chain(self, ev: Event) -> list[Result] | None:
        """An off-step that pairs with no on-step by itself, but with the earlier lone off-steps it ends one open on-step
        together (a heater whose elements switch off one after the other): the on-step is closed as one piece for each
        step, so the energy is right, and the pieces are one run."""
        for i in range(len(self.open) - 1, -1, -1):
            on = self.open[i]
            if not self._back_at_base(on):          # a load that only stepped down is still running
                continue
            cand = [e for e in self.lone_offs if e.ts > on.ts and all(
                -d <= a + 40.0 for d, a in zip(e.dp, on.dp))][-(CHAIN_MAX - 1):]
            for k in range(1, len(cand) + 1):
                for combo in combinations(cand, k):
                    parts = [*combo, ev]
                    if any(-sum(e.dp) < CHAIN_MIN * on.total for e in parts):
                        continue
                    merged = Event(ts=ev.ts, dp=[sum(e.dp[j] for e in parts) for j in range(3)])
                    if abs(on.total + merged.total) <= CHAIN_TOL * on.total and self._pairs(on, merged) \
                            and not self._was_off(on.dp, on.ts, min(e.ts for e in parts)):
                        self.open.pop(i)
                        for e in combo:
                            self.lone_offs.remove(e)
                        out = []
                        for e in parts:
                            got = self._close(Cycle(on.ts, e.ts, [-d for d in e.dp], on.dq, on.rise_s))
                            out.extend(got if isinstance(got, list) else [got] if got else [])
                        self._one_run(out)
                        return out
        return None

    def _one_run(self, pieces: list[Result]) -> None:
        """The pieces of one load are one appliance: the piece the library knows best (the user's own appliance first)
        names the others, also over a starter guess of a smaller part."""
        auto = [r for r in pieces if r.label and r.status == "auto"]
        if not auto:
            return
        named = max(auto, key=lambda r: (str(r.source).startswith("auto:personal"), r.score))
        for r in pieces:
            if r is not named and (r.label, r.status) != (named.label, "auto"):
                self.store.db.execute("UPDATE cycles SET label=?, label_src='auto:run', status='auto', score=? WHERE id=?",
                                      (named.label, named.score, r.cycle_id))
                self.store.db.commit()
                r.label, r.status, r.source, r.score = named.label, "auto", "auto:run", named.score

    def _split_off(self, ev: Event) -> Result | list[Result] | None:
        moved = [j for j in range(3) if abs(ev.dp[j]) >= SPLIT_MIN_W]
        if len(moved) < 2:
            return None
        for i in range(len(self.open) - 1, -1, -1):
            on = self.open[i]
            act = [j for j in range(3) if abs(on.dp[j]) >= 40.0]
            if len(act) != 1 or act[0] not in moved:
                continue
            j = act[0]
            mine = Event(ts=ev.ts, dp=[ev.dp[k] if k == j else 0.0 for k in range(3)],
                         dq=[ev.dq[k] if k == j else 0.0 for k in range(3)])
            if not self._pairs(on, mine) or self._stale(on, ev.ts) or self._was_off(on.dp, on.ts, ev.ts):
                continue
            self.open.pop(i)
            out = self._close(Cycle(on.ts, ev.ts, on.dp, on.dq, on.rise_s))
            rest = Event(ts=ev.ts, dp=[0.0 if k == j else ev.dp[k] for k in range(3)],
                         dq=[0.0 if k == j else ev.dq[k] for k in range(3)], rise_s=ev.rise_s)
            more = self._handle(rest)
            res = [x for x in (out if isinstance(out, list) else [out]) if x]
            res += [x for x in (more if isinstance(more, list) else [more]) if x]
            return res or None
        return None

    def _handle(self, ev: Event) -> Result | list[Result] | None:
        if ev.is_on:
            if self._is_dip_end(ev):
                return None
            self.open.append(ev)
            return None
        # off-step: find the most recent open on-step that it undoes
        for i in range(len(self.open) - 1, -1, -1):
            if self._pairs(self.open[i], ev) and not self._stale(self.open[i], ev.ts) \
                    and not self._was_off(self.open[i].dp, self.open[i].ts, ev.ts):
                on = self.open.pop(i)
                return self._close(Cycle(on.ts, ev.ts, on.dp, on.dq, on.rise_s))
        # Three-phase loads often start phase by phase a few seconds apart:
        # try to undo the off-step with 2-3 recent on-steps taken together.
        recent = [e for e in self.open if ev.ts - e.ts < MAX_OPEN_S][-6:]
        for k in (2, 3):
            for combo in combinations(recent, k):
                if max(e.ts for e in combo) - min(e.ts for e in combo) > STAGGER_S:
                    continue
                merged = Event(ts=min(e.ts for e in combo),
                               dp=[sum(e.dp[i] for e in combo) for i in range(3)],
                               dq=[sum(e.dq[i] for e in combo) for i in range(3)],
                               rise_s=max(e.rise_s for e in combo))
                if self._pairs(merged, ev) and not self._was_off(merged.dp, max(e.ts for e in combo), ev.ts):
                    for e in combo:
                        self.open.remove(e)
                    return self._close(Cycle(merged.ts, ev.ts, merged.dp, merged.dq, merged.rise_s))
        # The phases of one load may also fall a reading apart (one was read across its edge):
        # undo one recent on-step with two or three off-steps taken together.
        self.offs = [e for e in self.offs if ev.ts - e.ts <= OFF_STAGGER_S] + [ev]
        for k in (2, 3):
            for combo in combinations(self.offs, k):
                if ev not in combo:
                    continue
                merged = Event(ts=max(e.ts for e in combo),
                               dp=[sum(e.dp[i] for e in combo) for i in range(3)],
                               dq=[sum(e.dq[i] for e in combo) for i in range(3)])
                for i in range(len(self.open) - 1, -1, -1):
                    if self._pairs(self.open[i], merged) and not self._was_off(
                            self.open[i].dp, self.open[i].ts, min(e.ts for e in combo)):
                        on = self.open.pop(i)
                        self.offs = [e for e in self.offs if e not in combo]
                        return self._close(Cycle(on.ts, merged.ts, on.dp, on.dq, on.rise_s))
        # When nothing else undoes it: a single-phase on-step whose off-step fell together with a change on another phase: undo it with its own
        # phase of the step; what the other phases did is a step of its own.
        split = self._split_off(ev)
        if split is not None:
            return split
        got = self._chain(ev)
        if got is not None:
            return got
        self.lone_offs = [e for e in self.lone_offs if ev.ts - e.ts <= LONE_OFF_S] + [ev]
        return None   # off-step without a known start (e.g. before start-up)

    def _close(self, cyc: Cycle) -> Result | list[Result] | None:
        self._closed = (self._closed + [(cyc.start, cyc.end or cyc.start, list(cyc.dp))])[-STALE_KEEP:]
        if self.skip_existing and self.store.has_cycle_near(cyc):
            self.skipped += 1
            return None
        masked = self.mask_pred(cyc.start, cyc.total_w) if self.mask_pred else None
        if masked:
            # EV charging or a metered device changing: handled elsewhere
            name = masked if isinstance(masked, str) else "masked"
            cid = self.store.add_cycle(cyc, label=name, label_src="mask", status="masked")
            return Result(cid, cyc, None, 0.0, name, [], "masked", "mask")
        if self.namer is not None:
            # a device that measures its own power rose by the same amount: exact
            named = self.namer(cyc)
            if isinstance(named, str):
                over = self.trim(cyc, named) if self.trim is not None else None
                if over is not None and cyc.start < over < (cyc.end or 0.0):
                    # the device's own power stopped long before the meter's step ended: the rest is not its
                    cyc = Cycle(cyc.start, over, cyc.dp, cyc.dq, cyc.rise_s)
                cid = self.store.add_cycle(cyc, None, 1.0, named, "metered", "auto")
                return Result(cid, cyc, None, 1.0, named, [], "auto", "metered")
            if named:
                # Two measured devices switched together: an event for each, with its own share of the step.
                out = []
                total = cyc.total_w
                for name, dp in named:
                    share = sum(abs(x) for x in dp) / total if total else 0.0
                    part = Cycle(cyc.start, cyc.end, list(dp), [x * share for x in cyc.dq], cyc.rise_s)
                    cid = self.store.add_cycle(part, None, 1.0, name, "metered", "auto")
                    out.append(Result(cid, part, None, 1.0, name, [], "auto", "metered"))
                return out
        ctx = self.store.context_near(cyc.start)
        top = self.library.match(cyc, hour=self.local_hour(cyc.start) if self.local_hour else None)
        sig, sc = (top[0] if top else (None, 0.0))
        unsure = False
        part = self._partial(cyc, sure=sig is not None and sc >= CONFIDENT)
        if part is not None:                    # one or two elements of a heater that is running
            cid = self.store.add_cycle(cyc, part.id, CONFIDENT, part.name, "auto:" + part.source, "auto")
            return Result(cid, cyc, part, CONFIDENT, part.name, top, "auto", "auto:" + part.source)
        if sig is not None and sig.source in ("seed", "community"):
            mine = self.library.same_load(cyc)
            if mine is not None:                # the user's own appliance at this power: never a starter name
                sig, sc = mine[0], max(mine[1], CONFIDENT)
            else:                               # two different kinds fit about as well: power cannot tell
                unsure = cyc.total_w >= BIG_W and any(
                    o.category != sig.category and v >= sc - CLOSE for o, v in top[1:])
                # Two appliances this home is known to have (a named model, a description) that fit
                # about as well: a dishwasher and a washing machine both heat at 2 kW. Ask, do not pick.
                known = lambda x: x.source == "seed" and x.id.startswith(("model:", "desc:"))  # noqa: E731
                if known(sig) and any(known(o) and o.name != sig.name and v >= sc - CLOSE for o, v in top[1:]):
                    unsure = True
        label, src, status = None, None, "new"
        if self.model is not None:
            cls, pm = self.model.predict(cyc)
            msig = next((x for x in self.library.sigs if x.id == cls), None)
            personal_sure = sig is not None and sig.source == "personal" and sc >= CONFIDENT
            if msig is not None and pm >= MODEL_CONFIDENT and not personal_sure:
                sig, sc = msig, pm
                label, src = msig.name, "auto:model"
                status = "masked" if msig.mask else "auto"
        if label is not None:
            pass
        elif sig and sc >= CONFIDENT and not unsure and not self._far_personal(sig, cyc):
            verdict = self.judge(sig, cyc) if self.judge else None
            if verdict == "masked":             # a measured device explains it (a charger changing power)
                label, src, status = "masked", "mask", "masked"
            elif verdict is None and self._can_name_live(sig, sc, cyc):
                label, src, status = sig.name, "auto:" + sig.source, "masked" if sig.mask else "auto"
        elif ctx:
            label, src, status = self._hint(cyc, {r["entity"] for r in ctx})
        if label and status == "auto":
            if sig is None or sig.name != label or not sig.elements or cyc.n_phases == 3:
                self.last_end[label] = cyc.end or cyc.start     # (a part of a heater does not keep it running)
        cid = self.store.add_cycle(cyc, sig.id if sig else None, sc, label, src, status)
        return Result(cid, cyc, sig, sc, label, top, status, src)

    def _partial(self, cyc: Cycle, sure: bool) -> Signature | None:
        """A heater with an element per phase (`elements` in the data) that is running now, and a
        pulse of one element's power on one or two phases: the same heater.

        Two phases at once is taken even over another match (little else does that); one phase
        only when nothing else fits, since a kettle on that phase looks the same.
        """
        if self.library.blind or (sure and cyc.n_phases == 1):
            return None         # (one total power: an element per phase cannot be seen)
        for s in sorted(self.library.sigs, key=lambda x: x.source != "personal"):
            if not s.elements or s.phases != 3 or (cyc.n_phases == 3 and (s.source != "personal" or whole_load(s, cyc))) \
                    or (s.source == "seed" and s.id in self.library.skip):
                continue
            last = self.last_end.get(s.name)
            if last is None or not (0 <= cyc.start - last <= PARTIAL_S):
                continue
            if is_part(s, cyc) and (self.judge is None or self.judge(s, cyc) is None):
                return s
        return None

    def _hint(self, cyc: Cycle, entities: set[str]) -> tuple[str | None, str | None, str]:
        """Devices that changed when the cycle started.

        Each co-occurrence is counted per kind of cycle (power and phases). A device the
        user listed as a hint names the cycle at once when it is the only one that changed (several: it is
        suggested); a discovered one only after it has
        shown up with this kind of cycle before, and it names the cycle automatically
        once it has done so at least AUTO_HINT_N times and in AUTO_HINT_SHARE of cases.
        """
        entities = {e for e in entities if (e not in self.unreliable or e in self.trusted_hints)
                    and self.fits(e, cyc)}
        bucket = cycle_bucket(cyc.n_phases, cyc.total_w)
        if entities:
            self.store.add_assoc(bucket, entities)
        best = self.store.best_assoc(bucket)
        trusted = sorted(entities & self.trusted_hints)
        if len(trusted) == 1 and len(entities) == 1:
            # a device the owner listed switched on as the load began, and nothing else did: that is it, at once
            return self.hint_name(trusted[0]), "auto:hint", "auto"
        if best is None or best[0] not in entities:
            if trusted:
                return self.hint_name(trusted[0]), "context", "new"
            return None, None, "new"
        entity, count, total = best
        if count >= AUTO_HINT_N and count / total >= AUTO_HINT_SHARE:
            return self.hint_name(entity), "auto:hint", "auto"
        if count >= 2 or entity in self.trusted_hints:
            return self.hint_name(entity), "context", "new"
        return None, None, "new"

    def fits(self, entity: str, cyc: Cycle) -> bool:
        """A hint must be possible: a device called Fridge does not explain 6 kW on three phases."""
        return name_fits(self.library.sigs, self.hint_name(entity), cyc.n_phases, cyc.total_w, self.library.blind)

    def late_hint(self, entity: str, ts: float, window: float = 180.0) -> int:
        """A hint that is only known after the fact (a temperature that began to rise at ts).

        Counts it for the cycles that started around ts and suggests it for the ones nobody
        has named. Returns how many cycles got the suggestion.
        """
        n = 0
        if entity in self.unreliable and entity not in self.trusted_hints:
            return 0
        for cid, cyc, row in self.store.cycles_near(ts, window):
            if row["status"] not in ("new", "auto") or not self.fits(entity, cyc):
                continue
            bucket = cycle_bucket(cyc.n_phases, cyc.total_w)
            self.store.add_assoc(bucket, {entity})
            if row["status"] == "new" and (row["label"] is None or row["label_src"] == "context"):
                best = self.store.best_assoc(bucket)
                if best and best[0] == entity and (best[1] >= 2 or entity in self.trusted_hints):
                    self.store.set_suggestion(cid, self.hint_name(entity))
                    n += 1
        return n

    # ------------------------------------------------------------------
    def update_reliability(self, since: float) -> set[str]:
        """Which followed devices the meter never reacts to (another building, or no load behind them)."""
        got = self.store.reliability(since)
        self.unreliable = {e for e, (total, hits) in got.items()
                           if total >= UNRELIABLE_MIN and hits / total < UNRELIABLE_SHARE}
        return self.unreliable

    def active_estimates(self) -> list[tuple[Event, Signature | None, float]]:
        """Currently open on-steps with the best guess from power alone."""
        out = []
        for ev in self.open:
            c = Cycle(ev.ts, None, ev.dp, ev.dq, ev.rise_s)
            top = self.library.match(c, 1)
            out.append((ev, top[0][0] if top else None, top[0][1] if top else 0.0))
        return out

    def _learn(self, name: str, category: str) -> None:
        """The owner named an event: what is taught is read again from all that was named, by how far each can be trusted.
        A category the owner gives is the appliance's; "other" leaves what it had."""
        self.store.rebuild_personal(keep_foreign=True)
        if category != "other":
            self.store.db.execute("UPDATE personal SET category=? WHERE name=?", (category, name))
            self.store.db.commit()

    def label(self, cycle_id: int, name: str, category: str = "other") -> None:
        """User labels a cycle: this also teaches a personal signature."""
        got = self.store.get_cycle(cycle_id)
        if not got:
            return
        cyc, row = got
        self.store.set_label(cycle_id, name, "user", time.time())
        if not row["mean_w"]:           # a load kept as one event while it changed level has no one power to recognise it by
            self._learn(name, category)
        self.refresh_personal()
        self.reclassify()

    def label_group(self, ids: list[int], pick: int, name: str, category: str = "other") -> int:
        """The user names a group of events with one answer. All are named, but the learning gets one example, from
        the event closest to the group's typical power (or `pick` when that cannot be told): one tap is one
        confirmation of one pattern. The others carry the source 'group', which the rebuild from the user's namings
        does not count. Returns how many events were named."""
        cycles = {cid: got[0] for cid in ids if (got := self.store.get_cycle(cid))}
        if not cycles:
            return 0
        powers = sorted(c.total_w for c in cycles.values())
        typical = powers[len(powers) // 2]
        learn_id = min(cycles, key=lambda i: (abs(cycles[i].total_w - typical), i != pick))
        for cid in cycles:
            self.store.set_label(cid, name, "user" if cid == learn_id else "group", time.time() if cid == learn_id else None)
        if not (self.store.get_cycle(learn_id)[1]["mean_w"]):      # a load kept while it changed level: no signature
            self._learn(name, category)
        self.refresh_personal()
        self.reclassify()
        return len(cycles)

    def _can_name_live(self, sig: Signature, score: float, cyc: Cycle) -> bool:
        if sig.source != "personal" or not self.too_weak(sig, score, cyc):
            return True
        # A live pulse can belong to a longer run the user already named (the elements of a sauna heater switching):
        # when it is a clear fit, or at the power of that very appliance, which the user's own load always is.
        if sig.longest_example_s < SHORT_S:
            return False
        if score >= ONE_EXAMPLE_SCORE:
            return True
        mine = self.library.same_load(cyc)
        return mine is not None and mine[0].id == sig.id

    @staticmethod
    def _far_personal(sig, cyc) -> bool:
        """A name the user taught (one power level of an appliance) is not given to an event of another power: a signature
        learnt once is tolerant (30 %), and a part of a bigger load must not take the name of a smaller appliance."""
        power = getattr(sig, "power_w", None)
        return getattr(sig, "source", None) == "personal" and bool(power) and abs(cyc.total_w - power) > PERSONAL_POWER_REL * power

    @staticmethod
    def too_weak(sig, score: float, cyc) -> bool:
        """A guess from a thin personal signature is not enough to name an event by itself: a blip shorter than
        SHORT_S needs a signature of SHORT_EXAMPLES examples, and a signature of one example a clear fit."""
        n = getattr(sig, "n", 0) or 0
        if NilmEngine._far_personal(sig, cyc):
            return True
        if cyc.duration is not None and cyc.duration < SHORT_S and n < SHORT_EXAMPLES:
            return True
        return n <= 1 and score < ONE_EXAMPLE_SCORE

    def misnamed(self, own: Signature, names: set[str]) -> tuple[list, list]:
        """The events named as the user's three-phase heater (under any of `names`): those that cannot be it, being neither
        the heater on all its phases at its power nor a part of it while it was on, and those that can, as they are kept."""
        wrong, right, last = [], [], None
        for cid, cyc, name in self.store.auto_cycles(names):
            if whole_load(own, cyc):
                last = max(last or 0.0, cyc.end)
                right.append((cid, cyc, name))
            elif last is None or cyc.start - last > PARTIAL_S or not is_part(own, cyc):
                wrong.append((cid, cyc, name))
        return wrong, right

    def reclassify(self) -> int:
        """Name earlier unknown cycles that now match one of the user's own signatures.

        Only personal signatures are used, so naming one sauna cycle names the
        sauna's earlier cycles too, but the generic starter library never
        overwrites unknown cycles after the fact. Returns how many were named.
        """
        named = 0
        for cid, cyc in self.store.unlabelled_cycles():
            if cyc.changing:
                continue                # named live or by the user, never after the fact from one example
            personal = [(s, v) for s, v in self.library.match(cyc) if s.source == "personal"]
            if not personal or personal[0][1] < CONFIDENT:
                mine = self.library.same_load(cyc) if cyc.total_w >= BIG_W else None
                personal = [(mine[0], max(mine[1], CONFIDENT))] if mine else []
            if personal and personal[0][1] >= CONFIDENT:
                sig, sc = personal[0]
                if self.judge and self.judge(sig, cyc) is not None:
                    continue
                if self.too_weak(sig, sc, cyc):
                    continue            # left for the user to name: a wrong guess would teach itself
                self.store.set_auto_label(cid, sig.id, sc, sig.name, "auto:personal")
                named += 1
        return named
