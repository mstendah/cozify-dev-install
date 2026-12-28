"""Entities for what the electricity really costs (see pricing.py).

  sensor  Total Electricity Price          HAN price + margin + transfer + tax (c/kWh)
  sensor  Total Electricity Price Per kWh  the same in EUR/kWh, for the Energy dashboard
  sensor  Current Tariff                   day / night / winter day / other time (not for a flat transfer price)
  sensor  Electricity Cost Today / This Month
  sensor  Cheapest Period Start            start of the cheapest run of N hours still to come
  binary  Cheap Electricity Now            on during the N cheapest hours of the day
"""
from __future__ import annotations

import asyncio
import re
import time
from collections import namedtuple
from datetime import datetime, timedelta

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

import logging

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
from .pricing import FLAT, TARIFF_STATES, CostMeter, Pricing, RollingMeter, cheap_now, cheapest_period, price_at
from .entity import CozifyBaseEntity
from .quarters import LOAD_DAYS, Ledger, QuarterStore
from .sensor import MINOR_UNITS

FLUSH_EVERY = timedelta(seconds=60)
PeriodSum = namedtuple("PeriodSum", "cost kwh since partial complete source missing")    # missing: hours are missing inside a period that did begin at its start


def quarter_db_path(hass) -> str:
    return hass.config.path(".storage/cozify_han_quarters.db")


async def async_store(hass) -> QuarterStore:
    """The one file all meters keep their quarters in; opened once."""
    data = hass.data.setdefault(DOMAIN, {})
    lock = data.setdefault("quarter_store_lock", asyncio.Lock())
    async with lock:
        store = data.get("quarter_store")
        if store is None:
            store = await hass.async_add_executor_job(QuarterStore, quarter_db_path(hass))
            data["quarter_store"] = store

            async def _close(_event) -> None:
                await hass.async_add_executor_job(store.close)

            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _close)
        return store


class PriceRuntime:
    """The price right now and the cost so far, for one meter."""

    def __init__(self, coordinator, pricing: Pricing, meter_id: str = "") -> None:
        self.coordinator = coordinator
        self.pricing = pricing
        self.meter_id = meter_id
        self.ledger = Ledger(dt_util.get_default_time_zone())     # consumption and cost per quarter (quarters.py)
        self.store: QuarterStore | None = None
        self.starting = False                                   # the quarters are being opened and read
        self.failed = False                                     # ... and could not be: the running sums are used
        self.floors = True                                      # until the first sums after that are written (see _Held)
        self._raw_src = None
        self._raw: list[list] = []
        self.day = CostMeter("day")
        self.month = CostMeter("month")
        self.year = CostMeter("year")
        self.rolling = RollingMeter()
        self._slots_src = None
        self._slots: list[list] = []
        self._sums: dict = {}               # what the sums were made of, and what they came to (see _memo)

    # --- what the HAN reports ---------------------------------------------
    @property
    def _han(self) -> dict:
        prices = (self.coordinator.data or {}).get("prices")
        return prices if isinstance(prices, dict) else {}

    @property
    def spot(self) -> bool:
        return ((self.coordinator.data or {}).get("config") or {}).get("s") is True

    @property
    def currency(self) -> str:
        cur = self._han.get("currency")
        # it ends up in dashboard HTML and templates: only a plain code (EUR, SEK, NOK, DKK ...)
        return cur if isinstance(cur, str) and re.fullmatch(r"[A-Z]{3}", cur) else "EUR"

    @property
    def minor_unit(self) -> str:
        return f"{MINOR_UNITS.get(self.currency, f'{self.currency}/100')}/kWh"

    def energy_price(self) -> float | None:
        price = self._han.get("price")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            return None
        return float(price)

    # --- with margin, transfer and tax ---------------------------------------
    def parts(self) -> dict | None:
        price = self.energy_price()
        if price is None:
            return None
        return self.pricing.parts(price, dt_util.now(), self.spot)

    def total(self) -> float | None:
        parts = self.parts()
        return parts["total"] if parts else None

    def slots(self) -> list[list]:
        """All known price slots as total prices; recalculated only when the HAN's list changes."""
        raw = self._han.get("prices") or []
        src = (tuple(tuple(item) if isinstance(item, (list, tuple)) else item for item in raw), self.spot)
        if src != self._slots_src:
            self._slots = self.pricing.total_slots(raw, dt_util.get_default_time_zone(), self.spot)
            self._slots_src = src
        return self._slots

    def raw_slots(self) -> list[list]:
        """The HAN's own price slots [[start in ms, energy price]], sorted; recalculated only when the list changes."""
        raw = self._han.get("prices") or []
        src = tuple(tuple(item) if isinstance(item, (list, tuple)) else item for item in raw)
        if src != self._raw_src:
            out = []
            for item in raw:
                try:
                    out.append([int(item[0]), float(item[1])])
                except (TypeError, ValueError, IndexError):
                    continue
            self._raw, self._raw_src = sorted(out), src
        return self._raw

    def quarter_price(self, start: int):
        """(energy price, total price) in c/kWh for the quarter that starts at this time, or None when it has no
        price. A quarter that is only just over and has no slot takes the price now (a fixed price has no slots)."""
        energy = price_at(self.raw_slots(), start * 1000)
        if energy is None and time.time() - start <= 1800:
            energy = self.energy_price()
        if energy is None:
            return None
        when = datetime.fromtimestamp(start, self.ledger.tz)
        return energy, self.pricing.total(energy, when, self.spot)

    def price_at(self, timestamp: float) -> float | None:
        """Total price (c/kWh) at a time today; the price now when that slot is not known."""
        found = price_at(self.slots(), timestamp * 1000)
        return found if found is not None else self.total()

    # --- cost ---------------------------------------------------------------
    @callback
    def update(self) -> None:
        realtime = (self.coordinator.data or {}).get("realtime") or {}
        try:
            meter = float(realtime["ic"])
        except (KeyError, TypeError, ValueError):
            meter = None
        now, price, cur = dt_util.now(), self.total(), self.currency
        self.day.update(now, meter, price, cur)
        self.month.update(now, meter, price, cur)
        self.year.update(now, meter, price, cur)
        # The year is at least this month: a year sum that began today takes over what the month has.
        if self.year.key and self.month.key and self.month.key.startswith(self.year.key) and self.year.energy < self.month.energy:
            self.year.energy, self.year.cost = self.month.energy, self.month.cost
            self.year.since = self.month.since or self.month.start(now).date().isoformat()
        self.rolling.update(now, meter, price, cur)
        if self.ledger.loaded:
            self.ledger.live(now.timestamp(), meter, self.quarter_price, cur)

    # --- the sums: from the quarters when they reach back as far as the running sums, else the running sums ----------
    def _memo(self, key, make):
        """A sum is worked out once for as long as nothing it is made of has changed: not at every state write of each sensor
        (a value and its attributes ask for the same sum, and so do two sensors). What it is made of: the rows (version), the
        running sums (their readings) and the clock (a window moves with it, so it is good for one second)."""
        meters = tuple((m.key, m.cost, m.energy, m.since, m.last_kwh, m.currency) for m in (self.day, self.month, self.year))
        roll = self.rolling
        stamp = (self.ledger.version, self.ledger.loaded, int(dt_util.now().timestamp()), meters,
                 roll.last_kwh, roll.began, len(roll.hours), roll.currency, self.currency)
        if self._sums.get("stamp") != stamp:
            self._sums = {"stamp": stamp}
        if key not in self._sums:
            self._sums[key] = make()
        return self._sums[key]

    def totals(self, kind: str) -> PeriodSum | None:
        return self._memo(("totals", kind), lambda: self._totals(kind))

    def _totals(self, kind: str) -> PeriodSum | None:
        meter = {"day": self.day, "month": self.month, "year": self.year}[kind]
        if self.ledger.loaded:
            today = datetime.fromtimestamp(dt_util.now().timestamp(), self.ledger.tz).date()
            t = self.ledger.period_totals(kind, today, self.currency, dt_util.now().timestamp())
            if t.n and self._ledger_covers(meter, t):
                return PeriodSum(t.cost, t.kwh, t.since, t.partial, t.complete, "quarters", bool(t.holes and not t.late))
        if meter.key is None:
            return None
        return PeriodSum(meter.cost, meter.energy, meter.since, _partial(meter), True, "meter", False)

    @staticmethod
    def _holds_as_much(kwh: float, running: float) -> bool:
        return kwh >= running - max(0.05, 0.005 * running)

    def _ledger_covers(self, meter, t) -> bool:
        """The quarters take over a period only when they hold at least as much energy as the running sum does, always:
        an update in the middle of a day, or an import of some other month, must not make a total drop to a few kWh."""
        return meter.key is None or self._holds_as_much(t.kwh, meter.energy)

    def window(self, hours: int) -> tuple[float, float, bool, bool]:
        return self._memo(("window", hours), lambda: self._window(hours))

    def _window(self, hours: int) -> tuple[float, float, bool, bool]:
        """(kWh, cost, partial, cost known) over the last hours."""
        now, roll = dt_util.now(), self.rolling
        if self.ledger.loaded:
            w = self.ledger.window_totals(now.timestamp(), hours, self.currency)
            running = roll.window(now, hours)[0] if roll.hours else 0.0
            if w.n and self._holds_as_much(w.kwh, running):
                return w.kwh, w.cost, w.partial, w.complete
        kwh, cost, partial = roll.window(now, hours)
        return kwh, cost, partial, roll.cost_known(now, hours)

    # --- the file ------------------------------------------------------------------------------------------------
    async def async_start(self, hass, entry) -> None:
        """Open the file, read the quarters, and write what changed once a minute and when the entry stops."""
        self._write_on_schedule(hass, entry)
        await self._async_load(hass)

    @property
    def waiting(self) -> bool:
        """The quarters are being read: the sums say what they said before the restart, never the running sums, which
        differ from the quarters (a sensor that showed one value and then the other would make a false jump in the history)."""
        return self.starting and not self.ledger.loaded and not self.failed

    def start_in_background(self, hass, entry) -> None:
        """The same, but the sensor platform does not wait for it: at start the executor and the disk are busy, and Home
        Assistant counts the time the platform takes to be set up (it warned after 10 seconds). Until the quarters are
        read the sums come from the running sums the sensors restore, and the meter's readings are not put in the
        quarters (the step to the first reading after the load is spread over the time between them)."""
        if self.starting:
            return
        self.starting = True
        self._write_on_schedule(hass, entry)
        entry.async_create_background_task(hass, self._async_load_and_publish(hass), f"{DOMAIN}_quarters_{self.meter_id}")

    def _write_on_schedule(self, hass, entry) -> None:
        async def _flush(_now=None) -> None:
            await self.async_flush(hass)

        entry.async_on_unload(async_track_time_interval(hass, _flush, FLUSH_EVERY, cancel_on_shutdown=True))
        entry.async_on_unload(_flush)

    async def _async_load(self, hass) -> None:
        self.starting = True
        self.store = await async_store(hass)
        since = time.time() - LOAD_DAYS * 86400
        rows, last_kwh, last_ts = await hass.async_add_executor_job(self.store.load, self.meter_id, since)
        self.ledger.set_loaded(rows, last_kwh, last_ts)

    async def _async_load_and_publish(self, hass) -> None:
        try:
            await self._async_load(hass)
        except Exception as err:  # noqa: BLE001 - the running sums keep the sensors going
            _LOGGER.warning("The quarter-hour costs could not be read, the running sums are used: %s", err)
            self.failed = True
            self.update()
            self.coordinator.async_update_listeners()       # the sensors now go over to the running sums
            self.floors = False
            return
        self.update()
        self.coordinator.async_update_listeners()           # the sensors now say what the quarters say
        self.floors = False

    async def async_flush(self, hass) -> None:
        if self.store is None:
            return
        rows, state = self.ledger.take_dirty()
        if not rows and state is None:
            return
        try:
            await hass.async_add_executor_job(self.store.write, self.meter_id, rows, state)
        except Exception as err:  # noqa: BLE001 - the next flush tries again
            _LOGGER.warning("The quarter-hour costs could not be saved, trying again: %s", err)
            self.ledger.put_back(rows, state)


def runtime_for(hass, entry, coordinator) -> PriceRuntime:
    data = hass.data.setdefault(DOMAIN, {})
    key = f"price_{entry.entry_id}"
    if key not in data or data[key].coordinator is not coordinator:
        data[key] = PriceRuntime(coordinator, Pricing.from_options(entry.options), entry.entry_id)
    return data[key]


def price_sensors(coordinator, entry, price: PriceRuntime, info) -> list:
    sensors = [
        TotalPriceSensor(coordinator, entry, price, info),
        PricePerKwhSensor(coordinator, entry, price, info),
        CostSensor(coordinator, entry, price, info, price.day, "cost_today", "Electricity Cost Today"),
        CostSensor(coordinator, entry, price, info, price.month, "cost_month", "Electricity Cost This Month"),
        CostSensor(coordinator, entry, price, info, price.year, "cost_year", "Electricity Cost This Year"),
        RollingSensor(coordinator, entry, price, info, 24, True, "cost_24h", "Electricity Cost 24h"),
        RollingSensor(coordinator, entry, price, info, 168, True, "cost_7d", "Electricity Cost 7d"),
        EnergySensor(coordinator, entry, price, info, price.day, "kwh_today", "Electricity Used Today"),
        RollingSensor(coordinator, entry, price, info, 24, False, "kwh_24h", "Consumption 24h"),
        RollingSensor(coordinator, entry, price, info, 168, False, "kwh_7d", "Consumption 7d"),
        EnergySensor(coordinator, entry, price, info, price.month, "kwh_month", "Consumption This Month"),
        EnergySensor(coordinator, entry, price, info, price.year, "kwh_year", "Consumption This Year"),
        CheapestPeriodSensor(coordinator, entry, price, info),
    ]
    if price.pricing.transfer_type != FLAT:
        sensors.append(CurrentTariffSensor(coordinator, entry, price, info))
    return sensors


class _PriceEntity(CozifyBaseEntity):
    def __init__(self, coordinator, entry, price: PriceRuntime, info, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator, entry, info)
        self._price = price
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_icon = icon


class TotalPriceSensor(_PriceEntity, SensorEntity):
    """What a kWh costs right now, everything included."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset({"prices"})

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "price_total", "Total Electricity Price", "mdi:cash-multiple")

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.minor_unit

    @property
    def native_value(self):
        return self._price.total()

    @property
    def extra_state_attributes(self):
        p = self._price.pricing
        parts = self._price.parts() or {}
        return {
            "energy": parts.get("energy"), "margin": parts.get("margin"),
            "transfer": parts.get("transfer"), "tax": parts.get("tax"),
            "tariff": p.tariff(dt_util.now()), "spot_pricing": self._price.spot,
            "currency": self._price.currency, "configured": p.configured,
            "price_low": p.price_low, "price_high": p.price_high,
            "prices": self._price.slots(),
        }


class PricePerKwhSensor(_PriceEntity, SensorEntity):
    """The total price in the main currency unit: pick this as the price in the Energy dashboard."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 4

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "price_total_main", "Total Electricity Price Per kWh",
                         "mdi:cash")

    @property
    def native_unit_of_measurement(self) -> str:
        return f"{self._price.currency}/kWh"

    @property
    def native_value(self):
        total = self._price.total()
        return None if total is None else round(total / 100.0, 6)


class CurrentTariffSensor(_PriceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = TARIFF_STATES
    _attr_translation_key = "tariff"

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "tariff", "Current Tariff", "mdi:clock-time-eight-outline")

    @property
    def native_value(self) -> str:
        return self._price.pricing.tariff(dt_util.now())

    @property
    def extra_state_attributes(self):
        return {"transfer_price": self._price.pricing.transfer(dt_util.now())}


_STANDARD_ATTRIBUTES = frozenset({"unit_of_measurement", "device_class", "friendly_name", "icon", "state_class", "last_reset",
                                  "supported_features", "suggested_display_precision", "options"})
ROLLING_HELD_MAX_AGE = timedelta(hours=1)


class _Held(RestoreEntity):
    """What the sums said before the restart, shown until the quarters are read (PriceRuntime.waiting): only when it is of
    the same day, month or year (a window: not older than an hour), else nothing (unknown).

    The first sums written after the quarters are read (or could not be) are never less than that: a period's sum only
    grows, a window is never 0 where it was not (a sum that goes down, or to 0, at a start is a false step in the long-term
    statistics of a total). Later sums are free to be corrected."""

    _held = None            # the restored state, when it is of the period now

    def _same_period(self, last) -> bool:
        now = dt_util.now()
        then = dt_util.as_local(last.last_updated)
        meter = getattr(self, "_meter", None)
        if meter is None:
            return now - then <= ROLLING_HELD_MAX_AGE
        same = {"day": (then.year, then.month, then.day) == (now.year, now.month, now.day),
                "month": (then.year, then.month) == (now.year, now.month),
                "year": then.year == now.year}.get(meter.period, False)
        period = last.attributes.get("period")          # a cost sensor says which period its sum was of
        if same and period is not None:
            same = period == now.strftime({"day": "%Y-%m-%d", "month": "%Y-%m"}.get(meter.period, "%Y"))
        return same

    def _take_held(self, last) -> None:
        if last is None or last.state in ("unknown", "unavailable", ""):
            return
        if self._same_period(last):
            self._held = last

    def _holding(self) -> bool:
        return self._price.waiting

    def _held_value(self):
        try:
            return float(self._held.state) if self._held is not None else None
        except ValueError:
            return None

    def _held_attributes(self) -> dict:
        if self._held is None:
            return {}
        return {k: v for k, v in self._held.attributes.items() if k not in _STANDARD_ATTRIBUTES}

    def _not_below_held(self, value):
        """The value to write: the first one after the start is not below what the sum said before the restart."""
        held = self._held_value()
        if held is None or not self._price.floors or not self._same_period(self._held):
            return value
        if getattr(self, "_meter", None) is None:           # a window: only a 0 (or nothing) where there was something
            return held if (value is None or value == 0) and held > 0 else value
        return held if value is None or value < held else value


class CostSensor(_PriceEntity, _Held, SensorEntity):
    """Cost since the start of the day or the month; survives restarts."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _unrecorded_attributes = frozenset({"energy_kwh", "energy_cost", "meter_kwh"})   # change with every reading
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator, entry, price, info, meter: CostMeter, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:cash-register")
        self._meter = meter

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self._take_held(last)
        if last is not None:     # once per start: the sum so far, and the meter reading it was made at
            a = last.attributes
            # meter_since is where the running sum began; `since` may be the quarters' (older versions: the same)
            self._meter.restore(a.get("period"), a.get("energy_cost"), a.get("energy_kwh"), a.get("meter_kwh"),
                                a.get("meter_since") or a.get("since"), a.get("currency"))
            self._price.update()

    def _fees_since(self, since: str | None) -> float:
        now, pricing = dt_util.now(), self._price.pricing
        if self._meter.period == "month":
            return pricing.fees_so_far(now)
        if self._meter.period == "year":
            # whole months since the adding up began this year, and this month so far
            first = int((since or now.date().isoformat())[5:7]) if (since or "")[:4] == str(now.year) else now.month
            return round(pricing.fees_month * max(0, now.month - first) + pricing.fees_so_far(now), 4)
        return 0.0

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.currency

    @property
    def native_value(self):
        if self._holding():
            return self._held_value()
        t = self._price.totals(self._meter.period)
        return self._not_below_held(None if t is None else round(t.cost + self._fees_since(t.since), 4))

    @property
    def last_reset(self):
        return self._meter.start(dt_util.now())

    @property
    def extra_state_attributes(self):
        if self._holding():
            return self._held_attributes()
        t = self._price.totals(self._meter.period)
        since = t.since if t else self._meter.since
        attrs = {"period": self._meter.key, "energy_kwh": round(self._meter.energy, 3),
                 "energy_cost": round(self._meter.cost, 4), "meter_kwh": self._meter.last_kwh,
                 "since": since, "meter_since": self._meter.since, "currency": self._meter.currency}
        if self._meter.period in ("month", "year"):
            attrs["fixed_fees"] = self._fees_since(since)
            attrs["partial"] = t.partial if t else _partial(self._meter)
            attrs["missing_hours"] = bool(t and t.missing)
        if t:
            attrs["source"], attrs["complete"] = t.source, t.complete
        return attrs


def _partial(meter) -> bool:
    """The month or the year is not whole: the adding up began after its first day (the card then says "Counting from 7 Dec")."""
    if not meter.since or meter.key is None:
        return False
    return meter.since > meter.start(dt_util.now()).date().isoformat()


class EnergySensor(_PriceEntity, _Held, SensorEntity):
    """Electricity used since the start of the day, the month or the year (the same sum the cost is made from)."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, entry, price, info, meter: CostMeter, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:lightning-bolt")
        self._meter = meter

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._take_held(await self.async_get_last_state())

    @property
    def native_value(self):
        if self._holding():
            return self._held_value()
        t = self._price.totals(self._meter.period)
        return self._not_below_held(None if t is None else round(t.kwh, 3))

    @property
    def last_reset(self):
        return self._meter.start(dt_util.now())

    @property
    def extra_state_attributes(self):
        if self._holding():
            return self._held_attributes()
        t = self._price.totals(self._meter.period)
        attrs = {"since": t.since if t else self._meter.since}
        if self._meter.period in ("month", "year"):
            attrs["partial"] = t.partial if t else _partial(self._meter)
            attrs["missing_hours"] = bool(t and t.missing)
        return attrs


class RollingSensor(_PriceEntity, _Held, SensorEntity):
    """Cost or energy over the last 24 hours or 7 days. `partial` is true until there is history for all of it."""

    _attr_state_class = SensorStateClass.TOTAL
    _unrecorded_attributes = frozenset({"hours", "meter_kwh", "began"})

    def __init__(self, coordinator, entry, price, info, hours: int, cost: bool, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:cash-clock" if cost else "mdi:lightning-bolt")
        self._hours, self._cost = hours, cost
        self._attr_device_class = SensorDeviceClass.MONETARY if cost else SensorDeviceClass.ENERGY
        self._attr_suggested_display_precision = 2 if cost else 1
        self._keeps = key == "cost_7d"            # one sensor keeps the hours over a restart

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self._take_held(last)
        if not self._keeps:
            return
        if last is not None and not self._price.rolling.hours:
            a = last.attributes
            self._price.rolling.restore(a.get("hours"), a.get("meter_kwh"), a.get("began"), a.get("currency"))
            self._price.update()
        self.hass.async_create_task(self._async_seed())

    async def _async_seed(self) -> None:
        """Fill the hours before we began from the recorder: energy per hour times the price of that hour."""
        from functools import partial
        from homeassistant.helpers import entity_registry as er
        roll, now = self._price.rolling, dt_util.utcnow()
        if "recorder" not in self.hass.config.components or (roll.began and roll.began <= now.timestamp() - 167 * 3600):
            return
        reg = er.async_get(self.hass)
        energy = reg.async_get_entity_id("sensor", DOMAIN, f"{self._entry.entry_id}_ic")
        price = reg.async_get_entity_id("sensor", DOMAIN, f"{self._entry.entry_id}_price_total")
        if not energy or not price:
            return
        try:
            from datetime import timedelta
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period
            since = now - timedelta(days=7, hours=1)
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, {energy, price}, "hour", None, {"change", "mean"}))
        except Exception as err:  # noqa: BLE001 - history is a bonus; the sums still count from now
            _LOGGER.debug("No history for the last days: %s", err)
            return
        prices = {float(r["start"]): float(r["mean"]) for r in (got or {}).get(price, []) if r.get("mean") is not None}
        rows = [(float(r["start"]), float(r["change"]), prices.get(float(r["start"])))
                for r in (got or {}).get(energy, []) if r.get("change") is not None]
        if roll.seed(rows):
            self.async_write_ha_state()

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.currency if self._cost else "kWh"

    @property
    def native_value(self):
        if self._holding():
            return self._held_value()
        kwh, cost, _partial_, _known = self._price.window(self._hours)
        return self._not_below_held(round(cost, 4) if self._cost else round(kwh, 3))

    @property
    def extra_state_attributes(self):
        if self._holding():
            return self._held_attributes()
        roll = self._price.rolling
        _kwh, _cost, partial, known = self._price.window(self._hours)
        if self._cost and not known:
            partial = True          # hours without a recorded price or in another currency
        attrs = {"partial": partial}
        if self._keeps:
            attrs.update({"hours": roll.dump(), "meter_kwh": roll.last_kwh, "began": roll.began, "currency": roll.currency})
        return attrs


class CheapestPeriodSensor(_PriceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "cheapest_period_start", "Cheapest Period Start",
                         "mdi:clock-star-four-points-outline")

    def _best(self):
        return cheapest_period(self._price.slots(), dt_util.now(), self._price.pricing.cheap_hours)

    @property
    def native_value(self):
        best = self._best()
        return best[0] if best else None

    @property
    def extra_state_attributes(self):
        best = self._best()
        return {"hours": self._price.pricing.cheap_hours, "average_price": best[1] if best else None}


class CheapNowBinarySensor(_PriceEntity, BinarySensorEntity):
    """On during the cheapest hours of the day, by the total price."""

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "cheap_now", "Cheap Electricity Now", "mdi:piggy-bank-outline")

    @property
    def is_on(self) -> bool | None:
        return cheap_now(self._price.slots(), dt_util.now(), self._price.pricing.cheap_hours)

    @property
    def extra_state_attributes(self):
        return {"hours": self._price.pricing.cheap_hours}
