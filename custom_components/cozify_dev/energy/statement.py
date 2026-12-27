"""What the user says about an appliance, in plain words: "it is on now", "I just used it", "earlier", "just add it".

The learning only sees a load as steps in the house power, and it stores an event when a step has ended. So a load
that is on right now cannot be named in the list of events. Here the loads that are on and not recognised are shown
in words ("1.4 kW since 09:55"), the user picks one, and the statement is kept in the learning database with its
time: when that load ends and becomes an event, it is given the user's name and taught as if the user had named
it. The pure parts (grouping the open steps, matching a step to a statement, the rules for what is never taught) are
here; `NilmRuntime` stores and applies.
"""
from __future__ import annotations

from typing import Any

GROUP_S = 180.0            # open steps closer than this belong to one load (a hob that is turned up and down)
MIN_W = 300.0              # smaller steps are many (fans, standby, chargers) and say nothing
MATCH_S = 30.0             # a step is the same as a kept one within this (a restart replays the history, the clock differs)
MATCH_FRACTION = 0.35      # and its power within this share of the kept one (or MATCH_W)
MATCH_W = 150.0
RECOGNISED = 0.75         # a guess at least this sure counts as recognised; weaker guesses are still listed
EXPIRE_S = 12 * 3600.0     # a statement whose load never ended as an event is closed with a plain note
STATE_PENDING, STATE_APPLIED, STATE_UNSEEN, STATE_ADDED, STATE_UNDONE = "pending", "applied", "unseen", "added", "undone"
KINDS = ("now", "used", "earlier", "add")
WHY_UNCLEAR = "unclear"


def _phases(dp: list[float]) -> frozenset[int]:
    top = max((abs(x) for x in dp), default=0.0)
    return frozenset(i for i, x in enumerate(dp) if top and abs(x) > 0.25 * top)


def step_w(dp: list[float]) -> float:
    return sum(abs(x) for x in dp)


def running_loads(estimates: list, now: float) -> list[dict]:
    """The unrecognised loads that are on: open steps (event, signature, score) in groups, by time. Each group:
    {"id", "since", "power_w", "steps": [{"ts", "w"}], "on" (phases, 0 = L1), "unclear"} where `unclear` means the steps are on separate
    phases, so one load cannot be told from several."""
    steps = []
    for ev, sig, score in estimates:
        if sig is not None and score >= RECOGNISED:
            continue
        if step_w(ev.dp) < MIN_W:
            continue
        steps.append((float(ev.ts), step_w(ev.dp), _phases(ev.dp), sum(ev.dp)))
    groups: list[list[tuple]] = []
    for s in sorted(steps):
        if groups and s[0] - groups[-1][-1][0] <= GROUP_S:
            groups[-1].append(s)
        else:
            groups.append([s])
    out = []
    for g in groups:
        sets = [x[2] for x in g]
        unclear = any(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:])
        out.append({"id": str(int(g[0][0])), "since": g[0][0], "age_s": round(max(0.0, now - g[0][0])),
                    "power_w": round(abs(sum(x[3] for x in g))), "steps": [{"ts": x[0], "w": round(x[1])} for x in g],
                    "on": sorted(frozenset().union(*sets)), "unclear": unclear})
    return out


def matches(tracked: dict, start: float, total_w: float) -> bool:
    """Is a stored event the step a statement was about?"""
    if abs(float(tracked["ts"]) - start) > MATCH_S:
        return False
    w = float(tracked.get("w") or 0.0)
    return abs(w - total_w) <= max(MATCH_W, MATCH_FRACTION * max(w, total_w))


def never_taught(status: str | None, source: str | None, label_src: str | None = None) -> bool:
    """Events a statement never names: ones a measured device or charger explains, ones the learning masked, ones the
    user already named."""
    return status == "masked" or source in ("metered", "mask") or label_src in ("user", "group", "metered", "mask")


def candidates(rows: list, around: tuple[float, float], limit: int = 8) -> list[dict[str, Any]]:
    """Events near a time for "I just used it" and "Earlier": nearest to the middle of the window first."""
    mid = (around[0] + around[1]) / 2.0
    out = [{"id": r["id"], "start": r["start"], "end": r["end"], "changing": bool(r["mean_w"] and r["varied"]),
            "dp": [r["dp1"], r["dp2"], r["dp3"]], "power_w": round(r["mean_w"] or step_w([r["dp1"], r["dp2"], r["dp3"]])),
            "label": r["label"] if r["status"] == "auto" else None, "minutes": max(1, round((r["end"] - r["start"]) / 60.0))}
           for r in rows]
    return sorted(out, key=lambda c: abs(c["start"] - mid))[:limit]
