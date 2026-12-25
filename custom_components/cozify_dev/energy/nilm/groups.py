"""Unnamed events that are the same kind of thing, answered as one.

The rule is the one the list always used for "similar": the same number of phases and a power within 20 % of the
biggest of the group. It is applied here once, in one place, so that the list on the dashboard, the card of a
group, the count in the title and the naming all see the same events. Pure functions, no state.
"""
from __future__ import annotations

from statistics import median

SIMILAR = 0.2        # the power of a member is within this share of the group's biggest
MAX_GROUPS = 10      # groups shown at a time
MAX_MEMBERS = 40     # events of one group kept in the list (the newest)


def group_events(events: list[dict]) -> list[list[dict]]:
    """Group events (dicts with id, start, power_w, phases). The biggest unassigned event starts a group and takes
    every other event with its number of phases and a power of at least 80 % of it. Groups are ordered by that
    power, biggest first; the members of a group newest first (the first is its representative)."""
    left = sorted(events, key=lambda e: (-e["power_w"], -e["start"], e["id"]))
    groups: list[list[dict]] = []
    while left:
        anchor, rest, mine = left[0], [], [left[0]]
        for e in left[1:]:
            if e["phases"] == anchor["phases"] and abs(e["power_w"] - anchor["power_w"]) <= SIMILAR * anchor["power_w"]:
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
