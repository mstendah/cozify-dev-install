"""Unnamed events that are the same kind of thing, answered as one.

The rule for "similar": the same phases (L2 is not L1), a power within 20 % of the biggest of the group and a length of
the same order (one minute is not two hours). It is applied here once, in one place, so that the list on the dashboard, the card of a
group, the count in the title and the naming all see the same events. Pure functions, no state.
"""
from __future__ import annotations

from statistics import median

SIMILAR = 0.2        # the power of a member is within this share of the group's biggest
LENGTH = 4.0         # the longer of two similar events is at most this many times the shorter ...
SHORT_S = 60.0       # ... where anything shorter than this counts as this long (the meter reads every ten seconds)
MAX_GROUPS = 10      # groups shown at a time
MAX_MEMBERS = 40     # events of one group kept in the list (the newest)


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


def summary(members: list[dict]) -> dict:
    """What one group looks like, in numbers: how many, over what period, how big and how long, how far apart."""
    starts = sorted(e["start"] for e in members)
    powers = [e["power_w"] for e in members]
    durations = [max(0.0, (e.get("end") or e["start"]) - e["start"]) for e in members]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    return {
        "n": len(members), "ids": [e["id"] for e in members], "rep": members[0]["id"], "phases": members[0]["phases"],
        "lines": members[0].get("lines") or "",
        "first": starts[0], "last": starts[-1],
        "power_min": round(min(powers)), "power_max": round(max(powers)), "power_typ": round(median(powers)),
        "dur_min": round(min(durations)), "dur_max": round(max(durations)), "dur_typ": round(median(durations)),
        "gap_typ": round(median(gaps)) if gaps else None, "gap_min": round(min(gaps)) if gaps else None,
        "gap_max": round(max(gaps)) if gaps else None,
    }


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
