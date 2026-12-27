"""The dashboards' JavaScript, served by the integration from its frontend/ folder at /cozify_dev."""
from __future__ import annotations

import hashlib
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

URL_BASE = f"/{DOMAIN}"
FOLDER = Path(__file__).parent / "frontend"
_SERVED = f"{DOMAIN}_frontend"


class FrontendView(HomeAssistantView):
    """The folder's .js files, always revalidated by the browser (and by proxies in front of Home Assistant).

    A dashboard's JavaScript is loaded with the version and hash of the file in its URL, but Home Assistant builds that
    URL once, when it starts. A file replaced on disk by an update (without a restart) would then sit in the browser's
    cache under the old URL for hours. `no-cache` with the file's ETag makes the browser ask every time: an unchanged
    file costs a 304 answer, a changed one is fetched, so a normal reload shows an update."""

    url = f"{URL_BASE}/{{name}}"
    name = f"{DOMAIN}:frontend"
    requires_auth = False
    cors_allowed = False

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        path = FOLDER / name
        # only the folder's own .js files: no sub folders, no other types
        if "/" in name or "\\" in name or path.suffix != ".js" or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "no-cache", "Content-Type": "text/javascript"})


async def async_serve(hass: HomeAssistant, js_file: str) -> None:
    """Serve the folder once and load one strategy file on every page, once."""
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return  # no user interface (tests, or a headless install)
    served: dict = hass.data.setdefault(_SERVED, {"static": False, "files": set()})
    if js_file in served["files"]:
        return
    served["files"].add(js_file)
    from homeassistant.components.frontend import add_extra_js_url

    if not served["static"]:
        served["static"] = True
        hass.http.register_view(FrontendView())
    integration = await async_get_integration(hass, DOMAIN)
    # The version and a hash of the file in the URL make browsers, and caching proxies in front of Home Assistant
    # (which keep .js files for hours), fetch the new file after an update.
    digest = await hass.async_add_executor_job(_file_hash, FOLDER / js_file)
    add_extra_js_url(hass, f"{URL_BASE}/{js_file}?v={integration.version}-{digest}")


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:10]
    except OSError:
        return "0"
