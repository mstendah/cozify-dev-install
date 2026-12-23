"""One box for everything: the user writes a sentence and the AI Task works out what it is.

The sentence can be a correction ("the sauna is really the floor heating", "forget the toaster"), what the
event on screen was ("it was the Harvia sauna heater"), what happened in a time window ("the dishwasher ran
13:00 to 13:35"), a question ("why do you think it is a charger?") or something else. The AI Task only reads the
sentence into one of those; it never applies anything. Each kind is checked by the code that already handles it
(fix.py, tell.py, here for naming the event on screen) and anything that changes something is shown in plain
words and done only after one confirm tap. Opt-in with the AI Task and the "ask about events" option (ai.py).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from homeassistant.util import dt as dt_util

from . import fix, tell
from .ai import short_text
from .appliance_types import TYPE_KEYS

_LOGGER = logging.getLogger(__name__)

TASK_NAME = "Cozify ask"
TIMEOUT_S = 40
MAX_SENTENCE = 400
MAX_ANSWER = 400
FIX_INTENTS = fix.ACTIONS
DEVICE_INTENTS = {"add_appliance": "add", "stop_following": "stop", "link_charger": "link"}
INTENTS = (*FIX_INTENTS, *DEVICE_INTENTS, "remember", "several", "name_event", "tell", "question", "other")
MAX_PARTS = 4


def _structure(appliances: list[str], devices: list[str]) -> dict:
    out = {
        "intent": {"description": (
            "What the sentence is. rename/remove/change_type: it corrects an existing appliance. name_event: it says "
            "what the unnamed event on screen was. tell: it says which appliances ran and when. question: the owner "
            "asks something. add_appliance: a measured device should be an appliance. stop_following: a measured "
            "sensor should not be used. link_charger: a charger always charges one car. remember: another lasting "
            "fact about the home. several: more than one change is asked for. other: anything else."),
            "required": True, "selector": {"select": {"options": list(INTENTS)}}},
        "car": {"description": "link_charger: the car's name.", "required": False, "selector": {"text": {}}},
        "fact": {"description": "remember: the fact as one short sentence.", "required": False,
                 "selector": {"text": {}}},
        "parts": {"description": "several: each change as a sentence of its own that can be understood alone.",
                  "required": False, "selector": {"text": {"multiple": True}}},
        "new_name": {"description": "rename: the new name.", "required": False, "selector": {"text": {}}},
        "type": {"description": "change_type: the new type.", "required": False,
                 "selector": {"select": {"options": sorted(TYPE_KEYS)}}},
        "event_name": {"description": "name_event: the name of the appliance, as the owner wrote it.",
                       "required": False, "selector": {"text": {}}},
        "appliances": {"description": "tell: the appliances named, in the order they came when that was said.",
                       "required": False, "selector": {"text": {"multiple": True}}},
        "ordered": {"description": "tell: true only when the owner said which came first.", "required": False,
                    "selector": {"boolean": {}}},
        "start": {"description": "tell: local start as YYYY-MM-DDTHH:MM ('now' = the current time).",
                  "required": False, "selector": {"text": {}}},
        "end": {"description": "tell: local end as YYYY-MM-DDTHH:MM; leave out when not said.", "required": False,
                "selector": {"text": {}}},
        "answer": {"description": "question or other: the reply. name_event: one short sentence with any condition or "
                                  "doubt the owner voiced and what the facts say about it. Written to the owner "
                                  "as 'you', at most two short plain sentences, using only the facts given; if a fact "
                                  "that is needed is not given, say which.", "required": False,
                   "selector": {"text": {}}},
    }
    if appliances:
        out["appliance"] = {"description": "rename/remove/change_type: the existing appliance it is about.",
                            "required": False, "selector": {"select": {"options": appliances}}}
    if devices:
        out["device"] = {"description": "add_appliance/stop_following/link_charger: the measured device (for "
                                        "link_charger the charger).",
                         "required": False, "selector": {"select": {"options": devices}}}
    return out


def _instructions(sentence: str, appliances: list[str], event: dict | None, now, devices: dict,
                  remembered: list[str], last) -> str:
    return (
        "A home owner talks to the program that learns appliances from their electricity meter. Decide what the "
        "sentence is and read out only what is written; never guess a name, an appliance or a time. Times are local. "
        "Answer the owner directly as 'you', never as 'the owner'. If the sentence leans to a name but is unsure or "
        "conditional (for example 'looks like sauna, unless a charger ran'), choose name_event with that name and "
        "put the condition and what the event facts say about it in the answer; the owner confirms it anyway. "
        "Event facts may include learning_guesses and charger_changed_near_start (true or false; absent when it "
        "is not known). If it is unclear, choose other and say what is unclear in the answer.\n"
        "A sentence can be a free remark or hold several remarks (for example not knowing what the event was, how "
        "an appliance behaves, a fact about the chargers). A lasting fact about how an appliance or charger "
        "behaves (power, phases, current) is intent remember. 'I do not know' about the event means it can be "
        "skipped: choose other and say so. Use several only when more than one change is asked for. Otherwise, "
        "or when part of it is something you cannot do, choose other and answer each part in turn: say what "
        "you noted or will do with it and what you cannot do, never reply with only a general apology.\n"
        f"Current local time: {now.strftime('%Y-%m-%dT%H:%M')}\n"
        f"Existing appliances: {json.dumps(appliances, ensure_ascii=False)}\n"
        "Measured devices have a power sensor of their own, so they are known without learning: "
        f"{json.dumps(_brief(devices), ensure_ascii=False)}\n"
        f"Facts the owner asked to remember: {json.dumps(remembered, ensure_ascii=False)}\n"
        f"The sentence before this one and what came of it (null if none): "
        f"{json.dumps(list(last) if last else None, ensure_ascii=False)}\n"
        f"Unnamed event on screen (null if none): {json.dumps(event, ensure_ascii=False)}\n"
        f"Sentence: {sentence[:MAX_SENTENCE]}")


def _plain(value: Any, limit: int) -> str:
    return short_text(value, 2, limit) if isinstance(value, str) else ""


def _brief(devices: dict) -> list[dict]:
    """What of the measured devices leaves Home Assistant: names and numbers, no entity ids."""
    return [{"name": label, **{k: d[k] for k in ("kind", "watts", "followed", "appliance")}}
            for label, d in devices.items()]


def clean(data: Any, appliances: list[str], has_event: bool, now, devices: dict | None = None) -> dict | None:
    """One checked result {"kind": "fix"|"tell"|"name"|"answer", ...}, or None when it is not usable."""
    if not isinstance(data, dict):
        return None
    if data.get("intent") not in INTENTS:       # it replied, only not in the shape asked for: a reply in words still counts
        answer = _plain(data.get("answer"), MAX_ANSWER)
        return {"kind": "answer", "answer": answer} if answer else None
    intent = data["intent"]
    if intent in DEVICE_INTENTS:
        device = (devices or {}).get(data.get("device"))
        car = re.sub(r"[<>`]", "", str(data.get("car") or "")).strip()[:40]
        if device is None or (intent == "link_charger" and not (car and device["followed"])) or (
                intent == "stop_following" and not device["followed"]):
            return None
        return {"kind": "changes", "items": [{"do": DEVICE_INTENTS[intent], "a": device["name"], "b": car,
                                              "eid": device["entity"]}]}
    if intent == "remember":
        fact = _plain(data.get("fact"), MAX_ANSWER)
        return {"kind": "changes", "items": [{"do": "remember", "a": "", "b": fact}]} if fact else None
    if intent == "several":
        parts = [p.strip()[:MAX_SENTENCE] for p in data.get("parts") or [] if isinstance(p, str) and p.strip()]
        return {"kind": "several", "parts": parts[:MAX_PARTS]} if parts else None
    if intent in FIX_INTENTS:
        act = fix.clean({**data, "action": intent, "appliance": data.get("appliance")}, appliances)
        return {"kind": "fix", "action": act} if act else None
    if intent == "tell":
        req = tell.clean(data, now)
        return {"kind": "tell", "request": req} if req else None
    if intent == "name_event":
        name = re.sub(r"[<>`]", "", str(data.get("event_name") or "")).strip()[:40]
        if name and has_event:
            return {"kind": "name", "name": name, "note": _plain(data.get("answer"), MAX_ANSWER)}
        answer = _plain(data.get("answer"), MAX_ANSWER)         # no name or no event on screen: the words still answer
        return {"kind": "answer", "answer": answer} if answer else None
    answer = _plain(data.get("answer"), MAX_ANSWER)
    return {"kind": "answer", "answer": answer} if answer else None


async def async_parse(hass, entity_id: str | None, sentence: str, appliances: list[str],
                      event: dict | None, *, devices: dict | None = None, remembered: list[str] | None = None,
                      last=None) -> dict | None:
    """What the AI Task made of the sentence, checked; None when off, failed or not usable."""
    sentence = (sentence or "").strip()
    if not entity_id or not sentence:
        return None
    now = dt_util.now()
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME,
                 "instructions": _instructions(sentence, appliances, event, now, devices or {}, remembered or [], last),
                 "structure": _structure(appliances, list(devices or {}))}, blocking=True, return_response=True)
    except Exception as err:        # a missing, slow or wrong service must never break anything
        _LOGGER.warning("The AI Task did not answer the box (%s): %s", type(err).__name__, err)
        return None
    got = clean((result or {}).get("data"), appliances, event is not None, now, devices)
    if got is None:
        _LOGGER.warning("The AI Task answered the box, but not with anything that can be used (%s)",
                        sorted((result or {}).get("data") or {}) if isinstance((result or {}).get("data"), dict)
                        else type((result or {}).get("data")).__name__)
    return got
