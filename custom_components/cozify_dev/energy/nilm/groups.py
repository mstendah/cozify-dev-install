"""Unnamed events that are the same kind of thing, answered as one.

The rule for "similar": the same phases (L2 is not L1), a power within 20 % of the biggest of the group and a length of
the same order (one minute is not two hours). It is applied here once, in one place, so that the list on the dashboard, the card of a
group, the count in the title and the naming all see the same events. Pure functions, no state.
"""
from __future__ import annotations

from statistics import median

from . import runs as runs_mod

SIMILAR = 0.2        # the power of a member is within this share of the group's biggest
LENGTH = 4.0         # the longer of two similar events is at most this many times the shorter ...
SHORT_S = 60.0       # ... where anything shorter than this counts as this long (the meter reads every ten seconds)
MAX_GROUPS = 10      # groups shown at a time
MAX_MEMBERS = 40     # events of one group kept in the list (the newest)
ONE_OFF_DAYS = 14    # a kind of event seen once (one day, one run) older than this is not asked about any more
ASK_MIN_KWH = 1.0    # a group is asked about only when it added up to this much energy in the window (else only counted)
SMALL_DAYS = 7       # a small load is asked about when it happened on this many days ...
SMALL_KWH = 5.0      # ... and added up to this much energy in the window
SMALL_ASKED = 2      # ... and at most this many small loads are asked about at a time (the ones with the most energy)
CYCLE_DAYS = 5       # a cycling background device (a fridge, a freezer) is seen on this many days ...
CYCLE_MIN_N = 20     # ... in at least this many events ...
CYCLE_PERIOD_S = (600.0, 7200.0)    # ... with a period between ten minutes and two hours (a faster one is not a compressor) ...
CYCLE_ROUND = 0.2    # ... and this share of its events by night (0-6) and this share by day (8-22): it never rests
CYCLE_KWH = 1.0      # such a group is asked about from this much energy (a small load needs SMALL_KWH)
CYCLE_ASKED = 3      # ... and at most this many of them at a time, besides the other small loads
LIST_DAYS = 60       # unnamed events this old or newer are grouped (the ones the user keeps watching are, however old)


def _length(e: dict) -> float:
    return max(SHORT_S, (e.get("end") or e["start"]) - e["start"])


def similar(e: dict, anchor: dict) -> bool:
    """Is this event the same kind of thing as the one that started the group?"""
    a, b = _length(e), _length(anchor)
    return (e["phases"] == anchor["phases"] and e.get("lines") == anchor.get("lines")
            and bool(e.get("changing")) == bool(anchor.get("changing"))
            and abs(e["power_w"] - anchor["power_w"]) <= SIMILAR * anchor["power_w"] and max(a, b) <= LENGTH * min(a, b))


def group_events(events: list[dict]) -> list[list[dict]]:
    """Group events (dicts with id, start, end, power_w, phases, lines). The biggest unassigned event starts a group and
    takes every other event that is `similar` to it. Groups are ordered by that
    power, biggest first; the members of a group newest first (the first is its representative)."""
    left = sorted(events, key=lambda e: (-e["power_w"], -e["start"], e["id"]))
    groups: list[list[dict]] = []
    while left:
        anchor, rest, mine = left[0], [], [left[0]]
        for e in left[1:]:
            if similar(e, anchor):
                mine.append(e)
            else:
                rest.append(e)
        left = rest
        mine.sort(key=lambda e: (-e["start"], -e["id"]))
        groups.append(mine)
    return groups


def pattern_groups(events: list[dict], hold_s: float = runs_mod.HOLD_S) -> list[tuple[list[dict], runs_mod.Pattern]]:
    """Steady events (dicts with id, start, end, dp) as groups: the steps of one load are joined into runs, runs that look
    alike (same phases, rhythm and power) into a pattern, and a pattern is one group. A heater's heat-up and its pulses,
    or a thermostat's hundred short steps, are one appliance and so one group. Members newest first; the biggest energy first."""
    by_id = {e["id"]: e for e in events}
    out = []
    for pat in runs_mod.patterns(runs_mod.build_runs(
            [runs_mod.Step(e["id"], e["start"], e.get("end") or e["start"], tuple(e["dp"])) for e in events], hold_s=hold_s)):
        members = [by_id[i] for run in pat.runs for i in run.ids]
        members.sort(key=lambda e: (-e["start"], -e["id"]))
        out.append((members, pat))
    return out


def recurring(s: dict) -> bool:
    """Seen on at least two days or in at least two runs (for a load that changes level: two events)."""
    return (s.get("days") or 0) >= 2 or (s.get("runs") or s["n"]) >= 2


def ranked(found: list[tuple[list[dict], dict]], now: float, min_w: float, watched=()) -> tuple[list, list]:
    """What to ask about: only what matters, and in the order of how much it matters.
    A group is asked about when it added up to ASK_MIN_KWH in the window (a one-off must be that big too, and from the
    last ONE_OFF_DAYS days). A small load (under `min_w`) must also have happened on SMALL_DAYS days and added up to
    SMALL_KWH, and at most SMALL_ASKED of them are asked about (the ones with the most energy). The kinds that came back
    (two days or two runs) and the small loads are in one list, the most energy first; the recent one-offs follow,
    newest first. A group with an event the user keeps watching is always kept, after the others. Everything else is only
    counted: it is still named by a later teaching. Returns (to ask about, the watched ones)."""
    back, small, once, kept, cycle = [], [], [], [], []
    for g in found:
        s = g[1]
        if any(i in watched for i in s["ids"]):
            kept.append(g)
        elif s["kwh"] < ASK_MIN_KWH:
            continue
        elif s["power_typ"] < min_w:
            if s.get("cycling") and s["kwh"] >= CYCLE_KWH:
                cycle.append(g)
            elif (s.get("days") or 0) >= SMALL_DAYS and s["kwh"] >= SMALL_KWH and s.get("rhythm") is not None:
                small.append(g)
        elif recurring(s):
            back.append(g)
        elif now - s["last"] <= ONE_OFF_DAYS * 86400:
            once.append(g)
    small.sort(key=lambda g: -g[1]["kwh"])
    cycle.sort(key=lambda g: -g[1]["kwh"])
    first = sorted(back + small[:SMALL_ASKED] + cycle[:CYCLE_ASKED], key=lambda g: -g[1]["kwh"])
    once.sort(key=lambda g: -g[1]["last"])
    kept.sort(key=lambda g: -g[1]["kwh"])
    return first + once, kept


def _med(values: list[float]) -> int | None:
    return round(median(values)) if values else None


def _per_phase(members: list[dict]) -> list[int] | None:
    shares = [e["per"] for e in members if e.get("per")]
    return [round(median(p[i] for p in shares)) for i in range(3)] if shares else None


def cycling(s: dict) -> bool:
    """A group that recurs day and night on most days with a regular period: a fridge, a freezer, a wine cooler."""
    period = s.get("period_s") or s.get("gap_typ")
    return bool((s.get("days") or 0) >= CYCLE_DAYS and s["n"] >= CYCLE_MIN_N and period
                and CYCLE_PERIOD_S[0] <= period <= CYCLE_PERIOD_S[1]
                and (s.get("night") or 0.0) >= CYCLE_ROUND and (s.get("daytime") or 0.0) >= CYCLE_ROUND)


def summary(members: list[dict], pattern: runs_mod.Pattern | None = None, day=None, hour=None) -> dict:
    """What one group looks like, in numbers: how many, over what period, how big and how long, how far apart.
    With its pattern also: runs, rhythm, plateau_s / pulse_s / period_s (medians over its runs, None where they mean
    nothing), kwh and, when `day` (a time to a local day) is given, the days it happened on."""
    starts = sorted(e["start"] for e in members)
    powers = [e["power_w"] for e in members]
    durations = [max(0.0, (e.get("end") or e["start"]) - e["start"]) for e in members]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    out = {
        "n": len(members), "ids": [e["id"] for e in members], "rep": members[0]["id"], "phases": members[0]["phases"],
        "lines": members[0].get("lines") or "",
        "per": _per_phase(members),      # the typical share of each phase (W), for a group on more than one phase
        "first": starts[0], "last": starts[-1],
        "power_min": round(min(powers)), "power_max": round(max(powers)), "power_typ": round(median(powers)),
        "dur_min": round(min(durations)), "dur_max": round(max(durations)), "dur_typ": round(median(durations)),
        "gap_typ": round(median(gaps)) if gaps else None, "gap_min": round(min(gaps)) if gaps else None,
        "gap_max": round(max(gaps)) if gaps else None,
        "kwh": round(sum(p * d for p, d in zip(powers, durations)) / 3.6e6, 3),
        "days": len({day(t) for t in starts}) if day else None,
        "runs": None, "rhythm": None, "plateau_s": None, "pulse_s": None, "period_s": None, "run_s": None, "duty": None,
    }
    if hour is not None and starts:
        hours = [hour(t) for t in starts]
        out["night"] = round(sum(1 for h in hours if h < 6) / len(hours), 2)
        out["daytime"] = round(sum(1 for h in hours if 8 <= h < 22) / len(hours), 2)
    if pattern is not None:
        rs = pattern.runs
        out.update(
            runs=len(rs), rhythm=pattern.rhythm, plateau_s=_med([r.plateau_s for r in rs]),
            pulse_s=_med([r.pulse_s for r in rs if len(r.steps) > 1]),
            period_s=_med([r.period_s for r in rs if r.period_s is not None]),
            run_s=_med([r.last - r.first for r in rs]), duty=_med([r.duty for r in rs]),
            kwh=round(sum(r.kwh for r in rs), 3))
    out["cycling"] = cycling(out)
    return out


def groups_of(events: list[dict]) -> list[dict]:
    """The summaries of the groups of the listed events, in the order of the list (a group's members are listed
    together), each with the events' ids."""
    seen: dict[int, list[dict]] = {}
    order: list[int] = []
    for e in events:
        key = e.get("group", e["id"])
        if key not in seen:
            seen[key] = []
            order.append(key)
        seen[key].append(e)
    return [summary(seen[k]) for k in order]
