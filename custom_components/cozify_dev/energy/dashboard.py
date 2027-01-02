"""A ready-made dashboard: a strategy served by the integration itself.

The JavaScript strategy (frontend/cozify-energy-strategy.js) is loaded on every
page, so "Cozify Energy" is offered in the new dashboard dialog under Community
dashboards. It can also be used with `strategy: {type: custom:cozify-dev-energy}`.

The strategy asks this websocket command which entities belong to which entry,
so it works whatever the entities have been renamed to.
"""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from ..web import async_serve
from . import appliance_list
from .const import DOMAIN, SOURCE
from .ai import AI_ASK, AI_CHAT, AI_ENTITY, AI_QUICK, model_hints
from .ai_decide import AI_DECIDE
from .household import HAVE, HEATING, HEATINGS, KINDS
from .household import answered as household_answered
from .naming import runtime_of
from .report import PROBLEM_REPORT

JS_FILE = "cozify-energy-strategy.js"
WS_TYPE = f"{DOMAIN}/energy_dashboard"
WS_SAVE = f"{DOMAIN}/energy_settings_save"
WS_CHAT = f"{DOMAIN}/energy_chat"
WS_MEMORY = f"{DOMAIN}/energy_memory"
WS_AI_HOME = f"{DOMAIN}/energy_ai_home"
WS_TELL = f"{DOMAIN}/energy_tell"
WS_REPORT = f"{DOMAIN}/energy_report"
WS_DAYONE = f"{DOMAIN}/energy_dayone"
WS_TEACHINGS = f"{DOMAIN}/energy_teachings"
WS_MANAGE = f"{DOMAIN}/energy_manage"
WS_SHARE = f"{DOMAIN}/energy_share"
WS_TURNON = f"{DOMAIN}/energy_turnon"
WS_BOOST = f"{DOMAIN}/energy_boosttest"
WS_EUROS = f"{DOMAIN}/energy_euros"
WS_PAIRING = f"{DOMAIN}/energy_pairing"
_DONE = f"{DOMAIN}_energy_dashboard_ready"


async def async_setup_dashboard(hass: HomeAssistant) -> None:
    """Serve the strategy and register the websocket command, once."""
    if hass.data.get(_DONE):
        return
    hass.data[_DONE] = True
    websocket_api.async_register_command(hass, ws_dashboard)
    websocket_api.async_register_command(hass, ws_save)
    websocket_api.async_register_command(hass, ws_chat)
    websocket_api.async_register_command(hass, ws_memory)
    websocket_api.async_register_command(hass, ws_ai_home)
    websocket_api.async_register_command(hass, ws_tell)
    websocket_api.async_register_command(hass, ws_report)
    websocket_api.async_register_command(hass, ws_dayone)
    websocket_api.async_register_command(hass, ws_teachings)
    websocket_api.async_register_command(hass, ws_manage)
    websocket_api.async_register_command(hass, ws_share)
    websocket_api.async_register_command(hass, ws_turnon)
    websocket_api.async_register_command(hass, ws_boost)
    websocket_api.async_register_command(hass, ws_euros)
    websocket_api.async_register_command(hass, ws_pairing)
    await hass.async_add_executor_job(_seed_names)      # read the file off the event loop
    await hass.async_add_executor_job(model_hints)      # (the model families of the suggestion in Settings are read once)
    await async_serve(hass, JS_FILE)


def _seed_names() -> list[dict]:
    """The starter library's appliance names in every language, so the dashboard can show its own."""
    global _SEED
    if _SEED is None:
        import json
        data = json.loads((Path(__file__).parent / "nilm" / "library" / "seed.json").read_text(encoding="utf-8"))
        _SEED = [s["names"] for s in data["signatures"] if s.get("names")]
    return _SEED


_SEED: list[dict] | None = None


def household_of(options) -> dict:
    """The answers of the household questions as the dashboard's settings card shows them."""
    return {"heating": options.get(HEATING), "have": list(options.get(HAVE) or []),
            "models": appliance_list.models(options)}


_HOUSEHOLD = vol.Schema({
    vol.Optional("heating"): vol.Any(None, vol.In(HEATINGS)),
    vol.Optional("have", default=list): [vol.In(KINDS)],
    vol.Optional("models", default=dict): {vol.In(KINDS): vol.All(str, vol.Length(max=500))},
}, extra=vol.REMOVE_EXTRA)


def household_changes(values: dict, options: dict) -> dict:
    """The household answers as options, checked the same way as the Configure steps: only the known heating
    kinds and appliances, a model only for what the home has, none of it longer than a model name."""
    clean = _HOUSEHOLD(values)
    have = list(dict.fromkeys(clean["have"]))
    models = {k: v.strip() for k, v in clean["models"].items() if k in have and v.strip()}
    return {HEATING: clean.get("heating"), HAVE: have,
            appliance_list.APPLIANCES: appliance_list.with_household(options, have, models)}


def ai_of(options, home: str = "off") -> dict:
    """The AI Assistant's settings as the dashboard's Settings tab shows them (it is on while a service is picked)."""
    return {"entity": options.get(AI_ENTITY) or "", "decide": bool(options.get(AI_DECIDE)), "ask": bool(options.get(AI_ASK)),
            "home": home, "chat": options.get(AI_CHAT) or "", "quick": options.get(AI_QUICK) or "",
            "models": model_hints()}


_AI = vol.Schema({
    vol.Optional("entity", default=""): vol.All(str, vol.Length(max=255)),
    vol.Optional("decide", default=False): bool,
    vol.Optional("ask", default=False): bool,
    vol.Optional("home"): vol.Any(None, bool),        # the answer to looking at the home; left out = unchanged
    vol.Optional("chat", default=""): vol.All(str, vol.Length(max=255)),
    vol.Optional("quick", default=""): vol.All(str, vol.Length(max=255)),
}, extra=vol.REMOVE_EXTRA)


def _ai_task(hass: HomeAssistant, entity: str) -> str:
    """An AI Task entity of Home Assistant (or empty): anything else is refused."""
    entity = entity.strip()
    if entity and (not entity.startswith("ai_task.") or (hass.states.get(entity) is None and er.async_get(hass).async_get(entity) is None)):
        raise vol.Invalid("Not an AI Task entity of Home Assistant")
    return entity


def ai_changes(hass: HomeAssistant, values: dict) -> dict:
    """The AI Assistant settings as options, checked as Configure checks them: the service must be an AI Task
    entity of Home Assistant, and with no service everything is off (a cleared service is off). The AI Tasks for the
    chat and for quick jobs are optional: empty means the main one, and they go with it when it is cleared."""
    clean = _AI(values)
    entity = _ai_task(hass, clean["entity"])
    if not entity:
        return {AI_ENTITY: "", AI_DECIDE: False, AI_ASK: False, AI_CHAT: "", AI_QUICK: ""}
    chat, quick = _ai_task(hass, clean["chat"]), _ai_task(hass, clean["quick"])
    return {AI_ENTITY: entity, AI_DECIDE: clean["decide"], AI_ASK: clean["ask"],
            AI_CHAT: "" if chat == entity else chat, AI_QUICK: "" if quick == entity else quick}


def meters(hass: HomeAssistant) -> list[dict]:
    """Each learning meter (learning.py; the main meter first) and its entities, keyed by what they are rather
    than their names."""
    from .learning import registered

    reg = er.async_get(hass)
    out = []
    for entry in registered(hass):
        prefix = f"{entry.entry_id}_"
        ents: dict[str, str] = {}
        appliances: list[str] = []
        for e in er.async_entries_for_config_entry(reg, entry.host_id):
            if e.disabled_by is not None or not (e.unique_id or "").startswith(prefix):
                continue
            key = e.unique_id[len(prefix):]
            if not key.startswith(("nilm_", "appliance_")):
                continue        # the meter's own entities (a Cozify HAN's are on the same entry)
            if key.startswith("appliance_"):
                state = hass.states.get(e.entity_id)
                if state is None or state.state != "unavailable":    # an appliance that is no longer found
                    appliances.append(e.entity_id)
            else:
                ents[key] = e.entity_id
        options = entry.options
        data = getattr(entry, "runtime_data", None)
        meter = getattr(data, "meter", None)
        if not entry.enabled or meter is None or not entry.shown:
            continue        # learning off: nothing to show (its switch turns it on); hidden by the user
        out.append({
            "entry_id": entry.entry_id,
            "title": entry.title,
            "source": entry.data.get(SOURCE),
            "loaded": entry.state is ConfigEntryState.LOADED,
            "learning": runtime_of(entry) is not None,
            "tell": runtime_of(entry) is not None,       # the Tell panel on Teach (needs the learning)
            "role": getattr(data, "role", None),
            "test": bool(options.get("test_device")),
            "report": PROBLEM_REPORT,
            "setup": bool(options.get("setup_done") or options.get("test_device") or household_answered(options)),
            "household": household_of(options),
            "ai": ai_of(options, getattr(runtime_of(entry), "ai_home_state", "off")),
            "choices": {"heating": HEATINGS, "kinds": KINDS},
            # the house meter's own sensors, for the charts: total power (or the phases) and the price
            "meter": {"power": list(meter.power) if meter else [], "total": meter.total if meter else None,
                      "price": meter.price if meter else None,
                      "price_limits": meter.price_slots if meter else None,      # the HAN's total price: its attributes hold the low and high limit
                      # only a Cozify HAN knows its main fuse (A) and the cost of today; null when there is no such data
                      "fuse": meter.fuse if meter else None, "cost_today": meter.cost_today if meter else None},
            "entities": ents,
            "appliances": sorted(appliances),
            "seed_names": _seed_names(),
        })
    return out


def hidden_meters(hass: HomeAssistant) -> list[dict]:
    """The meters the dashboard does not show (learning off, or hidden by the user) with their two switches, so the
    Settings tab can always bring them back."""
    from .learning import registered

    reg = er.async_get(hass)
    out = []
    for entry in registered(hass):
        data = getattr(entry, "runtime_data", None)
        if entry.enabled and getattr(data, "meter", None) is not None and entry.shown:
            continue
        prefix = f"{entry.entry_id}_"
        ents = {e.unique_id[len(prefix):]: e.entity_id
                for e in er.async_entries_for_config_entry(reg, entry.host_id)
                if e.disabled_by is None and (e.unique_id or "").startswith(prefix)
                and e.unique_id[len(prefix):] in ("nilm_learning", "nilm_show_in_dashboard")}
        if ents:
            out.append({"entry_id": entry.entry_id, "title": entry.title, "entities": ents})
    return out


@callback
@websocket_api.websocket_command({vol.Required("type"): WS_TYPE})
def ws_dashboard(hass, connection, msg) -> None:
    connection.send_result(msg["id"], {"meters": meters(hass), "hidden": hidden_meters(hass)})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_SAVE,
    vol.Required("entry_id"): str,
    vol.Required("section"): vol.In(["household", "ai"]),
    vol.Required("values"): dict,
})
@websocket_api.async_response
async def ws_save(hass, connection, msg) -> None:
    """Save one group of settings from the dashboard's Settings tab: what Configure saves, by the same rules.
    The entry reloads as it does after Configure."""
    from .learning import get

    learning = get(hass, msg["entry_id"])
    if learning is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        changes = ai_changes(hass, msg["values"]) if msg["section"] == "ai" else household_changes(msg["values"], learning.options)
    except vol.Invalid as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    rt = getattr(learning, "nilm", None)
    if msg["section"] == "ai" and rt is not None and changes.get(AI_ASK):
        said = msg["values"].get("home")
        turned_on = not learning.options.get(AI_ASK)
        if isinstance(said, bool) or turned_on:        # someone who switches the chat on says Yes by doing so
            await rt.async_set_home_consent(said if isinstance(said, bool) else True, changes.get(AI_CHAT) or changes[AI_ENTITY])
    hass.config_entries.async_update_entry(learning.host, options=learning.host_options(changes))
    connection.send_result(msg["id"], {"saved": True})


def _runtime_for(hass, entry_id: str):
    from .learning import get

    learning = get(hass, entry_id)
    return getattr(learning, "nilm", None) if learning else None


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_CHAT,
    vol.Required("entry_id"): str,
    vol.Required("ids"): [int],
    vol.Optional("group", default=False): bool,
})
@callback
def ws_chat(hass, connection, msg) -> None:
    """The whole conversation of one question (the state attribute only carries the last turns)."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    from .chat import Chats

    found = rt.chats.find(msg["ids"], msg["group"])
    connection.send_result(msg["id"], {"summary": (found or {}).get("summary", ""), "turns": Chats.full(found),
                                       "ruled_out": list((found or {}).get("rejected") or [])})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_MEMORY,
    vol.Required("entry_id"): str,
    vol.Optional("action", default="list"): vol.In(["list", "delete", "edit"]),
    vol.Optional("fact_id"): str,            # not "id": that is the websocket message's own number
    vol.Optional("text"): vol.All(str, vol.Length(max=400)),
})
@websocket_api.async_response
async def ws_memory(hass, connection, msg) -> None:
    """What the home knows (the facts told to the chat): listed, changed or deleted from the Settings tab."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    changed = False
    if msg["action"] == "delete" and msg.get("fact_id"):
        changed = rt.memory.remove(msg["fact_id"])
    elif msg["action"] == "edit" and msg.get("fact_id") and msg.get("text"):
        changed = rt.memory.edit(msg["fact_id"], msg["text"])
    if changed:
        await rt._save_memory()
    connection.send_result(msg["id"], {"facts": rt.memory.facts, "changed": changed})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_AI_HOME,
    vol.Required("entry_id"): str,
    vol.Required("answer"): bool,
})
@websocket_api.async_response
async def ws_ai_home(hass, connection, msg) -> None:
    """The Yes or No to "may I also look at when someone was home and what else ran at the same time?"."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None or not rt.ai_ask_on:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No AI chat to answer for")
        return
    await rt.async_set_home_consent(msg["answer"])
    connection.send_result(msg["id"], {"home": rt.ai_home_state})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_TELL,
    vol.Required("entry_id"): str,
    vol.Optional("op", default="state"): vol.In(["state", "submit", "undo"]),
    vol.Optional("name"): vol.All(str, vol.Length(max=60)),
    vol.Optional("brand"): vol.All(str, vol.Length(max=60)),
    vol.Optional("model"): vol.All(str, vol.Length(max=60)),
    vol.Optional("text"): vol.All(str, vol.Length(max=400)),
    vol.Optional("when"): vol.In(["now", "used", "earlier", "add"]),
    vol.Optional("load"): vol.Any(None, str),
    vol.Optional("time"): vol.Any(None, vol.Coerce(float)),
    vol.Optional("events"): [int],
    vol.Optional("unseen"): bool,
    vol.Optional("statement"): int,
})
@websocket_api.async_response
async def ws_tell(hass, connection, msg) -> None:
    """The Tell panel on Teach: what is on now and what was said (state), a statement about an appliance (submit), or
    taking one back (undo). Nothing technical is asked; the appliance is saved without reloading the entry."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        if msg["op"] == "submit":
            data = {k: msg[k] for k in ("name", "brand", "model", "text", "when", "load", "time", "events", "unseen") if k in msg}
            result = await rt.async_tell_appliance(data)
        elif msg["op"] == "undo" and "statement" in msg:
            result = await rt.async_tell_undo(msg["statement"])
        else:
            result = rt.tell_state()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_REPORT,
    vol.Required("entry_id"): str,
    vol.Optional("area", default="other"): vol.In(["appliances", "values", "price", "meter", "dashboard", "other"]),
    vol.Required("own"): vol.All(str, vol.Length(max=1500)),
    vol.Optional("draft", default=""): vol.All(str, vol.Length(max=1200)),
    vol.Optional("names", default=False): bool,
})
@websocket_api.async_response
async def ws_report(hass, connection, msg) -> None:
    """A problem report from the chat: the user's own words as they wrote them, then the AI's draft labelled as written by
    the AI, both as the user edited them. The same report as Configure > Report a problem (docs/PROBLEM_REPORT_STANDARD.md):
    plain text, a mail link under 6000 characters and a report file; nothing is sent by the integration."""
    from .learning import get
    from .report import async_build, compose_text

    learning = get(hass, msg["entry_id"])
    if learning is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    built = await async_build(hass, learning, msg["area"], "day", compose_text(msg["own"], msg["draft"]), msg["names"])
    connection.send_result(msg["id"], {k: built[k] for k in ("subject", "body", "mailto", "file_url", "fits")})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_DAYONE,
    vol.Required("entry_id"): str,
    vol.Optional("op", default="state"): vol.In(["state", "refresh", "always_on_set", "sensor_link"]),
    vol.Optional("sensor"): vol.All(str, vol.Length(max=120)),
    vol.Optional("appliance"): vol.Any(None, vol.All(str, vol.Length(max=60))),
    vol.Optional("key"): vol.All(str, vol.Length(max=80)),
    vol.Optional("answer"): vol.In(["confirmed", "removed", "proposed"]),
    vol.Optional("watts"): vol.Any(None, vol.Coerce(float)),
    vol.Optional("name"): vol.All(str, vol.Length(max=40)),
    vol.Optional("own"): bool,
    vol.Optional("keys"): vol.All([vol.All(str, vol.Length(max=80))], vol.Length(max=60)),
})
@websocket_api.async_response
async def ws_dayone(hass, connection, msg) -> None:
    """The day-one card and the always-on list: what is already known about the home (state, refresh), and the owner's
    answers about what is always on (confirm, correct, remove or add). No questions are needed to see the picture."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        if msg["op"] == "always_on_set" and msg.get("keys"):
            await rt.async_always_on_confirm_many(msg["keys"])
        elif msg["op"] == "always_on_set" and msg.get("key"):
            await rt.async_always_on_set(msg["key"], msg.get("answer"), msg.get("watts"), msg.get("name"), bool(msg.get("own")))
        if msg["op"] == "sensor_link" and msg.get("sensor"):
            await rt.async_link_sensor(msg["sensor"], msg.get("appliance") or None)
        picture = await rt.async_day_one(force=msg["op"] not in ("state", "sensor_link"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], {"picture": picture, "always_on": await rt.async_always_on_view(),
                                       "sensors": rt.sensor_choices(), "sensor_links": rt.sensor_links_view()})


@websocket_api.websocket_command({vol.Required("type"): WS_SHARE, vol.Required("entry_id"): str})
@websocket_api.async_response
async def ws_share(hass, connection, msg) -> None:
    """See exactly what the "share what my home has learned" switch shares: the file as it would be made, what was left
    out and why. Nothing is sent, with the switch on or off."""
    from . import contribute
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    enabled = bool(rt.entry.options.get(contribute.SHARE_LEARNED))
    connection.send_result(msg["id"], await hass.async_add_executor_job(contribute.share_view, rt, enabled))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_TURNON,
    vol.Required("entry_id"): str,
    vol.Optional("op", default="state"): vol.In(["state", "start", "done", "cancel", "save"]),
    vol.Optional("name"): vol.All(str, vol.Length(max=40)),
    vol.Optional("brand"): vol.All(str, vol.Length(max=40)),
    vol.Optional("model"): vol.All(str, vol.Length(max=40)),
    vol.Optional("text"): vol.All(str, vol.Length(max=300)),
})
@websocket_api.async_response
async def ws_turnon(hass, connection, msg) -> None:
    """The guided "turn it on now" teaching on Teach: start with a name, watch the live line, say when it is off, save."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        result = await rt.async_turnon(msg["op"], {k: msg[k] for k in ("name", "brand", "model", "text") if k in msg})
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): WS_BOOST,
    vol.Required("entry_id"): str,
    vol.Optional("op", default="state"): vol.In(["state", "start", "tap", "stop", "cancel"]),
    vol.Optional("key"): vol.All(str, vol.Length(max=80)),
})
@websocket_api.async_response
async def ws_boost(hass, connection, msg) -> None:
    """'Test it' on a suggested small load: start, tap (the owner switched the boost on), stop, and the state to show
    (the test lives in the runtime, so a page reload reads the same test)."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        result = await rt.async_boost(msg["op"], msg.get("key"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): WS_EUROS, vol.Required("entry_id"): str, vol.Optional("refresh", default=False): bool})
@websocket_api.async_response
async def ws_euros(hass, connection, msg) -> None:
    """The week in money: what it cost, what cost most, and what a cheaper time of day would save."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    connection.send_result(msg["id"], await rt.async_euros(force=msg["refresh"]))


@websocket_api.websocket_command({vol.Required("type"): WS_PAIRING, vol.Required("entry_id"): str})
@websocket_api.async_response
async def ws_pairing(hass, connection, msg) -> None:
    """The devices found and what each is used for. Nothing is asked."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    connection.send_result(msg["id"], rt.pairing_view())


@websocket_api.websocket_command({
    vol.Required("type"): WS_MANAGE,
    vol.Required("entry_id"): str,
    vol.Required("op"): vol.In(["preview", "rename", "delete"]),
    vol.Required("name"): str,
    vol.Optional("new"): str,
    vol.Optional("same", default=False): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_manage(hass, connection, msg) -> None:
    """Edit one appliance: what a change affects (preview), save a new name (a name another appliance has asks first whether it is
    the same appliance), or delete it. Rename and delete are lines in the recent teachings and can be undone there."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        if msg["op"] == "rename":
            out = await rt.async_manage_rename(msg["name"], msg.get("new", ""), msg["same"])
        elif msg["op"] == "delete":
            out = await rt.async_manage_delete(msg["name"])
        else:
            out = await rt.async_manage_preview(msg["name"], msg.get("new"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({
    vol.Required("type"): WS_TEACHINGS,
    vol.Required("entry_id"): str,
    vol.Optional("op", default="list"): vol.In(["list", "undo"]),
    vol.Optional("teaching"): vol.Coerce(int),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_teachings(hass, connection, msg) -> None:
    """The recent teachings (when, what, how many events, because of what) and Undo for exactly one of them."""
    rt = _runtime_for(hass, msg["entry_id"])
    if rt is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such meter")
        return
    try:
        if msg["op"] == "undo" and msg.get("teaching") is not None:
            await rt.async_teaching_undo(msg["teaching"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], {"items": await hass.async_add_executor_job(rt.teachings, 10)})
