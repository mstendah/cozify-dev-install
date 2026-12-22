"""A reminder, once for each kind of Cozify entry, that its ready-made dashboard has not been added yet.

Home Assistant gives an integration no supported way to create a dashboard (the list of dashboards is kept inside
the dashboards integration, which only its own screens may change), so nothing is created here: a notice in
Repairs says where to add it. The notice goes away by itself once a dashboard with that strategy exists, and the
user can also ignore it.
"""
from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# kind of entry -> the strategy of its ready-made dashboard
STRATEGIES = {"han": "custom:cozify-dev-han", "hub": "custom:cozify-dev-hub", "energy": "custom:cozify-dev-energy"}


def issue_id(kind: str) -> str:
    return f"dashboard_{kind}"


async def _dashboard_exists(hass: HomeAssistant, strategy: str) -> bool:
    """Whether some dashboard of the user's already uses this strategy. Anything unreadable counts as no."""
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        data = hass.data.get(LOVELACE_DATA)
        dashboards = list(getattr(data, "dashboards", {}).values())
    except Exception:       # noqa: BLE001  the dashboards integration is not there: nothing to compare with
        return False
    for dash in dashboards:
        try:
            config = await dash.async_load(False)
        except Exception:   # noqa: BLE001  one unreadable dashboard must not hide the others
            continue
        if isinstance(config, dict) and (config.get("strategy") or {}).get("type") == strategy:
            return True
    return False


async def async_check(hass: HomeAssistant, kind: str) -> None:
    """Show the notice while no dashboard of this kind exists, and remove it when one does."""
    try:
        if await _dashboard_exists(hass, STRATEGIES[kind]):
            ir.async_delete_issue(hass, DOMAIN, issue_id(kind))
            return
        ir.async_create_issue(hass, DOMAIN, issue_id(kind), is_fixable=False, is_persistent=False,
                              severity=ir.IssueSeverity.WARNING, translation_key=issue_id(kind))
    except Exception:       # noqa: BLE001  a hint must never stop an entry from loading
        _LOGGER.debug("Could not check for the %s dashboard", kind, exc_info=True)
