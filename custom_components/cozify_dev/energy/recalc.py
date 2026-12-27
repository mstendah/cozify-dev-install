"""Work stored costs out again from known prices (the action `recalculate_costs`).

Only the cost is worked out again, never the kWh, the names or the events. Everything here is plain calculation on
the data it is given; the runtime gathers the data and writes the result (see `NilmRuntime.async_recalculate_costs`).
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from homeassistant.util import dt as dt_util

HOUR = 3600.0


class MissingPrices(Exception):
    """The prices do not cover what a day needs."""


def day_bounds(day: date) -> tuple[float, float]:
    """Local midnight to local midnight, as times: 23 or 25 hours on the days the clock changes."""
    tz = dt_util.get_default_time_zone()
    nxt = day + timedelta(days=1)
    return (datetime(day.year, day.month, day.day, tzinfo=tz).timestamp(),
            datetime(nxt.year, nxt.month, nxt.day, tzinfo=tz).timestamp())


def hour_starts(start: float, end: float) -> list[float]:
    out, t = [], start
    while t < end - 1e-6:
        out.append(t)
        t += HOUR
    return out


class PriceList:
    """Prices per kWh in the present currency: (start in seconds, price). A price holds until its slot ends."""

    def __init__(self, slots: list[tuple[float, float]]) -> None:
        self.slots = sorted({float(s): float(p) for s, p in slots}.items())
        self.starts = [s for s, _ in self.slots]
        gaps = [b - a for a, b in zip(self.starts, self.starts[1:]) if b > a]
        self.length = min(float(median(gaps)) if gaps else HOUR, HOUR)

    def at(self, ts: float) -> float | None:
        i = bisect_right(self.starts, ts + 1e-6) - 1
        if i < 0:
            return None
        start, price = self.slots[i]
        return price if ts < start + self.length - 1e-6 else None

    def covers(self, start: float, end: float) -> bool:
        return all(self.at(t) is not None for t in hour_starts(start, end))

    def cost(self, begin: float, end: float, kwh: float) -> float | None:
        """kWh spread evenly over a time span, each part at the price of its own time (None: a price is missing)."""
        if not kwh:
            return 0.0
        if end <= begin:
            price = self.at(begin)
            return None if price is None else kwh * price
        cuts = [begin, *(s for s in self.starts if begin < s < end), end]
        total = 0.0
        for a, b in zip(cuts, cuts[1:]):
            price = self.at(a)
            if price is None or self.at(b - 1e-3) is None:
                return None
            total += kwh * (b - a) / (end - begin) * price
        return total

    def mean(self, start: float, end: float, weights: dict[float, float] | None) -> tuple[float, str]:
        """The day's mean price: weighted by the home's consumption of each hour when it is known, else plain."""
        hours = hour_starts(start, end)
        prices = {h: self.at(h) for h in hours}
        if any(p is None for p in prices.values()):
            raise MissingPrices
        w = {h: max(0.0, (weights or {}).get(h, 0.0)) for h in hours}
        if sum(w.values()) > 0:
            return sum(prices[h] * w[h] for h in hours) / sum(w.values()), "mean weighted by the home's consumption"
        return sum(prices.values()) / len(hours), "plain mean price"


def recalc_day(day: date, rows: list[tuple[str, float, float | None]], prices: PriceList, *,
               cycles: dict[str, list[tuple[float, float, float]]],
               car_sessions: dict[str, list[dict]], counters: dict[str, dict[float, float]],
               weights: dict[float, float] | None, charges: list[dict]) -> dict[str, Any]:
    """One day's costs again. rows: (name, kWh, cost) as stored. cycles: name -> (start, end, Wh). car_sessions:
    a car's name -> its charging sessions of the day. counters: name -> kWh of each hour. charges: the day's stored
    sessions. Raises MissingPrices when a price that is needed is not there."""
    start, end = day_bounds(day)
    if not prices.covers(start, end):
        raise MissingPrices
    out_rows: list[dict] = []
    for name, kwh, old in rows:
        method, new = None, None
        sessions = car_sessions.get(name)
        spans = cycles.get(name)
        hourly = counters.get(name)
        if not kwh or kwh <= 0:
            method, new = "no energy", 0.0
        elif sessions and sum(s["kwh"] or 0.0 for s in sessions) > 0:
            got = [prices.cost(s["start"], s["end"], s["kwh"] or 0.0) for s in sessions]
            if None in got:
                raise MissingPrices
            new, method = sum(got) * kwh / sum(s["kwh"] or 0.0 for s in sessions), "charging sessions"
        elif spans and sum(w for _b, _e, w in spans) > 0:
            got = [prices.cost(b, e, w / 1000.0) for b, e, w in spans]
            if None in got:
                raise MissingPrices
            new, method = sum(got) * kwh / (sum(w for _b, _e, w in spans) / 1000.0), "stored cycles"
        elif hourly and sum(hourly.values()) > 0:
            got = [prices.cost(h, h + HOUR, k) for h, k in hourly.items()]
            if None in got:
                raise MissingPrices
            new, method = sum(got) * kwh / sum(hourly.values()), "energy counter by the hour"
        else:
            mean, method = prices.mean(start, end, weights)
            new = kwh * mean
        out_rows.append({"name": name, "kwh": round(kwh, 3), "old_cost": old, "new_cost": round(new, 3),
                         "method": method})
    out_charges: list[dict] = []
    for c in charges:
        new = prices.cost(c["start"], c["end"], c["kwh"] or 0.0)
        if new is None:
            raise MissingPrices
        out_charges.append({"charger": c["charger"], "start": c["start"], "old_cost": c["cost"],
                            "new_cost": round(new, 3)})
    return {"day": day.isoformat(), "rows": out_rows, "charges": out_charges,
            "total_kwh": round(sum(r["kwh"] for r in out_rows), 3),
            "total_cost": round(sum(r["new_cost"] for r in out_rows), 3)}
