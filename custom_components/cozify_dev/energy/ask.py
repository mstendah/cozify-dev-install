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
MAX_ANSWER = 900            # an answer may run to a few sentences
MAX_FACT = 400
MAX_TURNS = 6               # how many earlier turns of the conversation the AI Task is shown
MAX_TURN_CHARS = 300        # each earlier sentence and reply is cut to this
FIX_INTENTS = fix.ACTIONS
DEVICE_INTENTS = {"add_appliance": "add", "stop_following": "stop", "link_charger": "link"}
INTENTS = (*FIX_INTENTS, *DEVICE_INTENTS, "remember", "several", "name_event", "tell", "question", "other")
MAX_PARTS = 4
INTENTS_SMALL = (*FIX_INTENTS, *DEVICE_INTENTS, "remember", "several", "name_event", "tell", "question")


def _structure(appliances: list[str], devices: list[str]) -> dict:
    """A small schema: one choice of seven words and a few plain text fields. The names of appliances, devices and
    types are not listed here (a long list makes some AI services refuse the schema as too complex); they are in
    the instructions and every answer is checked against them in clean()."""
    text = {"text": {}}
    return {
        "intent": {"description": (
            "rename, remove or change_type: correct an existing appliance. name_event: what the unnamed event on "
            "screen was. tell: which appliances ran and when. add_appliance, stop_following or link_charger: about "
            "a measured device. remember: a lasting fact about the home. several: more than one change is asked "
            "for. question: anything else, answered in the answer field."),
            "required": True, "selector": {"select": {"options": list(INTENTS_SMALL)}}},
        "name": {"description": "The appliance, measured device or event name the sentence is about, as listed.",
                 "required": False, "selector": text},
        "value": {"description": "rename: the new name. change_type: the new type. link_charger: the car's name. "
                                 "remember: the fact as one short sentence. tell: 'ordered' only when the owner said "
                                 "which came first.", "required": False, "selector": text},
        "parts": {"description": "several: each change as a sentence of its own that can be understood alone.",
                  "required": False, "selector": {"text": {"multiple": True}}},
        "appliances": {"description": "tell: the appliances named, in the order they came.",
                       "required": False, "selector": {"text": {"multiple": True}}},
        "start": {"description": "tell: local start as YYYY-MM-DDTHH:MM ('now' = the current time).",
                  "required": False, "selector": text},
        "end": {"description": "tell: local end as YYYY-MM-DDTHH:MM; leave out when not said.", "required": False,
                "selector": text},
        "remember": {"description": "With any intent: each lasting fact the owner states about an appliance, a charger or "
                                    "the home (for example 'a sauna always draws 6.8 kW'), as a short sentence of its "
                                    "own. Leave out when there is none.",
                     "required": False, "selector": {"text": {"multiple": True}}},
        "answer": {"description": "Always give it: the reply to the owner as 'you', one to six short plain "
                                  "sentences that take each thing the owner said in turn, using only what you were told. "
                                  "Say what you noted, what fits and what does not, and what you cannot do or check. "
                                  "Everyday words: no field names, no scores, no dates like 2026-12-21.",
                   "required": False, "selector": text},
    }


def _norm(data: dict, appliances: list[str], devices: dict | None) -> dict:
    """The small schema's name/value fields read into the keys the checks below use. Names are matched without
    regard to case; a name that is not known stays unknown, and clean() then refuses it."""
    out = dict(data)
    name = str(data.get("name") or "").strip()
    value = str(data.get("value") or "").strip()
    intent = data.get("intent")
    known = {a.lower(): a for a in appliances}
    dev = {k.lower(): k for k in (devices or {})}
    if intent in FIX_INTENTS and out.get("appliance") is None:
        out["appliance"] = known.get(name.lower())
    if intent == "rename" and out.get("new_name") is None:
        out["new_name"] = value
    if intent == "change_type" and out.get("type") is None:
        key = value.lower().replace(" ", "_").replace("-", "_")
        out["type"] = key if key in TYPE_KEYS else None
    if intent in DEVICE_INTENTS and out.get("device") is None:
        out["device"] = dev.get(name.lower())
    if intent == "link_charger" and out.get("car") is None:
        out["car"] = value
    if intent == "name_event" and out.get("event_name") is None:
        out["event_name"] = name
    if intent == "remember" and out.get("fact") is None:
        out["fact"] = value
    if intent == "tell" and out.get("ordered") is None:
        out["ordered"] = value.lower() == "ordered"
    if intent in ("question", "other"):
        out["intent"] = "other"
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
        "is not known). If it is unclear, choose question and say what is unclear in the answer.\n"
        "A sentence can be a free remark or hold several remarks (for example not knowing what the event was, how "
        "an appliance behaves, a fact about the chargers). A lasting fact about how an appliance or charger "
        "behaves (power, phases, current) is intent remember. 'I do not know' about the event means it can be "
        "skipped: choose question and say so. Use several only when more than one change is asked for. Otherwise, "
        "or when part of it is something you cannot do, choose question and answer each part in turn: say what "
        "you noted or will do with it and what you cannot do, never reply with only a general apology.\n"
        "A lasting fact the owner states (how much an appliance draws, how a charger behaves) goes into remember "
        "whichever intent you choose; the owner confirms it before it is kept.\n"
        "Write the answer in everyday words, as to a neighbour: say 'this event', never 'the unnamed event'; leave out "
        "scores and technical terms (do not quote the learning's scores: say it 'seems likely' or 'is a weak guess'); "
        "never use the words 'facts', 'data', 'score' or any field name of the information you were given, and never "
        "start with 'from these facts' or 'based on'. Write times as a clock time (18:28) and days as today, yesterday "
        "or the weekday and day (Sunday 20 December), never as a date like 2026-12-20. Where it helps, you may add what is generally true of typical appliances "
        "(for example how long or how much power a sauna heater usually uses) but mark it clearly as general knowledge "
        "('In general, ...') and never as a fact about this home. Never invent facts about this home, its appliances "
        "or the times they ran. Use the time exactly as given in started_local; never round it.\n"
        "If the event facts hold a group, the owner is answering that many similar events with one sentence: they "
        "all get the same answer. Say 'these events' and use the group's numbers (how many, when, how big, how long, "
        "how far apart) to judge the sentence; a repeating pattern, such as short pulses at an even spacing, is a "
        "good clue to what it is. A name you choose applies to every one of them.\n"
        "The event facts' on_screen says what the owner can tap or use right now: the name buttons shown (none when "
        "name_buttons is empty), whether a 'Show all' list of names exists, a field to type their own name (always) "
        "and the buttons for more than one thing, ask later and never ask. Never tell the owner to pick from a list or "
        "press a button that on_screen does not have; when there are no name buttons, say they can type a name.\n"
        "Always fill in the answer, and address every part of the sentence in it. When the sentence claims something "
        "about the unnamed event (what it was, what it cannot be), check the claim against the event facts: power_kw, "
        "minutes, phases, started_local (the local date and time of the start), learning_guesses, charger_changed_near_start and measured_devices_near_event "
        "(each measured device's changes in watts around the event; a positive change means it started drawing). Say "
        "what fits and what does not fit what the owner said, using the power and the length of the event in plain "
        "units (for example '2.1 kW for 90 minutes'), and what cannot be checked; never claim a check you cannot make.\n"
        f"Current local time: {now.strftime('%A %d %B %Y, %H:%M')}\n"
        f"Existing appliances (use these names exactly): {json.dumps(appliances, ensure_ascii=False)}\n"
        f"Appliance types for change_type (use the key exactly): {json.dumps(sorted(TYPE_KEYS))}\n"
        "Measured devices have a power sensor of their own, so they are known without learning: "
        f"{json.dumps(_brief(devices), ensure_ascii=False)}\n"
        f"Facts the owner asked to remember: {json.dumps(remembered, ensure_ascii=False)}\n"
        f"The conversation so far, oldest first, each as [sentence, your reply]; the sentence below may be a "
        f"follow-up to it (null if none): "
        f"{json.dumps(history(last) or None, ensure_ascii=False)}\n"
        f"Unnamed event on screen (null if none): {json.dumps(event, ensure_ascii=False)}\n"
        f"Sentence: {sentence[:MAX_SENTENCE]}")


def _plain(value: Any, limit: int) -> str:
    return short_text(value, 2, limit) if isinstance(value, str) else ""


def _answer(value: Any) -> str:
    """The reply to the owner: up to six sentences."""
    return short_text(value, 6, MAX_ANSWER) if isinstance(value, str) else ""


def history(turns) -> list[list[str]]:
    """The conversation so far as [sentence, reply] pairs: the last MAX_TURNS, each cut short, nothing else."""
    out = []
    for turn in turns or []:
        try:
            q, a = turn[0], turn[1]
        except (TypeError, IndexError, KeyError):
            continue
        q, a = " ".join(str(q or "").split())[:MAX_TURN_CHARS], " ".join(str(a or "").split())[:MAX_TURN_CHARS]
        if q:
            out.append([q, a])
    return out[-MAX_TURNS:]


def _brief(devices: dict) -> list[dict]:
    """What of the measured devices leaves Home Assistant: names and numbers, no entity ids."""
    return [{"name": label, **{k: d[k] for k in ("kind", "watts", "followed", "appliance")}}
            for label, d in devices.items()]


def clean(data: Any, appliances: list[str], has_event: bool, now, devices: dict | None = None) -> dict | None:
    """One checked result {"kind": "fix"|"tell"|"name"|"answer", ...}, or None when it is not usable. Lasting
    facts the owner stated come with it as "facts" (a list of short sentences), whichever kind it is."""
    if not isinstance(data, dict):
        return None
    got = _clean_one(data, appliances, has_event, now, devices)
    facts = []
    for f in data.get("remember") if isinstance(data.get("remember"), list) else []:
        f = _plain(f, MAX_FACT) if isinstance(f, str) else ""
        if f and f.lower() not in [x.lower() for x in facts]:
            facts.append(f)
    if got is not None and facts and got["kind"] not in ("changes", "several"):
        got["facts"] = facts[:3]
    elif got is None and facts:
        got = {"kind": "changes", "items": [{"do": "remember", "a": "", "b": f} for f in facts[:3]]}
    elif got is not None and facts and got["kind"] == "changes":
        have = {i["b"].lower() for i in got["items"] if i["do"] == "remember"}
        got["items"] += [{"do": "remember", "a": "", "b": f} for f in facts[:3] if f.lower() not in have]
    return got


def _clean_one(data: dict, appliances: list[str], has_event: bool, now, devices: dict | None) -> dict | None:
    data = _norm(data, appliances, devices)
    if data.get("intent") not in INTENTS:       # it replied, only not in the shape asked for: a reply in words still counts
        answer = _answer(data.get("answer"))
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
        fact = _plain(data.get("fact"), MAX_FACT)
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
        if name and has_event and name.lower() not in {k.lower() for k in (devices or {})}:
            return {"kind": "name", "name": name, "note": _answer(data.get("answer"))}
        answer = _answer(data.get("answer"))         # no name or no event on screen: the words still answer
        return {"kind": "answer", "answer": answer} if answer else None
    answer = _answer(data.get("answer"))
    return {"kind": "answer", "answer": answer} if answer else None


async def _call(hass, entity_id: str, instructions: str, structure: dict | None) -> Any:
    data = {"entity_id": entity_id, "task_name": TASK_NAME, "instructions": instructions}
    if structure is not None:
        data["structure"] = structure
    async with asyncio.timeout(TIMEOUT_S):
        result = await hass.services.async_call("ai_task", "generate_data", data, blocking=True, return_response=True)
    return (result or {}).get("data")


async def async_parse(hass, entity_id: str | None, sentence: str, appliances: list[str],
                      event: dict | None, *, devices: dict | None = None, remembered: list[str] | None = None,
                      last=None) -> dict | None:
    """What the AI Task made of the sentence, checked; None when off, failed or not usable. When the service refuses
    the structure (some refuse any they find too complex) the question is asked again in plain words and the
    reply in words is the answer."""
    sentence = (sentence or "").strip()
    if not entity_id or not sentence:
        return None
    now = dt_util.now()
    instructions = _instructions(sentence, appliances, event, now, devices or {}, remembered or [], last)
    try:
        data = await _call(hass, entity_id, instructions, _structure(appliances, list(devices or {})))
    except Exception as err:        # a missing, slow or wrong service must never break anything
        _LOGGER.warning("The AI Task did not accept the box's question with a structure (%s): %s; asking again "
                        "in plain words", type(err).__name__, err)
        try:
            data = await _call(hass, entity_id, instructions + "\nReply in up to six short plain sentences "
                               "that address every part of the sentence.", None)
        except Exception as err2:   # noqa: BLE001
            _LOGGER.warning("The AI Task did not answer the box (%s): %s", type(err2).__name__, err2)
            return None
        data = {"intent": "question", "answer": data} if isinstance(data, str) else data
    got = clean(data, appliances, event is not None, now, devices)
    if got is None:
        _LOGGER.warning("The AI Task answered the box, but not with anything that can be used (%s)",
                        sorted(data) if isinstance(data, dict) else type(data).__name__)
    return got
