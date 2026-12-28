"""One entity per appliance: named by the user, measured by a device or recognised often.

binary_sensor.cozify_energy_<name> is on while the appliance runs. Loads that
pulse (a sauna or a heater switching every minute) stay on between pulses for
HOLD_S. Attributes: power of the latest cycle, its start and end, energy today.
"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import NAME
from .entity import EnergyEntity
from .naming import TYPES, guess_type, runtime_of

# The learning writes the states itself, so updates need no limit
PARALLEL_UPDATES = 0

ICONS = {
    "heating": "mdi:fire",
    "sauna": "mdi:fire",
    "kitchen": "mdi:stove",
    "laundry": "mdi:washing-machine",
    "cooling": "mdi:fridge",
    "water": "mdi:water-boiler",
    "ev": "mdi:car-electric",
}
# The kind of appliance has an icon of its own; without one, the group's
TYPE_ICONS = {
    "dishwasher": "mdi:dishwasher", "oven": "mdi:stove", "hob": "mdi:pot-steam", "microwave_oven": "mdi:microwave",
    "coffee_machine": "mdi:coffee-maker", "kettle": "mdi:kettle", "toaster": "mdi:toaster",
    "washing_machine": "mdi:washing-machine", "tumble_dryer": "mdi:tumble-dryer", "freezer": "mdi:snowflake",
    "air_heat_pump": "mdi:heat-pump", "electric_heater": "mdi:radiator", "floor_heating": "mdi:heating-coil",
    "tv": "mdi:television", "computer": "mdi:desktop-classic", "vacuum_cleaner": "mdi:vacuum",
}


async def async_setup_entry(hass, entry, async_add_entities):
    rt = runtime_of(entry)
    if rt is None:
        return
    added: set[str] = set()

    def add_new() -> None:
        added.intersection_update(rt.appliances())          # a name that left and comes back gets its entity again
        new = [n for n in rt.appliances() if n not in added]
        if not new:
            return
        added.update(new)
        async_add_entities(ApplianceSensor(entry, rt, name) for name in new)

    rt.on_new_appliance = add_new
    add_new()


class ApplianceSensor(EnergyEntity, BinarySensorEntity):
    """A named appliance: on while it runs."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    # these change with every reading; keep them out of the recorder
    _unrecorded_attributes = frozenset({"power_w", "last_power_w", "energy_today_kwh", "energy_week_kwh",
                                        "energy_month_kwh", "cost_today", "cost_week", "cost_month", "runs_today", "last_run_kwh", "standby_w"})

    def __init__(self, entry, runtime, name: str) -> None:
        slug = slugify(name)
        super().__init__(entry, runtime, f"appliance_{slug}")
        self._attr_translation_key = None
        self._name = name
        self._attr_name = name          # the user's own name (or the measured device's), not a translation
        # binary_sensor.cozify_han_<name> on a Cozify HAN, binary_sensor.cozify_energy_<name> for other sensors
        self.entity_id = f"binary_sensor.{slugify(getattr(entry, 'object_prefix', None) or NAME)}_{slug}"

    @property
    def icon(self) -> str:
        chosen = (self._rt.appliances().get(self._name) or "").lower()
        kind = guess_type(self._name)
        if kind in TYPE_ICONS and chosen in ("", "other", TYPES[kind]):      # a group the user chose instead decides
            return TYPE_ICONS[kind]
        return ICONS.get(self._rt.category_of(self._name), "mdi:power-plug")

    @property
    def available(self) -> bool:
        return super().available and self._name in self._rt.appliances()

    @property
    def is_on(self) -> bool:
        return self._rt.running(self._name)

    @property
    def extra_state_attributes(self):
        last = self._rt.seen.get(self._name) or {}
        ts = lambda v: dt_util.utc_from_timestamp(v).isoformat() if v else None  # noqa: E731
        run = self._rt.run_of(self._name)
        return {
            "category": self._rt.category_of(self._name),
            "standby_w": self._rt.standby_w(self._name),
            "last_power_w": last.get("power_w"),
            "last_start": ts(last.get("start")),
            "last_end": ts(last.get("end")),
            "energy_today_kwh": self._rt.energy_kwh(self._name),
            "energy_week_kwh": self._rt.period_kwh("week", self._name),
            "energy_month_kwh": self._rt.period_kwh("month", self._name),
            "cost_today": self._rt.cost_of(self._name),
            "cost_week": self._rt.period_cost("week", self._name),      # None unless the price is known for every day
            "cost_month": self._rt.period_cost("month", self._name),
            "appliance": self._name,
            "source": self._rt.source(self._name),
            "runs_today": run.get("count", 0),
            "last_run_start": ts(run.get("start")),
            "last_run_end": ts(run.get("end")),
            "last_run_kwh": round(run.get("wh", 0.0) / 1000.0, 2),
            "power_w": self._rt.power_now(self._name),
            "currency": self._rt.currency() if self._rt.currency else None,
        }
