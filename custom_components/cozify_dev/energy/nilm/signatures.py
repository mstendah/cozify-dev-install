"""Signatures, cycles and matching."""
from __future__ import annotations

import functools

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

LIB_DIR = Path(__file__).parent / "library"


@dataclass
class Cycle:
    """An on-step paired with its off-step (or still open)."""

    start: float
    end: float | None
    dp: list[float]                 # per phase, on-step
    dq: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rise_s: float = 0.0
    changing: bool = False          # a load that changed level, kept as one event (dp is its mean power)

    @property
    def duration(self) -> float | None:
        return None if self.end is None else self.end - self.start

    @property
    def total_w(self) -> float:
        return sum(abs(x) for x in self.dp)

    @property
    def split(self) -> list[float]:
        total = self.total_w
        return [abs(x) / total for x in self.dp] if total else [0.0, 0.0, 0.0]

    @property
    def q_ratio(self) -> float:
        total = self.total_w
        return sum(abs(x) for x in self.dq) / total if total else 0.0

    @property
    def n_phases(self) -> int:
        m = max((abs(x) for x in self.dp), default=0)
        return sum(1 for x in self.dp if m and abs(x) >= 0.25 * m)

    @property
    def lines(self) -> frozenset[int]:
        return active_lines(self.dp)


def active_lines(dp) -> frozenset[int]:
    """The phases a step is on (0 = L1): those with at least a quarter of the strongest one's power."""
    top = max((abs(x) for x in dp), default=0)
    return frozenset(i for i, x in enumerate(dp) if top and abs(x) >= 0.25 * top)


def lines_text(dp) -> str:
    """The phases of a step as people write them: "L2", "L1+L3"."""
    return "+".join(f"L{i + 1}" for i in sorted(active_lines(dp)))


@dataclass
class Signature:
    id: str
    name: str
    category: str
    phases: int                      # 1 or 3 (active phases)
    power_w: float                   # total on-step
    power_tol: float                 # relative tolerance, e.g. 0.25
    dur_min_s: float = 0.0
    dur_max_s: float = 1e9
    source: str = "seed"             # seed | personal | community
    confidence: float = 0.5          # prior for this entry
    mask: bool = False               # known and handled elsewhere (e.g. EV)
    n: int = 0
    # The shape of the on-step, learned from the cycles the user named (None: not known).
    split: list[float] | None = None   # share of the power on each phase (L1, L2, L3)
    rise_s: float | None = None        # how long the power took to rise (a heater: at once; a charger: ramps)
    q_ratio: float | None = None       # reactive power relative to active (a heater: none; a motor: clear)
    # Knowledge that comes from the data files (library/seed.json, library/models.json), not from code:
    kind: str = ""                     # which household appliance this is (sauna, ev, dishwasher ...)
    elements: bool = False             # equal elements, one per phase, switched one at a time by a thermostat
    hours: dict | None = None          # added to the score by the time of day, e.g. {"night": 0.12}
    model: str = ""                    # brand and model, when the signature is of a known model
    sorted_split: bool = False         # the split is compared without the phase names (a shared signature)
    longest_example_s: float = 0.0    # measured duration before the matching range is widened
    changing: bool = False             # a load that changes level (a hob): compared by phases and mean power only
    period_max_s: float = 0.0          # the longest on/off period of a run it can be guessed for (a thermostat cycles fast)
    rhythm: tuple | list = ()          # the rhythms of a run it can be guessed for (cycling, bursts, steady); empty: any
    block_max_s: float = 0.0           # the longest unbroken block it can make by itself (0: no limit): a longer event is not it
    weak: bool = False                 # taught only by doubtful examples: a suggestion, never a name by itself


@functools.lru_cache(maxsize=1)
def starter_block_max() -> dict[str, float]:
    """The longest unbroken block of each kind of appliance in the starter library ({"sauna": 7200.0}), read once. The
    user's own appliance of a kind takes its limit from here, since one named example cannot tell it."""
    try:
        sigs = json.loads((LIB_DIR / "seed.json").read_text(encoding="utf-8")).get("signatures", [])
    except (OSError, ValueError):
        return {}
    out: dict[str, float] = {}
    for s in sigs:
        if s.get("kind") and s.get("block_max_s"):
            out[s["kind"]] = max(out.get(s["kind"], 0.0), float(s["block_max_s"]))
    return out


def bucket_of(phases: int, total_w: float) -> str:
    """Cycles of about the same power and phase count are one kind of cycle (20 % wide)."""
    return f"{phases}:{round(math.log(max(total_w, 50.0)) / math.log(1.2))}"


def _norm(text: str) -> str:
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


@functools.lru_cache(maxsize=1)
def load_models() -> list[dict]:
    """The model catalogue, read once (reading a file inside Home Assistant's event loop blocks it)."""
    try:
        return json.loads((LIB_DIR / "models.json").read_text(encoding="utf-8")).get("models", [])
    except (OSError, ValueError):
        return []


def find_model(kind: str, text: str) -> dict | None:
    """The catalogue entry a typed brand and model means ("harvia kivi pi70", "PI70E"), if any."""
    typed = _norm(text)
    if len(typed) < 3:
        return None
    for entry in load_models():
        if entry.get("kind") != kind:
            continue
        names = [f"{entry['brand']} {entry['model']}", entry["model"], *entry.get("aliases", [])]
        if any(_norm(n) and (_norm(n) == typed or _norm(n) in typed) for n in names if len(_norm(n)) >= 4):
            return entry
    return None


BUILT_IN_GUESSES = ("seed", "community")     # starting guesses, never the user's own
COMMUNITY_YIELD = 0.55    # a shared signature is only offered when nothing built in fits at least this well


def community_signature(item: dict, seeds: list["Signature"]) -> "Signature":
    """A signature from an entry of the shared library (already checked by library_core.validate_item).
    It borrows the name and group of the starter signature of the same kind, else the type in plain words."""
    from ..appliance_types import TYPE_KIND, TYPES
    kind = TYPE_KIND.get(item["type"], "")
    base = next((s for s in seeds if kind and s.kind == kind and s.source == "seed" and not s.id.startswith(("model:", "desc:"))), None)
    watts = item["power_w"]
    total = float(sum(watts))
    lo, hi = item["duration_min"]
    who = " ".join(x for x in (item.get("brand"), item.get("model")) if x)
    key = _norm(f"{item['type']}{who}{int(total)}{item['phases']}{item['meter']}")
    return Signature(
        id=f"community:{key}", name=base.name if base else item["type"].replace("_", " ").capitalize(),
        category=base.category if base else TYPES[item["type"]], phases=item["phases"], power_w=total,
        power_tol=0.15 if item.get("approved") else 0.2, dur_min_s=lo * 30.0,
        dur_max_s=max(hi * 120.0, lo * 180.0, 600.0), source="community",
        confidence=0.55 if item.get("approved") else 0.4, n=item["n"], split=[w / total for w in watts] if len(watts) == 3 else None,
        q_ratio=item.get("reactive_ratio"), kind=kind, model=who, sorted_split=len(watts) == 3)


STRICT_NAMES = ("cooling", "sauna", "ev")   # names whose power is known well enough to rule a cycle out


def name_fits(sigs, name: str, phases: int, total_w: float, blind: bool = False) -> bool:
    """Can a device called this draw a cycle like this? A fridge is not 6 kW on three phases.

    Only for names that mean a fridge or freezer, a sauna or a charger; the starter signatures
    of that kind give the range (twice their tolerance). Any other name: not known, so yes.
    blind: the meter shows one total, so the phases are not known and only the power counts.
    """
    from .categories import guess_category
    cat = guess_category(name or "")
    if cat not in STRICT_NAMES:
        return True
    mine = [s for s in sigs if s.source == "seed" and cat in (s.category, s.kind)]
    if not mine:
        return True
    for s in mine:
        lo, hi = s.power_w * (1 - 2 * s.power_tol), s.power_w * (1 + 2 * s.power_tol)
        if (blind or phases == s.phases) and lo <= total_w <= hi:
            return True
        if s.elements and s.phases == 3 and phases in (1, 2) and phases * lo / 3 <= total_w <= phases * hi / 3:
            return True
    return False


def _gauss(rel_err: float, tol: float) -> float:
    return math.exp(-0.5 * (rel_err / max(tol, 1e-6)) ** 2)


def phases_fit(sig: Signature, cyc: Cycle, blind: bool = False) -> bool:
    """Whether the cycle is on as many phases as the appliance (always, when the meter shows one total)."""
    return blind or sig.phases == cyc.n_phases or (sig.phases == 3 and cyc.n_phases >= 2)


EVEN_SHARE = 0.07       # each phase's share of the power this close to a third: evenly on three phases
OWN_POWER = 0.15        # the user's own three-phase heater is an event within this share of its power


def even_split(split) -> bool:
    """Whether a load is spread evenly on the three phases."""
    return bool(split) and len(split) == 3 and all(abs(x - 1.0 / 3.0) <= EVEN_SHARE for x in split)


def whole_load(sig: Signature, cyc: Cycle, blind: bool = False) -> bool:
    """The user's own appliance that loads three phases evenly is that only when all three rise evenly, and a heater only
    at its own power: one phase of it by itself is something else (a part of it while it runs: the engine's `_partial`)."""
    if blind or sig.source != "personal" or sig.changing or sig.phases != 3 or not even_split(sig.split):
        return True
    if cyc.n_phases != 3 or not even_split([abs(x) for x in cyc.split]):
        return False
    return not sig.elements or abs(cyc.total_w - sig.power_w) <= OWN_POWER * sig.power_w


def without_parts(sigs: list[Signature]) -> list[Signature]:
    """The user's signatures without those learned from a part of a three-phase heater: a pulse on one or two phases that
    was given the heater's name (the meter caught half of it) is not a second appliance of one phase."""
    whole = [s for s in sigs if s.elements and s.phases == 3 and even_split(s.split)]
    return [s for s in sigs if s.changing or s.phases == 3 or not any(
        w.name == s.name and abs(s.power_w / max(s.phases, 1) - w.power_w / 3.0) <= PART_POWER * w.power_w / 3.0 for w in whole)]


PART_POWER = 0.3        # the power per phase of such a part, against the heater's own
WRONG_PHASE = 0.1       # what is left of the score on a phase the user's own appliance has never used


def other_phase(sig: Signature, cyc: Cycle, blind: bool = False) -> bool:
    """The user's own appliance, and a cycle on none of the phases it was learned on. In a home an appliance stays on its
    phase, so a toaster on L2 is not a load on L1 (not ruled out completely: a kettle can move to another socket)."""
    return bool(sig.source == "personal" and not blind and sig.split and not (active_lines(sig.split) & cyc.lines))


def score_changing(sig: Signature, cyc: Cycle, blind: bool = False) -> float:
    """How well a load that changed level fits an appliance known to do that. It has no one power, so the phases decide:
    phases the appliance uses, and a mean power that is not far from what it had before."""
    fit = 1.0
    if not blind and sig.split:
        known = active_lines(sig.split)
        if not cyc.lines & known:
            return 0.0
        fit = 1.0 if cyc.lines <= known else 0.5        # a phase it was not seen on yet: worth suggesting, never sure
    ratio = max(cyc.total_w, 1.0) / max(sig.power_w, 1.0)
    return fit * _gauss(math.log(ratio), sig.power_tol) * (0.5 + 0.5 * sig.confidence)


def score(sig: Signature, cyc: Cycle, blind: bool = False) -> float:
    """0..1, how well a cycle fits a signature. Explainable on purpose.

    blind: the meter shows one total, not the phases; the phase count and split are not compared.
    """
    if sig.changing != cyc.changing:
        return 0.0              # one steady step and a load that changes level say nothing about each other
    if sig.changing:
        return score_changing(sig, cyc, blind)
    if not phases_fit(sig, cyc, blind) or not whole_load(sig, cyc, blind):
        return 0.0
    d = cyc.duration
    if sig.block_max_s and d is not None and d > sig.block_max_s:
        return 0.0              # one unbroken block longer than the appliance can make: something else (a thermostat cycles)
    rel = abs(cyc.total_w - sig.power_w) / max(sig.power_w, 1.0)
    s = _gauss(rel, sig.power_tol)
    if d is not None:
        if d < sig.dur_min_s:
            s *= max(0.0, d / max(sig.dur_min_s, 1.0)) ** 2
        elif d > sig.dur_max_s:
            s *= max(0.0, sig.dur_max_s / d) ** 2
    s *= shape(sig, cyc, blind)
    if other_phase(sig, cyc, blind):
        s *= WRONG_PHASE
    return s * (0.5 + 0.5 * sig.confidence)


SPLIT_TOL = 0.2      # half the summed difference of the phase shares
Q_TOL = 0.1          # difference of reactive/active
CLOSE_POWER = 0.08   # an own appliance this close in power is "at just this power" ...
FAR_POWER = 0.5      # ... and what is left of the score of the user's other appliances that are further off
SUGGEST_CAP = 0.5      # a weak or an ambiguous one-example fit scores no more than this: below the level that names an event
NEAR_OWN = 0.3        # one of the home's own appliances scoring this much on the same phases is near
AMBIGUOUS = 0.15       # another appliance within this of a one-example fit makes it ambiguous
SHAPE_FLOOR = 0.3    # one odd reading never rules an appliance out completely


def shape(sig: Signature, cyc: Cycle, blind: bool = False) -> float:
    """0.03..1: how well the shape of the on-step fits (phase split, rise time, reactive power)."""
    f = 1.0
    if sig.split is not None and not blind:
        mine, theirs = (sorted(sig.split), sorted(cyc.split)) if sig.sorted_split else (sig.split, cyc.split)
        dist = sum(abs(a - b) for a, b in zip(mine, theirs)) / 2.0
        f *= max(SHAPE_FLOOR, _gauss(dist, SPLIT_TOL))
    if sig.rise_s is not None:
        f *= max(SHAPE_FLOOR, _gauss(abs(cyc.rise_s - sig.rise_s), max(6.0, sig.rise_s)))
    if sig.q_ratio is not None:
        f *= max(SHAPE_FLOOR, _gauss(abs(cyc.q_ratio - sig.q_ratio), Q_TOL))
    return f


class Library:
    def __init__(self, sigs: list[Signature] | None = None):
        self.sigs: list[Signature] = sigs or []
        self.other_names: dict[str, str] = {}
        self.skip: set[str] = set()     # starter signatures of appliances the home does not have
        self.described_skip: set[str] = set()   # the part of `skip` that comes from the user's descriptions
        self.absent_kinds: set[str] = set()   # kinds of appliance the home does not have: no shared signature of them
        self.owned: set[str] = set()    # starter signatures of a kind of appliance the home has one of its own of (named or measured)
        self.owned_kinds: set[str] = set()      # ... and those kinds, for shared signatures
        self.rules: list[dict] = []             # the seed's guess_rules, for the guess of an unnamed run
        self.wrong: set[tuple[str, str]] = set()    # (starter id, kind of cycle) the user said was a wrong guess
        self.blind = False      # the meter shows one total power: phases are not compared

    @classmethod
    def load_seed(cls, language: str | None = None) -> "Library":
        """The starter library, with the appliance names in the given language (sv, fi, en)."""
        data = json.loads((LIB_DIR / "seed.json").read_text(encoding="utf-8"))
        fields = set(Signature.__dataclass_fields__)
        lib = cls()
        lib.other_names = {}        # a name in another language -> the name in this one
        lib.rules = list(data.get("guess_rules") or [])
        for s in data["signatures"]:
            names = s.get("names") or {}
            name = names.get((language or "sv")[:2]) or names.get("en") or s["name"]
            for other in names.values():
                if other != name:
                    lib.other_names[other] = name
            # "src" and other documentation keys are not part of a signature
            lib.sigs.append(Signature(**{**{k: v for k, v in s.items() if k in fields}, "name": name}))
        return lib

    def add_models(self, wanted: dict[str, str]) -> list[str]:
        """Narrow starting signatures for the models the household named ({kind: "Harvia Kivi PI70"}).

        Returns the kinds whose model was found in library/models.json.
        """
        fields = set(Signature.__dataclass_fields__)
        found = []
        for kind, text in (wanted or {}).items():
            entry = find_model(kind, text)
            base = next((s for s in self.sigs if entry and s.id == entry.get("base")), None)
            if entry is not None and entry.get("skip_base") and entry.get("base"):
                self.skip = set(self.skip) | {entry["base"]}     # the generic starter is wrong for this model
            if entry is not None:
                found.append(kind)
            if entry is None or base is None or not entry.get("power_w"):
                continue                    # facts only: nothing the meter could be matched against
            sig = Signature(**{**base.__dict__, **{k: v for k, v in entry.items() if k in fields and v is not None},
                               "id": "model:" + entry["id"], "name": base.name, "source": "seed",
                               "confidence": max(base.confidence, 0.6),
                               "model": f"{entry['brand']} {entry['model']}"})
            self.add(sig)
        return found

    def guess(self, cyc: Cycle, rhythm: str | None = None, charger: bool = False, top: int = 3,
              hour: int | None = None, run: dict | None = None) -> list[tuple[Signature, float]]:
        """`match`, for a kind of event whose runs have a known rhythm (nilm/runs.py). Only for guessing at unnamed
        events (taught signatures are matched as ever, and the live naming does not come here):
        - a starter kind that states its rhythm (a sauna heater cycles) or its longest period (`period_max_s`) is not
          guessed for a run that does not fit;
        - in a home with a charger a steady, even three-phase block is a charger, and the seed's `guess_rules` (long
          steady blocks at charging currents, slow pauses) name a kind when nothing else fits. `run` has the run's
          figures: run_s (length of a run), period_s, duty."""
        got = self.match(cyc, top=top + 6, hour=hour)
        run = run or {}
        if rhythm is not None:
            got = [(s, v) for s, v in got if s.source == "personal" or not s.rhythm or rhythm in s.rhythm]
            period = run.get("period_s")
            got = [(s, v) for s, v in got if s.source == "personal" or not s.period_max_s or not period or period <= s.period_max_s]
        if charger and rhythm is not None:
            fits = any(v >= 0.3 for _, v in got[:1])
            for rule in self.rules:
                if self._rule_applies(rule, cyc, rhythm, run) and (fits is False or not rule.get("only_when_nothing_fits", True)):
                    sig = self._starter_of(rule["kind"], cyc)
                    if sig is not None and not (rule.get("only_when_nothing_fits", True) is False and got and got[0][0].kind == rule["kind"] and got[0][1] >= 0.3):
                        got = [(sig, max(score(sig, cyc, self.blind), 0.3))] + got
                        break
        return got[:top]

    @staticmethod
    def _rule_applies(rule: dict, cyc: Cycle, rhythm: str, run: dict) -> bool:
        """Whether one of the seed's guess rules fits a run (see `_fields.guess_rules` in seed.json)."""
        if rhythm not in rule.get("rhythm", ()):
            return False
        n, split = cyc.n_phases, cyc.split
        if rule.get("even_phases") and (n != rule["even_phases"] or min(split) < 0.28):
            return False
        if (run.get("run_s") or cyc.end - cyc.start) < rule.get("min_s", 0):
            return False
        per_phase = cyc.total_w / max(n, 1)
        low, high = rule.get("per_phase_w", (0, 1e9))
        if n == 1:
            low = max(low, rule.get("single_phase_w_min", 0))
        if not low <= per_phase <= high:
            return False
        if n > 1 and min(split[i] for i in range(3) if abs(cyc.dp[i]) >= 0.25 * max(abs(x) for x in cyc.dp)) < 0.2:
            return False
        if rule.get("min_period_s") and (run.get("period_s") or 0) < rule["min_period_s"]:
            return False
        if rule.get("min_duty") and (run.get("duty") or 0) < rule["min_duty"]:
            return False
        return True

    def _starter_of(self, kind: str, cyc: Cycle) -> "Signature | None":
        """The starter signature of a kind that is nearest in phases and power."""
        cands = [s for s in self.sigs if s.kind == kind and s.source in BUILT_IN_GUESSES and s.id not in self.skip
                 and s.id not in self.owned and s.phases == (3 if cyc.n_phases >= 2 else 1)]
        return max(cands, key=lambda s: score(s, cyc, self.blind), default=None)

    def same_load(self, cyc: Cycle) -> tuple[Signature, float] | None:
        """The user's own appliance at this power and on these phases, when its shape is not far off.

        A starter guess never wins over it: the sauna you named is not also a "water heater".
        """
        best = None
        for s in self.sigs:
            if s.source != "personal" or not phases_fit(s, cyc, self.blind):
                continue
            rel = abs(cyc.total_w - s.power_w) / max(s.power_w, 1.0)
            if rel <= max(1.5 * s.power_tol, 0.12) and score(s, cyc, self.blind) >= 0.3 and (best is None or rel < best[1]):
                best = (s, rel)
        return (best[0], score(best[0], cyc, self.blind)) if best else None

    @staticmethod
    def _power_off(sig: Signature, cyc: Cycle) -> float:
        return abs(cyc.total_w - sig.power_w) / max(sig.power_w, 1.0)

    def set_community(self, items: list[dict]) -> None:
        """Replace the shared signatures. They go after everything built in and never take its place."""
        seeds = [s for s in self.sigs if s.source == "seed"]
        keep = [s for s in self.sigs if s.source != "community"]
        self.sigs = keep + [community_signature(i, seeds) for i in items or []]

    def add(self, sig: Signature) -> None:
        self.sigs = [s for s in self.sigs if s.id != sig.id] + [sig]

    def match(self, cyc: Cycle, top: int = 3, hour: int | None = None) -> list[tuple[Signature, float]]:
        kind = bucket_of(cyc.n_phases, cyc.total_w)
        r = [(s, score(s, cyc, self.blind)) for s in self.sigs
             if not (s.source in BUILT_IN_GUESSES and (s.id in self.skip or s.id in self.owned or (s.id, kind) in self.wrong))
             and not (s.source == "community" and s.kind and s.kind in self.absent_kinds | self.owned_kinds)]
        near = min((self._power_off(s, cyc) for s, v in r if s.source == "personal" and not s.changing and v >= 0.3), default=1.0)
        if near <= CLOSE_POWER:         # the user's own appliance at just this power: not another of theirs clearly off it
            r = [(s, v * FAR_POWER if s.source == "personal" and not s.changing
                  and self._power_off(s, cyc) > max(2 * near, CLOSE_POWER) else v) for s, v in r]
        part = None if hour is None else "night" if (hour >= 22 or hour < 6) else "day"
        r = [(s, v * (1.25 if s.source == "personal" else 1.0) + ((s.hours or {}).get(part, 0.0) if part else 0.0))
             for s, v in r if v > 0.05]
        # an appliance taught by doubtful examples is a suggestion; one taught by a single example names only what no other
        # of the owner's own appliances fits about as well (the same tolerance would take a toaster for a coffee machine); a
        # built-in guess never takes an owner's single example from it
        r = [(s, min(v, SUGGEST_CAP) if s.weak or (s.source == "personal" and s.n == 1 and any(
            o.source == "personal" and o.name != s.name and w >= v - AMBIGUOUS for o, w in r)) else v) for s, v in r]
        # a built-in or shared guess names an event by itself only when none of the home's own appliances is anywhere near
        # on these phases: otherwise the owner's name is offered first and the library's is only a suggestion too
        if any(s.source == "personal" and not s.changing and s.phases == cyc.n_phases and v >= NEAR_OWN for s, v in r):
            r = [(s, v if s.source == "personal" else min(v, SUGGEST_CAP - 0.01)) for s, v in r]
        r.sort(key=lambda x: (-x[1], x[0].source != "personal"))
        if any(s.source != "community" and v >= COMMUNITY_YIELD for s, v in r):
            r = [(s, v) for s, v in r if s.source != "community"]       # what is built in decides
        # else nothing built in fits well: the best fit leads, shared or not (weak built-in fits must not
        # push a good shared one off the list)
        return [(s, min(v, 1.0)) for s, v in r[:top]]
