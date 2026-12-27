"""The period the dashboard's cost card shows."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity

from .entity import CozifyBaseEntity, stable_ids

# Changes only what the dashboard shows: one at a time (nothing is sent to the HAN)
PARALLEL_UPDATES = 1

# The options, the same in every language (shown translated): the dashboard compares against them,
# and they are the keys the period sensors end with (cost_today, kwh_24h, ...).
COST_PERIODS = ["today", "24h", "7d", "month", "year"]


async def async_setup_entry(hass, entry, async_add_entities):
    han = entry.runtime_data
    async_add_entities(stable_ids("select", [CostPeriodSelect(han.coordinator, entry, han.device_info)]))


class CostPeriodSelect(CozifyBaseEntity, SelectEntity):
    """The period the cost tab of the dashboard shows. Starts on today after every restart, and the dashboard puts it back on today when it is opened."""

    _attr_should_poll = False
    _attr_options = COST_PERIODS
    _attr_icon = "mdi:calendar-clock"
    _attr_translation_key = "cost_period"

    def __init__(self, coordinator, entry, device_info_data) -> None:
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN Cost Period"
        self._attr_unique_id = f"{entry.entry_id}_cost_period"
        self._attr_current_option = COST_PERIODS[0]

    async def async_select_option(self, option: str) -> None:
        if option in COST_PERIODS:
            self._attr_current_option = option
            self.async_write_ha_state()

    def _handle_coordinator_update(self) -> None:
        """The option does not change with the meter readings, but availability does: the HAN stops
        answering or comes back. The chosen option is kept."""
        self.async_write_ha_state()
