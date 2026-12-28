"""How much of the house's energy is identified: one honest rule, the same on the card and in tools/eval_identified.py.

Identified = what the measured devices used (never more than the meter held) + the events that are named, the owner's and the
automatic ones. Steady background (fridges, standby) is not counted in the main figure; it is given next to it. An event that
claims more energy than the meter held in its hours is not counted: such a name is a false claim, not knowledge."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime

BACKGROUND = re.compile(r"fridge|freezer|compressor|kyl|frys|jääkaappi|pakastin|standby|base", re.I)
FALSE_MIN_S = 1200
FALSE_MARGIN = 1.15


def kind_of(c: dict) -> str:
    if c.get("status") == "ignored":
        return "ignored"
    if c.get("status") == "masked" or c.get("label_src") in ("metered", "mask"):
        return "measured"
    if c.get("label") and (c.get("status") == "labelled" or c.get("label_src") == "user"):
        return "user"
    if c.get("label") and c.get("status") == "auto":
        return "auto"
    return "unnamed"


def energy_kwh(c: dict) -> float:
    return sum(abs(c.get(f"dp{i}") or 0.0) for i in (1, 2, 3)) * max(0.0, c["end"] - c["start"]) / 3.6e6


def window_kwh(hours: dict[float, float], start: float, end: float) -> float:
    total, t = 0.0, start - start % 3600
    while t < end:
        total += hours.get(t, 0.0) * (min(end, t + 3600) - max(start, t)) / 3600.0
        t += 3600
    return total


def day_of(ts: float) -> str:
    return datetime.fromtimestamp(ts).date().isoformat()


def compute(cycles: list[dict], hours: dict[float, float], measured_by_day: dict[str, float], from_day: str | None = None) -> dict | None:
    """cycles: finished events (dicts with start, end, dp1-3, label, label_src, status); hours: the meter's kWh per hour (start
    of the hour -> kWh); measured_by_day: day -> kWh the self-measuring devices used. None when the meter's energy is unknown."""
    meter: dict[str, float] = defaultdict(float)
    for t, v in hours.items():
        if from_day is None or day_of(t) >= from_day:        # only days the measured devices' energy is recorded for
            meter[day_of(t)] += max(0.0, v)
    total = sum(meter.values())
    if total <= 0:
        return None
    days = set(meter)
    measured = sum(min(max(0.0, measured_by_day.get(d, 0.0)), meter[d]) for d in days)
    named = background = false = unnamed = 0.0
    n_false = 0
    for c in cycles:
        kind = kind_of(c)
        if day_of(c["start"]) not in days:
            continue
        if kind == "unnamed":
            unnamed += energy_kwh(c)                       # what still waits to be named: the gain of naming it
            continue
        if kind in ("ignored", "measured"):
            continue
        kwh = energy_kwh(c)
        held = window_kwh(hours, c["start"], c["end"])
        if c["end"] - c["start"] >= FALSE_MIN_S and kwh > FALSE_MARGIN * held and kwh > 0.05:
            false += kwh
            n_false += 1
        elif BACKGROUND.search(c.get("label") or ""):
            background += kwh
        else:
            named += kwh
    known = min(total, measured + named)
    return {"share": known / total, "with_background": min(total, known + background) / total,
            "false_kwh": round(false, 2), "false_events": n_false, "days": len(days), "total_kwh": round(total, 1),
            "from": min(days), "to": max(days), "measured_kwh": round(measured, 1), "named_kwh": round(named, 1), "background_kwh": round(background, 1), "unnamed_kwh": round(unnamed, 1)}
