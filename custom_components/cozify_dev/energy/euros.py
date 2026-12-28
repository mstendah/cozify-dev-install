"""Answers in euros (or the home's currency), the pure part: what the week cost, what each appliance cost and what
moving a flexible appliance to the cheapest time of day would save.

Only numbers already recorded are used: the home's hourly energy, the price of each hour and the appliances' runs.
Nothing is asked. Where the prices are missing the answers say so instead of guessing.
"""
from __future__ import annotations

import statistics
from typing import Callable

FLEXIBLE = ("washing_machine", "tumble_dryer", "dishwasher", "ev_charger", "water_heater")   # may start at another time
MIN_RUNS = 3                # runs seen before a suggestion is made
MIN_SAVING = 0.10           # a saving under this share is not worth a suggestion
MIN_PRICE_DAYS = 7          # days of prices behind the price of each hour of the day
COVER = 0.6                 # a cost is stated only when this share of the hours has a price (restarts leave gaps in the price record)
SURE = 0.9                  # at or above this share it is stated as measured; between COVER and SURE it is said to be about that


def window_cost(hours: dict[float, float], prices: dict[float, float], start: float, end: float) -> tuple[float, float | None]:
    """(kWh, cost) of the hours that start in [start, end). The cost is None when too few of those hours have a price."""
    used = [(t, k) for t, k in hours.items() if start <= t < end]
    kwh = sum(k for _t, k in used)
    priced = [(k, prices[t]) for t, k in used if t in prices]
    if not used or len(priced) < COVER * len(used):
        return kwh, None
    cost = sum(k * p for k, p in priced)
    unpriced = sum(k for t, k in used if t not in prices)
    if priced and unpriced:                         # the few hours without a price count at the mean price
        cost += unpriced * (cost / max(1e-9, sum(k for k, _p in priced)))
    return kwh, cost


def coverage(hours: dict[float, float], prices: dict[float, float], start: float, end: float) -> float:
    """The share of the energy of the hours in [start, end) that has a price (1.0 with no hours)."""
    used = [(t, k) for t, k in hours.items() if start <= t < end]
    total = sum(k for _t, k in used)
    if not used:
        return 1.0
    if total <= 0:
        return sum(1 for t, _k in used if t in prices) / len(used)
    return sum(k for t, k in used if t in prices) / total


def profile(prices: dict[float, float], hod_of: Callable[[float], int]) -> list[float] | None:
    """The mean price of each hour of the day, or None with fewer than MIN_PRICE_DAYS days of prices."""
    by: list[list[float]] = [[] for _ in range(24)]
    for t, p in prices.items():
        by[hod_of(t)].append(p)
    if min(len(x) for x in by) < MIN_PRICE_DAYS:
        return None
    return [sum(x) / len(x) for x in by]


def run_cost(prof: list[float], start_hour: int, kwh: float, hours: float) -> float:
    """What a run of `kwh` spread evenly over `hours` costs when it starts on the hour `start_hour`."""
    hours = max(0.25, hours)
    per_h, left, cost, h = kwh / hours, hours, 0.0, start_hour
    while left > 1e-9:
        part = min(1.0, left)
        cost += per_h * part * prof[h % 24]
        left -= part
        h += 1
    return cost


def usual_hour(starts: list[int]) -> int:
    """The hour of the day the runs most often start in (ties: the earlier)."""
    counts = {h: sum(1 for s in starts if s == h) for h in set(starts)}
    return min(counts, key=lambda h: (-counts[h], h))


def suggest(runs: list[tuple[int, float, float]], prof: list[float] | None, weekly_runs: float) -> dict | None:
    """runs: (start hour, kWh, seconds) of one appliance. {usual, best, saving_pct, per_run, per_year} or None."""
    if prof is None or len(runs) < MIN_RUNS:
        return None
    usual = usual_hour([r[0] for r in runs])
    kwh = statistics.median(r[1] for r in runs)
    hours = max(0.25, statistics.median(r[2] for r in runs) / 3600.0)
    if kwh <= 0.05:
        return None
    now = run_cost(prof, usual, kwh, hours)
    best = min(range(24), key=lambda h: (run_cost(prof, h, kwh, hours), h))
    cheap = run_cost(prof, best, kwh, hours)
    if now <= 0 or (now - cheap) / now < MIN_SAVING:
        return None
    return {"usual": usual, "best": best, "saving_pct": round(100 * (now - cheap) / now), "per_run": round(now - cheap, 3),
            "per_year": round((now - cheap) * weekly_runs * 52, 1), "kwh": round(kwh, 2), "hours": round(hours, 2)}


def top_cost(this: dict[str, tuple[float, float | None]], prev: dict[str, tuple[float, float | None]],
             avg_price: float | None, skip: Callable[[str], bool], n: int = 5) -> list[dict]:
    """The appliances that cost most this week: {name, kwh, cost, estimated, change_pct}. A cost that is not known for
    every day is estimated at the week's mean price, and said so."""
    rows = []
    for name, (kwh, cost) in this.items():
        if name.startswith("__") or skip(name) or kwh < 0.05:
            continue
        est = cost is None
        if est and avg_price is None:
            continue
        value = kwh * avg_price if est else cost
        before = prev.get(name)
        change = None
        if before and before[0] > 0.5 and kwh > 0.5:
            change = round(100 * (kwh - before[0]) / before[0])
        rows.append({"name": name, "kwh": round(kwh, 1), "cost": round(value, 2), "estimated": est, "change_pct": change})
    rows.sort(key=lambda r: -r["cost"])
    return rows[:n]


def tune_year(tips: list[dict], this: dict[str, tuple[float, float | None]], avg_price: float | None) -> list[dict]:
    """The yearly saving of a tip follows the appliance's own cost this week (the figure the owner sees in the list): the
    week's cost times the share saved times 52. Prices of the last two weeks made a different, bigger number. With no
    cost for the week the first figure is kept."""
    for tip in tips:
        kwh, cost = this.get(tip["name"], (0.0, None))
        value = cost if cost is not None else (kwh * avg_price if avg_price is not None else None)
        if value and value > 0:
            tip["per_year"] = round(value * tip["saving_pct"] / 100.0 * 52, 1)
    return tips


WEEKLY = {      # the weekly notification, in the language of Home Assistant (English where it is missing)
    "en": ("Your week in electricity", "This week: {kwh} kWh, {cost}{vs}.{top}{tip}", " ({pct:+d} % on last week)", " Biggest: {name} ({cost}).",
           " Tip: {name} would cost {pct} % less if it started at {hour}:00."),
    "sv": ("Din vecka i el", "Den här veckan: {kwh} kWh, {cost}{vs}.{top}{tip}", " ({pct:+d} % mot förra veckan)", " Störst: {name} ({cost}).",
           " Tips: {name} skulle kosta {pct} % mindre om den startade kl. {hour}:00."),
    "fi": ("Viikkosi sähkönä", "Tällä viikolla: {kwh} kWh, {cost}{vs}.{top}{tip}", " ({pct:+d} % viime viikkoon verrattuna)", " Suurin: {name} ({cost}).",
           " Vinkki: {name} maksaisi {pct} % vähemmän, jos se alkaisi klo {hour}:00."),
}


def weekly_text(answer: dict, language: str, money: Callable[[float], str]) -> tuple[str, str] | None:
    """(title, message) of the weekly summary, or None when the week has no cost to tell."""
    if not answer.get("ready") or answer["week"]["cost"] is None:
        return None
    title, body, vs, top, tip = WEEKLY.get(language, WEEKLY["en"])
    before = answer["before"]["cost"]
    pct = f"{(100 * (answer['week']['cost'] - before) / before):.0f}" if before else None
    text = body.format(kwh=round(answer["week"]["kwh"]), cost=money(answer["week"]["cost"]),
                       vs=vs.format(pct=int(pct)) if pct is not None else "",
                       top=top.format(name=answer["top"][0]["name"], cost=money(answer["top"][0]["cost"])) if answer["top"] else "",
                       tip=tip.format(name=answer["tips"][0]["name"], pct=answer["tips"][0]["saving_pct"], hour=answer["tips"][0]["best"])
                       if answer["tips"] else "")
    return title, text
