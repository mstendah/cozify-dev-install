"""A Cozify HAN entry (kind "han"): the meter readings, the price and the cost, read over the local network.

One entry is one HAN. The HAN is identified by the uuid in its own /han answer (identity.py); readings
come from polling and, on firmware that has it, the live stream (stream.py) through one coordinator
(coordinator.py). Every HAN learns appliances from its readings (../energy/learning.py), on by default: the
learning's entities are on the HAN's device, and its options are among the entry's.
"""
from __future__ import annotations

import ipaddress
import re

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback

from ..const import HOME_ID
from ..takeover import async_take_over
from .alarm_entities import AlarmRuntime
from .const import DOMAIN
from .coordinator import HanConfigEntry, async_setup_han
from .dashboard import async_setup_dashboard

from ..energy.learning import PLATFORMS as LEARNING_PLATFORMS

# the HAN's own platforms first, then the ones only its appliance learning has
PLATFORMS = list(dict.fromkeys(["sensor", "binary_sensor", "select", "number", "switch", *LEARNING_PLATFORMS]))


async def async_setup_entry(hass: HomeAssistant, entry: HanConfigEntry) -> bool:
    from ..energy.takeover import async_adopt_hub_reader, hub_readers

    readers = hub_readers(hass)
    # the registry entries of an imported Cozify HAN move here before anything creates entities
    await async_take_over(hass, entry)
    # ... and what a Cozify HAN 1.1 learned, before anything opens the learning's database
    from ..energy.takeover import async_take_over as async_take_over_learning
    await async_take_over_learning(hass, entry)
    # ... and what a release candidate's appliance learning entry learned for this HAN
    from ..energy.takeover import async_adopt_all
    await async_adopt_all(hass, entry)
    # Read the HAN first: if it does not answer, Home Assistant retries the setup later
    entry.runtime_data = await async_setup_han(hass, entry)
    # the home the teaching is shared under: the HAN's uuid as it is now, kept if the entry is moved to another HAN
    if not entry.data.get(HOME_ID) and entry.unique_id:
        hass.config_entries.async_update_entry(entry, data={**entry.data, HOME_ID: entry.unique_id})
    # The alarms read every update of the meter; their entities are on the binary sensor and number platforms
    entry.runtime_data.alarms = AlarmRuntime(hass, entry, entry.runtime_data.coordinator)
    await entry.runtime_data.alarms.async_start()
    _retitle(hass, entry)
    # what a hub learned of this HAN before it was added directly (the HAN is known now: its uuid and serial)
    await async_adopt_hub_reader(hass, entry, readers)
    entry.runtime_data.options = dict(entry.options)    # settings that came along are not a change to reload for
    # Reloads only when the options change (compared with the options the entry was loaded with)
    entry.async_on_unload(entry.add_update_listener(update_listener))

    from . import names
    await hass.async_add_executor_job(names.load)
    from .report import async_setup_report
    async_setup_report(hass)    # report a problem: the mail and file are prepared here, sent by the user

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _sync_serial(hass, entry)
    await async_setup_dashboard(hass)
    # appliance learning, after the HAN's own entities exist (it finds the meter by them)
    from ..energy.learning import async_start_all, han_learning
    await async_start_all(hass, entry, [han_learning(entry)])
    from .quarters_api import async_register_services
    async_register_services(hass)       # import_cost_history and the bars of the Cost page
    from ..dashboard_hint import async_check
    await async_check(hass, "han")
    return True


@callback
def _sync_serial(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The device gets the HAN's serial number as soon as it is known. The serial is read once when the entry is set
    up; when that read failed it comes with a later status, and the device (made without it) is updated then."""
    from homeassistant.helpers import device_registry as dr

    han = entry.runtime_data
    coordinator = han.coordinator

    def _check() -> None:
        serial = ((coordinator.data or {}).get("status") or {}).get("serial") or han.device_info.get("serial")
        if not serial or not han.device_identifiers:
            return
        registry = dr.async_get(hass)
        identifiers = set(han.device_identifiers)
        if hasattr(registry, "async_get_devices"):      # newer Home Assistant: identifiers are unique per config entry only
            device = next(iter(registry.async_get_devices(identifiers=identifiers, config_entry_id=entry.entry_id)), None)
        else:
            device = registry.async_get_device(identifiers=identifiers)
        if device is not None and not device.serial_number:
            registry.async_update_device(device.id, serial_number=str(serial))

    _check()
    entry.async_on_unload(coordinator.async_add_listener(_check))


OLD_TITLE = re.compile(r"Cozify HAN \((?P<host>[^()\s]+)\)")


def _is_address(host: str, current: str | None) -> bool:
    if host == current or host.lower().endswith(".local"):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


@callback
def _retitle(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """An entry made before the HAN was named for itself kept the old default title, "Cozify HAN (<address>)":
    it takes the HAN's name once, as its device has. A title of the user's own is left alone."""
    from .config_flow import han_title

    match = OLD_TITLE.fullmatch(entry.title or "")
    han = entry.runtime_data
    info = han.device_info or (han.coordinator.data or {}).get("status") or {}
    if match and info.get("serial") and _is_address(match["host"], entry.data.get(CONF_HOST)):
        hass.config_entries.async_update_entry(entry, title=han_title(info))


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changed options. Other entry updates (a unique id set at start, the end of a take-over) must
    not restart it."""
    han = getattr(entry, "runtime_data", None)
    if han is not None and han.options == dict(entry.options):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """The platforms first; the alarms and the appliance learning stop after that."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and getattr(entry, "runtime_data", None) is not None and entry.runtime_data.alarms is not None:
        await entry.runtime_data.alarms.async_stop()      # the platforms first, then what feeds them
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """A HAN gone: the main meter may now be another one."""
    from ..dashboard_hint import async_forget
    from ..energy.learning import async_check_roles
    store = (hass.data.get(DOMAIN) or {}).get("quarter_store")
    if store is not None:       # its quarter-hour costs go with it
        await hass.async_add_executor_job(store.delete_meter, entry.entry_id)
    async_check_roles(hass)
    async_forget(hass, "han", entry.entry_id)
