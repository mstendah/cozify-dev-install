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


def classify(c: dict, hours: dict[float, float] | None) -> tuple[str, float]:
    """The one rule for an event: (slot, kWh). slot is ignored, measured, unnamed, false (it claims more energy than the meter held
    in its hours), background (a named fridge, standby...) or named. Used by the card, the day-one picture and tools/."""
    kind = kind_of(c)
    if kind in ("ignored", "measured", "unnamed"):
        return kind, energy_kwh(c)
    kwh = energy_kwh(c)
    held = window_kwh(hours, c["start"], c["end"]) if hours else None
    if held is not None and c["end"] - c["start"] >= FALSE_MIN_S and kwh > FALSE_MARGIN * held and kwh > 0.05:
        return "false", kwh
    if BACKGROUND.search(c.get("label") or ""):
        return "background", kwh
    return "named", kwh


def per_device(cycles: list[dict], hours: dict[float, float], from_day: str | None = None, measured_by_device: dict[str, float] | None = None) -> list[dict]:
    """The same method as compute(), as one row per name: [{"name", "slot", "kwh", "events"}], the biggest first. Measured devices come
    from measured_by_device (name -> kWh); events counted as unnamed are one row "(unnamed)"."""
    days = {day_of(t) for t in hours if from_day is None or day_of(t) >= from_day}
    rows: dict[tuple[str, str], list[float]] = {}
    for name, kwh in (measured_by_device or {}).items():
        if kwh > 0:
            rows[(name, "measured")] = [kwh, 0]
    for c in cycles:
        if day_of(c["start"]) not in days:
            continue
        slot, kwh = classify(c, hours)
        if slot in ("ignored", "measured"):
            continue
        key = ("(unnamed)" if slot == "unnamed" else c.get("label") or "(unnamed)", slot)
        row = rows.setdefault(key, [0.0, 0])
        row[0] += kwh
        row[1] += 1
    out = [{"name": n, "slot": sl, "kwh": round(v[0], 2), "events": v[1]} for (n, sl), v in rows.items()]
    return sorted(out, key=lambda r: -r["kwh"])


def diff_rows(before: list[dict], after: list[dict]) -> list[dict]:
    """Per-device before and after (a dry run of anything that rewrites stored events): [{"name", "slot", "before", "after", "delta"}]."""
    b = {(r["name"], r["slot"]): r["kwh"] for r in before}
    a = {(r["name"], r["slot"]): r["kwh"] for r in after}
    keys = sorted(set(b) | set(a), key=lambda k: -max(b.get(k, 0.0), a.get(k, 0.0)))
    return [{"name": n, "slot": sl, "before": b.get((n, sl), 0.0), "after": a.get((n, sl), 0.0),
             "delta": round(a.get((n, sl), 0.0) - b.get((n, sl), 0.0), 2)} for n, sl in keys]


def table(rows: list[dict]) -> str:
    """The rows as a plain table (per device, or before/after when the rows come from diff_rows)."""
    if rows and "before" in rows[0]:
        lines = [f"{'device':28} {'kind':11} {'before':>8} {'after':>8} {'change':>8}"]
        lines += [f"{r['name'][:28]:28} {r['slot']:11} {r['before']:8.2f} {r['after']:8.2f} {r['delta']:+8.2f}" for r in rows]
    else:
        lines = [f"{'device':28} {'kind':11} {'kWh':>8} {'events':>7}"]
        lines += [f"{r['name'][:28]:28} {r['slot']:11} {r['kwh']:8.2f} {r['events']:7d}" for r in rows]
    return "\n".join(lines)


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
        if day_of(c["start"]) not in days:
            continue
        slot, kwh = classify(c, hours)
        if slot == "unnamed":
            unnamed += kwh                                 # what still waits to be named: the gain of naming it
        elif slot == "false":
            false += kwh
            n_false += 1
        elif slot == "background":
            background += kwh
        elif slot == "named":
            named += kwh
    known = min(total, measured + named)
    return {"share": known / total, "with_background": min(total, known + background) / total,
            "false_kwh": round(false, 2), "false_events": n_false, "days": len(days), "total_kwh": round(total, 1),
            "from": min(days), "to": max(days), "measured_kwh": round(measured, 1), "named_kwh": round(named, 1), "background_kwh": round(background, 1), "unnamed_kwh": round(unnamed, 1)}
