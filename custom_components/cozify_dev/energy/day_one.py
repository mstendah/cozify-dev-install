"""What we already know about the home on the first day, from the hourly figures Home Assistant has already recorded.

No questions are asked. The inputs are the hourly energy of the whole home (kWh per hour) and, when there are some,
the energy of the devices that measure themselves. Everything computed here is an estimate from hourly data and is
labelled so; a figure that cannot be known from what is there is left out, never shown as zero.
"""
from __future__ import annotations

from datetime import datetime
from statistics import median

MIN_DAYS = 3                 # fewer full days than this: "learning your home", no numbers
HEAVY_RATIO = 1.8            # a day above this many times the typical day ...
HEAVY_MIN_KWH = 8.0          # ... and at least this far above it is a day with heavy heating
BLOCK_MIN_H = 3              # a steady block of at least this many hours ...
BLOCK_KWH = 1.8              # ... each hour at least this much above the home's usual ...
BLOCK_SPREAD = 0.2           # ... and steady within this share (a car charging, not a stove) is car charging
STEP_ALWAYS_ON = "always_on"
STEP_TEACH = "teach"
STEP_PLUG = "plug"
STEP_TURN_ON = "turnon"
STEP_WAIT = "wait"
STEP_DONE = "done"


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts).date().isoformat()


def full_days(hours: dict[float, float]) -> dict[str, list[tuple[float, float]]]:
    """Hours grouped by local day, keeping only the days with at least 22 recorded hours."""
    days: dict[str, list[tuple[float, float]]] = {}
    for t, v in sorted(hours.items()):
        days.setdefault(_day(t), []).append((t, max(0.0, v)))
    return {d: h for d, h in days.items() if len(h) >= 22}


def always_on_w(days: dict[str, list[tuple[float, float]]]) -> float | None:
    """The level the home never goes below: the lowest hour of each day, then the low end of those (so one quiet
    holiday or one gap does not set it)."""
    lows = sorted(min(v for _t, v in h) for h in days.values())
    if len(lows) < MIN_DAYS:
        return None
    k = max(0, int(0.2 * (len(lows) - 1)))
    return round(lows[k] * 1000.0)


def heavy_days(days: dict[str, list[tuple[float, float]]]) -> tuple[int, int]:
    """(days with heavy heating, days looked at): a day far above the typical one."""
    tot = {d: sum(v for _t, v in h) for d, h in days.items()}
    if len(tot) < MIN_DAYS:
        return 0, len(tot)
    typical = median(tot.values())
    return sum(1 for v in tot.values() if v >= HEAVY_RATIO * typical and v - typical >= HEAVY_MIN_KWH), len(tot)


def steady_blocks_kwh(days: dict[str, list[tuple[float, float]]]) -> tuple[float, float]:
    """(kWh in steady multi-hour blocks well above the home's usual hour, total kWh): what a car charging looks like
    in hourly figures. An estimate: a long steady heater would look the same."""
    allv = [v for h in days.values() for _t, v in h]
    if not allv:
        return 0.0, 0.0
    usual = median(allv)
    blocks = 0.0
    for h in days.values():
        run: list[float] = []
        for _t, v in [*h, (0.0, 0.0)]:
            if v - usual >= BLOCK_KWH:
                run.append(v)
                continue
            if len(run) >= BLOCK_MIN_H and (max(run) - min(run)) <= BLOCK_SPREAD * max(run):
                blocks += sum(x - usual for x in run)
            run = []
    return blocks, sum(allv)


UNSURE_FALSE = 0.05      # false events above this share of the energy make the identified figure unsure


def compute(hours: dict[float, float], price_per_kwh: float | None = None, currency: str | None = None,
            charger_kwh: float | None = None, identified: float | None = None, questions: int = 0,
            measured_devices: int = 0, always_on_confirmed_w: float | None = None, detail: dict | None = None,
            untaught: int = 0) -> dict:
    """The day-one picture. hours: {hour start (epoch): kWh in that hour}; price_per_kwh in the currency's main unit."""
    days = full_days(hours)
    if len(days) < MIN_DAYS:
        return {"ready": False, "days": len(days), "needed": MIN_DAYS}
    total = sum(v for h in days.values() for _t, v in h)
    n = len(days)
    out: dict = {"ready": True, "days": n, "kwh_per_day": round(total / n, 1)}
    floor = always_on_w(days)
    if floor is not None:
        year = floor * 8.76
        out["always_on"] = {"watts": floor, "kwh_year": round(year), "estimated": False,
                            "cost_year": round(year * price_per_kwh) if price_per_kwh else None, "currency": currency}
    heavy, looked = heavy_days(days)
    out["heavy_days"] = {"days": heavy, "of": looked}
    if charger_kwh is not None:
        out["car"] = {"share": round(charger_kwh / total, 2) if total else 0.0, "estimated": False}
    else:
        blocks, tot = steady_blocks_kwh(days)
        out["car"] = {"share": round(blocks / tot, 2) if tot and blocks / tot >= 0.03 else None, "estimated": True}
    # a percentage is shown only when the numbers behind it are known and the events that claim more than the meter held
    # (false events) are a small part of the total: otherwise the figure could be wrong, and saying nothing is honest
    sure = bool(detail) and detail.get("total_kwh", 0) > 0 and detail.get("false_kwh", 0) <= UNSURE_FALSE * detail["total_kwh"]
    if identified is not None and sure:
        out["identified"] = {"share": round(identified, 2)}
        for k in ("from", "to", "usage", "with_background", "total_kwh", "measured_kwh", "named_kwh", "background_kwh", "false_kwh", "false_events", "days", "devices"):
            if detail and k in detail:                  # the numbers behind the share, so it can be checked
                out["identified"][k] = round(detail[k], 2) if isinstance(detail[k], float) else detail[k]
    out["next"], gain = next_step(out, questions, measured_devices, always_on_confirmed_w, detail if sure else None, untaught)
    if gain is not None:
        out["next_gain"] = gain
    if identified is not None and sure:
        out["progress"] = progress(detail, always_on_confirmed_w)
    return out


PLUG_SHARE = 0.3          # a plug on the biggest steady unexplained load is assumed to pin down about this share of what is unexplained


def progress(detail: dict, confirmed_w: float | None) -> dict:
    """The identified share in three parts, as shares of the home's energy: what the measuring devices used, what named events
    used, and the always-on level the owner confirmed (never more than what the other two leave unexplained). One number."""
    total = detail["total_kwh"]
    measured, named = min(total, detail.get("measured_kwh", 0.0)), detail.get("named_kwh", 0.0)
    room = max(0.0, total - measured - named - detail.get("background_kwh", 0.0))
    steady = min(room, (confirmed_w or 0.0) * 24.0 * detail.get("days", 0) / 1000.0)
    parts = [measured / total, min(1.0 - measured / total, named / total), steady / total]
    return {"measured": round(parts[0], 3), "recognised": round(parts[1], 3), "always_on": round(parts[2], 3),
            "total": round(min(1.0, sum(parts)), 3)}


def step_gains(picture: dict, questions: int, detail: dict | None, steps: list[str]) -> dict[str, float]:
    """The expected gain of each step in kWh a day: the whole always-on level for confirming it, the energy of events still
    waiting for a name, and an assumed share of the unexplained energy for a measuring plug (an estimate). Only where known."""
    if not detail or not detail.get("days"):
        return {}
    days, out = detail["days"], {}
    floor = (picture.get("always_on") or {}).get("watts") or 0
    if STEP_ALWAYS_ON in steps and floor:
        out[STEP_ALWAYS_ON] = floor * 24.0 / 1000.0
    if STEP_TEACH in steps and "unnamed_kwh" in detail:
        out[STEP_TEACH] = detail["unnamed_kwh"] / days
    if STEP_PLUG in steps:
        unexplained = detail["total_kwh"] - detail.get("measured_kwh", 0.0) - detail.get("named_kwh", 0.0) - detail.get("background_kwh", 0.0)
        out[STEP_PLUG] = max(0.0, unexplained) / days * PLUG_SHARE
    return out


def next_step(picture: dict, questions: int, measured_devices: int, always_on_confirmed_w: float | None,
              detail: dict | None = None, untaught: int = 0) -> tuple[str, float | None]:
    """The one next best step and its gain in kWh a day (None when it is not known). The steps that apply are by rule;
    when the gain of every one of them is known the largest wins, otherwise the order is: confirm what is always on, name what the
    learning asks about, teach an appliance by turning it on, add a measuring plug."""
    floor = (picture.get("always_on") or {}).get("watts") or 0
    share = (picture.get("identified") or {}).get("share")
    steps = []
    if floor >= 80 and not always_on_confirmed_w:
        steps.append(STEP_ALWAYS_ON)
    if questions > 0:
        steps.append(STEP_TEACH)
    if untaught > 0 and STEP_TEACH not in steps:
        steps.append(STEP_TURN_ON)
    if measured_devices == 0 and (share is None or share < 0.6):
        steps.append(STEP_PLUG)
    if not steps:
        return (STEP_DONE if share is not None and share >= 0.9 else STEP_WAIT), None
    gains = step_gains(picture, questions, detail, steps)
    if len(gains) == len(steps):
        best = max(steps, key=lambda k: gains[k])
        return best, round(gains[best], 1)
    return steps[0], round(gains[steps[0]], 1) if steps[0] in gains else None
