"""Send what the home learned to the shared library, anonymously, when the owner has switched sharing on.

Off unless all three are true: the switch "Share what my home has learned, anonymously" is on, the relay address
below is set (it is empty until Cozify runs a relay, so no request is ever made today), and the file that would be sent
passes `contribute.validate_contribution`, the same strict check as the preview. The file is exactly what the owner can
read under "See exactly what is shared": type, brand, model, rounded numbers, example counts, the integration version
and a random id made for the export (no home id, no name, no time, no address). Nothing else leaves the home: no token,
no cookie, no account. At most one send a week, and only when the file changed since the last one.
Spec for whoever runs the relay: docs/SHARED_LIBRARY_RELAY.md.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import contribute

_LOGGER = logging.getLogger(__name__)

RELAY_URL = ""                       # https address of the relay; empty = never send (Cozify sets it when its relay exists)
SEND_EVERY_S = 7 * 86400.0
TIMEOUT_S = 20
NOTE = "relay_last"                  # {"hash", "at", "count", "status"}: what was last sent (the hash of the entries, not the file)


def _fingerprint(items: list[dict]) -> str:
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:16]


def enabled(rt, url: str | None = None) -> bool:
    url = RELAY_URL if url is None else url
    return bool(url.startswith("https://") and rt.entry.options.get(contribute.SHARE_LEARNED))


async def async_send(hass: HomeAssistant, rt, url: str | None = None, now: float | None = None) -> dict:
    """{"sent": bool, "why": str, "count": int}. Never raises: a relay that is away must not touch the learning."""
    url = RELAY_URL if url is None else url
    if not enabled(rt, url):
        return {"sent": False, "why": "off", "count": 0}
    now = time.time() if now is None else now
    last = await hass.async_add_executor_job(rt.store.note, NOTE) or {}
    if now - float(last.get("at") or 0) < SEND_EVERY_S:
        return {"sent": False, "why": "too_soon", "count": 0}
    items, _left = await hass.async_add_executor_job(contribute.candidates, rt)
    models = contribute.models_of(rt)
    data = contribute.build(items, models)
    if not (items or models) or contribute.validate_contribution(data) is None:
        return {"sent": False, "why": "nothing", "count": 0}
    fp = _fingerprint([*items, *models])
    if last.get("hash") == fp and last.get("status") == "ok":
        return {"sent": False, "why": "unchanged", "count": len(items)}
    status = "failed"
    try:
        async with async_get_clientsession(hass).post(url, json=data, timeout=TIMEOUT_S, allow_redirects=False,
                                                      headers={"Content-Type": "application/json"}) as resp:
            status = "ok" if 200 <= resp.status < 300 else f"http_{resp.status}"
    except Exception as err:  # noqa: BLE001 - a relay that is away is only logged
        _LOGGER.debug("The shared library relay could not be reached: %s", err)
    await hass.async_add_executor_job(rt.store.set_note, NOTE, {"hash": fp, "at": now, "count": len(items), "status": status})
    return {"sent": status == "ok", "why": status, "count": len(items)}
