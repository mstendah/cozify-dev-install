"""What the quarter ledger offers from outside: the action `import_cost_history` and the websocket command
`cozify/han_cost_bars` (see quarters.py).

The import fills in the past: consumption from the hourly statistics of an energy sensor, prices from a list you give
(15 minutes or hourly). Hourly consumption is stored as four equal quarters marked "hour". The action runs as a dry
run unless told otherwise, and a real run keeps a backup under a stamp that `restore` puts back, in the style of
`recalculate_costs`.
"""
from __future__ import annotations

import calendar
import math
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from functools import partial
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from ..common import entries
from ..const import KIND_HAN
from .const import DOMAIN
from .pricing import FLAT, CostMeter, Pricing
from .quarters import QUARTER, day_of

MAX_DAYS = 800
WS_BARS = f"{DOMAIN}/han_cost_bars"
WS_SERIES = f"{DOMAIN}/han_cost_series"
SERVICE_IMPORT = vol.Schema({
    vol.Optional("entry_id"): cv.string,
    vol.Optional("start"): cv.string,
    vol.Optional("end"): cv.string,
    vol.Optional("statistic_id"): cv.string,
    vol.Optional("prices"): vol.All(cv.ensure_list, [vol.All([vol.Coerce(float)], vol.Length(min=2, max=2))]),
    vol.Optional("prices_vat", default="included"): vol.In(["included", "excluded"]),
    vol.Optional("vat_percent"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    vol.Optional("margin"): vol.Coerce(float),
    vol.Optional("transfer"): vol.Coerce(float),
    vol.Optional("tax"): vol.Coerce(float),
    vol.Optional("currency"): vol.All(cv.string, vol.Match(r"^[A-Z]{3}$")),
    vol.Optional("overwrite", default=False): cv.boolean,
    vol.Optional("dry_run", default=True): cv.boolean,
    vol.Optional("restore"): cv.string,
})


# --- the calculation: plain functions, no Home Assistant ----------------------------------------------------------
def hourly_consumption(stat_rows, start: float, end: float, max_step: float = CostMeter.MAX_STEP_KWH):
    """The consumption of each hour from the hourly statistics of a counter.

    stat_rows: [(start of an hour in epoch seconds, the counter's state at the end of that hour)], including the hour
    before `start` as the first reading. Uses the differences of the state, not the statistics' own `change`, because
    sums can hold reset jumps. A missing hour is not guessed per hour: the difference over the gap is spread evenly
    over the hours in it. A drop or a jump above the step limit is not consumption: those hours are left out and
    reported. Returns (kWh by the start of each hour, the problems found, how many hours were spread)."""
    rows = sorted((float(t), float(s)) for t, s in stat_rows if s is not None)
    hours: dict[float, float] = {}
    issues: list[dict] = []
    spread = 0
    for (t0, s0), (t1, s1) in zip(rows, rows[1:]):
        n = int(round((t1 - t0) / 3600.0))
        if n < 1:
            continue
        diff = s1 - s0
        limit = max_step * math.ceil(n / 24.0)       # a gap of days may hold days of consumption; a meter change is still far above
        if diff < -1e-9:
            issues.append({"hour": int(t1), "problem": "drop", "kwh": round(diff, 4)})
            continue
        if diff > limit:
            issues.append({"hour": int(t1), "problem": "jump", "kwh": round(diff, 4)})
            continue
        if n > 1:
            spread += n
        for i in range(1, n + 1):
            h = t0 + i * 3600.0
            if start <= h < end:
                hours[h] = hours.get(h, 0.0) + diff / n
    return hours, issues, spread


def plan_quarters(hours: dict[float, float], prices, pricing: Pricing, *, spot: bool, cur: str, tz,
                  vat_included: bool, vat_percent: float | None) -> dict[int, list]:
    """Quarter rows from hourly consumption. `prices` is a recalc.PriceList in the main currency per kWh (or None).
    Each hour is four equal quarters; a quarter without a price has no cost."""
    rows: dict[int, list] = {}
    for hour, kwh in sorted(hours.items()):
        for i in range(4):
            q = int(hour) + i * QUARTER
            part = kwh / 4.0
            price = prices.at(q) if prices is not None else None
            if price is None:
                rows[q] = [part, None, None, None, cur, "hour"]
                continue
            energy = price * 100.0 * (1.0 if vat_included else 1.0 + (vat_percent or 0.0) / 100.0)
            total = pricing.total(energy, datetime.fromtimestamp(q, tz), spot)
            rows[q] = [part, round(energy, 6), round(total, 6), part * total / 100.0, cur, "hour"]
    return rows


def month_report(rows: dict[int, list], tz) -> list[dict]:
    """kWh and cost per local month; the cost counts the priced quarters only and says how many are not."""
    months: dict[str, dict] = {}
    for q, r in sorted(rows.items()):
        m = months.setdefault(day_of(q, tz).strftime("%Y-%m"),
                              {"month": day_of(q, tz).strftime("%Y-%m"), "kwh": 0.0, "cost": 0.0, "quarters": 0,
                               "unpriced_quarters": 0})
        m["kwh"] += r[0]
        m["quarters"] += 1
        if r[3] is None:
            m["unpriced_quarters"] += 1
        else:
            m["cost"] += r[3]
    return [{**m, "kwh": round(m["kwh"], 3), "cost": round(m["cost"], 4)} for m in months.values()]


# --- reading what Home Assistant has ---------------------------------------------------------------------------------
ENERGY_UNITS = {"wh", "kwh", "mwh", "gwh"}


async def _read_statistics(hass: HomeAssistant, statistic_id: str, lo: datetime, hi: datetime) -> list[tuple[float, float]]:
    """The hourly states of an energy counter, always in kWh (a counter kept in Wh or MWh is converted by the recorder)."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period

    recorder = get_instance(hass)
    meta = await recorder.async_add_executor_job(partial(get_metadata, hass, statistic_ids={statistic_id}))
    found = (meta or {}).get(statistic_id)
    if not found:
        raise ServiceValidationError(f"There is no statistic {statistic_id}")
    unit = str((found[1] or {}).get("unit_of_measurement") or "")
    if unit.strip().lower() not in ENERGY_UNITS:
        raise ServiceValidationError(
            f"{statistic_id} is not an energy counter (its unit is {unit or 'none'}): give the statistic of the "
            f"meter's imported energy in Wh, kWh or MWh")
    got = await recorder.async_add_executor_job(partial(
        statistics_during_period, hass, lo, hi, {statistic_id}, "hour", {"energy": "kWh"}, {"state"}))
    out = []
    for r in (got or {}).get(statistic_id, []):
        start, state = r.get("start"), r.get("state")
        if start is None or state is None:
            continue
        out.append((start.timestamp() if isinstance(start, datetime) else float(start), float(state)))
    return out


def _moment(text: str | None, tz, *, end: bool) -> datetime | None:
    """A date is a whole local day (an end date includes that day); a date and time is that moment."""
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text.strip()):          # a date alone is a whole day (the parser would read it as midnight)
        day = dt_util.parse_date(text.strip())
        if day is None:
            raise ServiceValidationError(f"Not a date: {text}")
        day = day + timedelta(days=1) if end else day
        return datetime(day.year, day.month, day.day, tzinfo=tz)
    stamp = dt_util.parse_datetime(text)
    if stamp is None:
        raise ServiceValidationError(f"Not a date or a time: {text}")
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=tz)


def _runtime(hass: HomeAssistant, entry_id: str | None):
    found = [e for e in entries(hass, KIND_HAN) if not entry_id or e.entry_id == entry_id]
    if not found:
        raise ServiceValidationError("No Cozify HAN" + (f" with the id {entry_id}" if entry_id else ""))
    if len(found) > 1:
        raise ServiceValidationError("More than one Cozify HAN: give entry_id")
    runtime = (hass.data.get(DOMAIN) or {}).get(f"price_{found[0].entry_id}")
    if runtime is None or not runtime.ledger.loaded:
        raise ServiceValidationError("The Cozify HAN is not running yet")
    return found[0], runtime


async def async_import(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    entry, rt = _runtime(hass, call.data.get("entry_id"))
    store = rt.store
    if call.data.get("restore"):
        stamp = call.data["restore"]
        if stamp not in await hass.async_add_executor_job(store.backups, rt.meter_id):
            raise ServiceValidationError(f"No backup {stamp}")
        await rt.async_flush(hass)
        done = await hass.async_add_executor_job(store.restore, rt.meter_id, stamp)
        rt.ledger.set_rows(done)
        rt.coordinator.async_update_listeners()      # the sensors follow at once
        return {"restored": len(done), "backup": stamp}
    tz = dt_util.get_default_time_zone()
    data = call.data
    for need in ("start", "end", "statistic_id", "prices"):
        if not data.get(need):
            raise ServiceValidationError(f"{need} is needed")
    start, end = _moment(data["start"], tz, end=False), _moment(data["end"], tz, end=True)
    now = dt_util.now()
    end = min(end, now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0))
    if end <= start:
        raise ServiceValidationError("The end is not after the start")
    if (end - start).days > MAX_DAYS:
        raise ServiceValidationError(f"At most {MAX_DAYS} days at a time")
    if data["prices_vat"] == "excluded" and data.get("vat_percent") is None:
        raise ServiceValidationError("vat_percent is needed when the prices are without VAT")
    from ..energy.recalc import PriceList
    cur = data.get("currency") or rt.currency
    p = rt.pricing
    pricing = replace(p, **{k: v for k, v in (("margin", data.get("margin")), ("tax", data.get("tax"))) if v is not None})
    if data.get("transfer") is not None:
        pricing = replace(pricing, transfer_type=FLAT, transfer_price=data["transfer"])
    price_list = PriceList([(ms / 1000.0, price) for ms, price in data["prices"]])
    stats = await _read_statistics(hass, data["statistic_id"], start - timedelta(hours=1), end)
    hours, issues, spread = hourly_consumption(stats, start.timestamp(), end.timestamp())
    rows = plan_quarters(hours, price_list, pricing, spot=rt.spot, cur=cur, tz=tz,
                         vat_included=data["prices_vat"] == "included", vat_percent=data.get("vat_percent"))
    have = await hass.async_add_executor_job(store.existing, rt.meter_id, int(start.timestamp()), int(end.timestamp()))
    live = [q for q in rows if q in have and have[q][5] == "live"]
    total_hours = int(round((end.timestamp() - start.timestamp()) / 3600.0))     # real hours: a clock change is not one more or less
    answer: dict[str, Any] = {
        "dry_run": data["dry_run"], "currency": cur, "from": start.isoformat(), "to": end.isoformat(),
        "months": month_report(rows, tz), "quarters": len(rows),
        "kwh": round(sum(r[0] for r in rows.values()), 3),
        "cost": round(sum(r[3] for r in rows.values() if r[3] is not None), 4),
        "unpriced_quarters": sum(1 for r in rows.values() if r[3] is None),
        "hours_without_data": max(0, total_hours - len(hours)), "hours_spread_over_gaps": spread,
        "problems": issues[:20], "problem_count": len(issues),
        "existing_quarters": len(have), "live_quarters_in_the_way": len(live),
        "live_quarters_kept": 0 if data["overwrite"] else len(live),
    }
    if data["dry_run"]:
        return answer
    await rt.async_flush(hass)
    stamp = dt_util.utcnow().strftime("%Y%m%dT%H%M%SZ")
    written = await hass.async_add_executor_job(store.apply_import, rt.meter_id, stamp, rows, data["overwrite"])
    rt.ledger.set_rows(written)
    rt.coordinator.async_update_listeners()      # the sensors follow at once
    return {**answer, "written_quarters": len(written), "backup": stamp}


@callback
def async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "import_cost_history"):
        return
    from homeassistant.helpers.service import async_register_admin_service

    async def _import(call: ServiceCall):
        return await async_import(hass, call)

    async_register_admin_service(hass, DOMAIN, "import_cost_history", _import, SERVICE_IMPORT,
                                 supports_response=SupportsResponse.ONLY)
    websocket_api.async_register_command(hass, ws_cost_bars)
    websocket_api.async_register_command(hass, ws_cost_series)


# --- the bars of the Cost page ----------------------------------------------------------------------------------------
def cost_bars(rt, kind: str, count: int) -> list[dict]:
    """Bars for days, weeks or months from the quarters, with the fixed fees of each day added as a part of their own,
    so that the bars of a month add up to the month's total on the page (the energy part is the day's total)."""
    ledger = rt.ledger
    today = datetime.fromtimestamp(dt_util.now().timestamp(), ledger.tz).date()
    fees_month = rt.pricing.fees_month
    out = []
    for bar in ledger.bars(kind, today, count, rt.currency, dt_util.now().timestamp()):
        fees, day, last = 0.0, date.fromisoformat(bar["start"]), date.fromisoformat(bar["end"])
        while day <= last:
            fees += fees_month / calendar.monthrange(day.year, day.month)[1]
            day += timedelta(days=1)
        fees = round(fees, 4)
        out.append({**bar, "fees": fees, "energy_cost": bar["cost"], "cost": round(bar["cost"] + fees, 5)})
    return out


@callback
@websocket_api.websocket_command({
    vol.Required("type"): WS_SERIES,
    vol.Required("entry_id"): cv.string,
    vol.Required("hours"): vol.All(vol.Coerce(int), vol.Range(min=1, max=168)),
})
def ws_cost_series(hass, connection, msg) -> None:
    """The power and the price of each quarter of the last hours, for the 24 hour and 7 day charts."""
    rt = (hass.data.get(DOMAIN) or {}).get(f"price_{msg['entry_id']}")
    if rt is None or not rt.ledger.loaded:
        connection.send_result(msg["id"], {"rows": [], "covers": False, "currency": None})
        return
    got = rt.ledger.series(dt_util.now().timestamp(), msg["hours"], rt.currency)
    connection.send_result(msg["id"], {**got, "currency": rt.currency})


@callback
@websocket_api.websocket_command({
    vol.Required("type"): WS_BARS,
    vol.Required("entry_id"): cv.string,
    vol.Required("period"): vol.In(["day", "week", "month"]),
    vol.Optional("count"): vol.All(vol.Coerce(int), vol.Range(min=1, max=400)),
})
def ws_cost_bars(hass, connection, msg) -> None:
    rt = (hass.data.get(DOMAIN) or {}).get(f"price_{msg['entry_id']}")
    if rt is None or not rt.ledger.loaded:
        connection.send_result(msg["id"], {"bars": [], "currency": None})
        return
    count = msg.get("count") or {"day": 14, "week": 12, "month": 12}[msg["period"]]
    connection.send_result(msg["id"], {"bars": cost_bars(rt, msg["period"], count), "currency": rt.currency,
                                       "first": rt.ledger.first_date().isoformat() if rt.ledger.first_date() else None})
