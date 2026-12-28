"""Questions to the user: a repair to answer, and optionally a phone notification with the answers as buttons.

Two kinds of question, with the same answers on every screen:

* "Is this measured device the same as this appliance?" (same, different, not sure), a fixable repair.
* "What was this event?" (the two best guesses and "Something else"), only on the phone.

The phone is off unless the user picks a ``notify.mobile_app_*`` service under Configure (Devices that help).
The notification carries names of appliances the user chose and times, nothing else. At most MAX_PER_HOUR
questions go to the phone in an hour.
"""
from __future__ import annotations

import logging
import time
import uuid
from functools import partial
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir, translation
from homeassistant.util import dt as dt_util, slugify

from .ai import AI_ENTITY
from .ai_decide import AI_DECIDE, async_decide, automatic, lean
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

WEEKLY = "weekly_summary"         # option: the week in money on the same phone, Sundays at six in the evening; off by default
LOAD_ASK = "ask_just_on"            # option: "what just turned on?" on the same phone, for a clearly new load that is on now; off by default
ASK_PHONE = "ask_phone"             # option: the notify service of the phone (mobile_app_...), empty = off
MAX_PER_HOUR = 4
PREFIX = "COZIFY"
ACTION_EVENT = "mobile_app_notification_action"
ANSWERS = ("same", "different", "not_sure")
_STORE = "questions"
SAME_ISSUE = "same_appliance"
DECIDED_ISSUE = "decided_different"   # a quiet notice of what the AI decided, with Undo
TOTAL_WORD = {"en": " in total", "sv": " totalt", "fi": " yhteensä"}      # said after the power of an event on more than one phase
NAME_ISSUE = "name_event"           # only its texts are used (the notification)


def _state(hass: HomeAssistant) -> dict[str, Any]:
    return hass.data.setdefault(DOMAIN, {}).setdefault(_STORE, {"pending": {}, "sent": [], "unsub": None})


def phone_service(options: dict) -> str:
    """The notify service the user chose for questions ("" = none)."""
    name = (options.get(ASK_PHONE) or "").removeprefix("notify.")
    return name if name.startswith("mobile_app_") else ""


async def _texts(hass: HomeAssistant, issue: str) -> dict[str, str]:
    """The texts of a question in the user's language, English where one is missing."""
    out: dict[str, str] = {}
    for language in ("en", hass.config.language):
        got = await translation.async_get_translations(hass, language, "issues", {DOMAIN})
        prefix = f"component.{DOMAIN}.issues.{issue}."
        out.update({k.removeprefix(prefix): v for k, v in got.items() if k.startswith(prefix)})
    return out


QUIET_FROM, QUIET_TO = 22, 7        # no question about an unknown event goes to the phone from 22:00 to 07:00 (it stays in Teach)


def _quiet(hass: HomeAssistant) -> bool:
    """Whether it is night at home: a question about an event that nobody has to answer now waits in Teach instead."""
    hour = dt_util.now().hour
    return hour >= QUIET_FROM or hour < QUIET_TO


def _allowed(hass: HomeAssistant) -> bool:
    sent = _state(hass)["sent"]
    sent[:] = [t for t in sent if time.time() - t < 3600]
    if len(sent) >= MAX_PER_HOUR:
        return False
    sent.append(time.time())
    return True


async def _send(hass: HomeAssistant, service: str, title: str, message: str, tag: str,
                actions: list[dict[str, str]]) -> None:
    try:
        await hass.services.async_call("notify", service, {
            "title": title, "message": message, "data": {"tag": tag, "actions": actions}}, blocking=False)
    except Exception as err:                                       # a phone that is away must not stop the learning
        _LOGGER.debug("The question could not be sent to the phone: %s", err)


def _token(hass: HomeAssistant, question: dict[str, Any]) -> str:
    token = uuid.uuid4().hex[:8]
    pending = _state(hass)["pending"]
    if len(pending) > 50:
        pending.pop(next(iter(pending)))
    pending[token] = question
    return token


@callback
def async_ask_same(hass: HomeAssistant, rt, device: str, appliance: str, when: str, last: str) -> None:
    """A repair with the three answers, and the same on the phone. With an AI Task the numbers go to it first."""
    if rt.entry.options.get(AI_ENTITY):
        hass.async_create_task(_ask_with_ai(hass, rt, device, appliance, when, last))
    else:
        _post_same(hass, rt, device, appliance, when, last)


async def _ask_with_ai(hass: HomeAssistant, rt, device: str, appliance: str, when: str, last: str) -> None:
    facts = rt.same_facts(device, appliance)
    result = await async_decide(hass, rt.quick_entity, facts) if facts else None
    if rt.entry.options.get(AI_DECIDE) and automatic(result):
        await rt.async_answer_same(device, appliance, "different")
        _post_decided(hass, rt, device, appliance, result["reason"])
        return
    _post_same(hass, rt, device, appliance, when, last, lean(result), (result or {}).get("reason", ""))


def _post_same(hass: HomeAssistant, rt, device: str, appliance: str, when: str, last: str,
               first: str = "", note: str = "") -> None:
    entry_id = rt.entry.entry_id
    placeholders = {"device": device, "appliance": appliance, "when": when or "-", "last": last or "-",
                    "note": f" {note}" if note else ""}
    issue_id = f"same_{entry_id}_{slugify(device)}"
    ir.async_create_issue(
        hass, DOMAIN, issue_id, is_fixable=True, severity=ir.IssueSeverity.WARNING,
        translation_key=SAME_ISSUE, translation_placeholders=placeholders,
        data={"entry_id": entry_id, "device": device, "appliance": appliance, **({"first": first} if first else {})})
    if service := phone_service(rt.entry.options):
        hass.async_create_task(_phone_same(hass, service, entry_id, device, appliance, placeholders, first))


def ordered(first: str) -> list[str]:
    """The answers with the AI's best guess first."""
    return [first, *[a for a in ANSWERS if a != first]] if first in ANSWERS else list(ANSWERS)


def _post_decided(hass: HomeAssistant, rt, device: str, appliance: str, reason: str) -> None:
    """The AI decided that two things are different: a quiet notice with Undo, on the phone too when it is on."""
    entry_id = rt.entry.entry_id
    placeholders = {"device": device, "appliance": appliance, "note": f" {reason}" if reason else ""}
    ir.async_create_issue(
        hass, DOMAIN, f"decided_{entry_id}_{slugify(device)}", is_fixable=True, severity=ir.IssueSeverity.WARNING,
        translation_key=DECIDED_ISSUE, translation_placeholders=placeholders,
        data={"entry_id": entry_id, "device": device, "appliance": appliance})
    if service := phone_service(rt.entry.options):
        hass.async_create_task(_phone_decided(hass, service, entry_id, device, appliance, placeholders))


async def _phone_decided(hass: HomeAssistant, service: str, entry_id: str, device: str, appliance: str,
                         placeholders: dict[str, str]) -> None:
    if not _allowed(hass):
        return
    texts = await _texts(hass, DECIDED_ISSUE)
    token = _token(hass, {"kind": "undo", "entry_id": entry_id, "device": device, "appliance": appliance})
    actions = [{"action": f"{PREFIX}_{token}_undo", "title": texts.get("fix_flow.step.init.menu_options.undo", "Undo")}]
    await _send(hass, service, texts.get("title", "").format(**placeholders),
                texts.get("description", "").format(**placeholders), f"cozify_decided_{token}", actions)


async def _phone_same(hass: HomeAssistant, service: str, entry_id: str, device: str, appliance: str,
                      placeholders: dict[str, str], first: str = "") -> None:
    if not _allowed(hass):
        return
    texts = await _texts(hass, SAME_ISSUE)
    token = _token(hass, {"kind": "same", "entry_id": entry_id, "device": device, "appliance": appliance})
    actions = [{"action": f"{PREFIX}_{token}_{answer}", "title": texts.get(f"fix_flow.step.init.menu_options.{answer}", answer)}
               for answer in ordered(first)]
    await _send(hass, service, texts.get("title", "").format(**placeholders),
                texts.get("description", "").format(**placeholders), f"cozify_same_{token}", actions)


@callback
def async_ask_name(hass: HomeAssistant, rt, payload: dict) -> None:
    """An event nobody could name, to the phone with the two best guesses (never a repair: events are many)."""
    service = phone_service(rt.entry.options)
    if not service or not payload.get("cycle_id"):
        return
    names = [a["name"] for a in payload.get("alternatives", []) if a.get("name")][:2]
    if not names:
        return
    hass.async_create_task(_phone_name(hass, service, rt.entry.entry_id, payload, names))


async def _phone_name(hass: HomeAssistant, service: str, entry_id: str, payload: dict, names: list[str]) -> None:
    if _quiet(hass) or not _allowed(hass):
        return
    texts = await _texts(hass, NAME_ISSUE)
    token = _token(hass, {"kind": "name", "entry_id": entry_id, "cycle_id": payload["cycle_id"], "names": names})
    placeholders = {"power": f"{payload['power_w'] / 1000:.1f}".replace(".0", ""), "seconds": str(payload.get("duration_s", 0)),
                    # on more than one phase the power is the total over all of them: say so
                    "total": TOTAL_WORD.get(hass.config.language, TOTAL_WORD["en"]) if "+" in (payload.get("lines") or "") else ""}
    actions = [{"action": f"{PREFIX}_{token}_{i}", "title": name} for i, name in enumerate(names)]
    actions.append({"action": "URI", "title": texts.get("fix_flow.step.init.menu_options.other", "Other"), "uri": "/"})
    await _send(hass, service, texts.get("title", "").format(**placeholders),
                texts.get("description", "").format(**placeholders), f"cozify_name_{token}", actions)


JUST_ON_ISSUE = "just_on"


def async_ask_load(hass: HomeAssistant, rt, load: dict, names: list[str]) -> None:
    """One question about a load that is on right now: the best guesses as buttons and "Not now" (it then waits in Teach)."""
    service = phone_service(rt.entry.options)
    if service and names:
        hass.async_create_task(_phone_load(hass, service, rt.entry.entry_id, load, names[:3]))


async def _phone_load(hass: HomeAssistant, service: str, entry_id: str, load: dict, names: list[str]) -> None:
    texts = await _texts(hass, JUST_ON_ISSUE)
    token = _token(hass, {"kind": "load", "entry_id": entry_id, "load": load["id"], "names": names})
    power = f"{load['power_w'] / 1000:.1f}".replace(".0", "")
    placeholders = {"power": power.replace(".", ",") if hass.config.language[:2] in ("fi", "sv") else power}
    actions = [{"action": f"{PREFIX}_{token}_{i}", "title": name} for i, name in enumerate(names)]
    actions.append({"action": f"{PREFIX}_{token}_no", "title": NOT_NOW.get(hass.config.language[:2], NOT_NOW["en"])})
    await _send(hass, service, texts.get("title", "").format(**placeholders),
                texts.get("description", "").format(**placeholders), f"cozify_just_on_{token}", actions)


NOT_NOW = {"en": "Not now", "sv": "Inte nu", "fi": "Ei nyt"}

LONG_ON_ISSUE = "long_on"


@callback
def async_warn_phone(hass: HomeAssistant, rt, placeholders: dict[str, str], issue: str = LONG_ON_ISSUE) -> None:
    """A forgotten appliance to the phone, when one is chosen (never at all otherwise). It is sent day and night: a stove left
    on matters most at night. One message per run."""
    service = phone_service(rt.entry.options)
    if service:
        hass.async_create_task(_phone_warn(hass, service, placeholders, issue))


async def _phone_warn(hass: HomeAssistant, service: str, placeholders: dict[str, str], issue: str = LONG_ON_ISSUE) -> None:
    texts = await _texts(hass, issue)
    await _send(hass, service, texts.get("title", "").format(**placeholders), texts.get("description", "").format(**placeholders),
                f"cozify_{issue}_{slugify(placeholders.get('name') or placeholders.get('phase', ''))}", [])


def _runtime(hass: HomeAssistant, entry_id: str):
    from .learning import get
    from .nilm_runtime import NilmRuntime
    rt = getattr(getattr(get(hass, entry_id), "runtime_data", None), "nilm", None)
    return rt if isinstance(rt, NilmRuntime) else None


async def async_answer(hass: HomeAssistant, question: dict[str, Any], key: str) -> bool:
    """Apply an answer. False when the question or the meter is no longer there."""
    rt = _runtime(hass, question.get("entry_id", ""))
    if rt is None:
        return False
    if question["kind"] == "same" and key in ANSWERS:
        await rt.async_answer_same(question["device"], question["appliance"], key)
        return True
    if question["kind"] == "undo" and key == "undo":
        await rt.async_undo_different(question["device"], question["appliance"])
        ir.async_delete_issue(hass, DOMAIN, f"decided_{question['entry_id']}_{slugify(question['device'])}")
        return True
    if question["kind"] == "name" and key.isdigit() and int(key) < len(question["names"]):
        await rt.async_name_event(question["cycle_id"], question["names"][int(key)])
        return True
    if question["kind"] == "load":
        if key == "no":
            return True
        if key.isdigit() and int(key) < len(question["names"]):
            await rt.async_tell_appliance({"name": question["names"][int(key)], "when": "now", "load": question["load"]})
            return True
    return False


async def _on_action(hass: HomeAssistant, event: Event) -> None:
    parts = str(event.data.get("action", "")).split("_", 2)       # not_sure has an underscore
    if len(parts) != 3 or parts[0] != PREFIX:
        return
    question = _state(hass)["pending"].get(parts[1])
    if question is None:
        return
    try:
        if await async_answer(hass, question, parts[2]):
            _state(hass)["pending"].pop(parts[1], None)
    except Exception as err:                                       # an answer that fails is logged, not raised
        _LOGGER.warning("The answer from the phone could not be applied: %s", err)


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Listen for the buttons of the notifications (once)."""
    state = _state(hass)
    if state["unsub"] is None:
        state["unsub"] = hass.bus.async_listen(ACTION_EVENT, partial(_on_action, hass))
