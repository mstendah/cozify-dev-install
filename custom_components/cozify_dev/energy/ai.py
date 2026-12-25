"""Optional help from the user's own AI Task (a Home Assistant AI service).

Off unless the user picks an AI Task entity under Configure (Devices that help). When it is on, the words the
user wrote about an appliance (its name, brand and model, and the free text) are sent once, when the description
is saved, to that standard Home Assistant AI Task, and it answers with what kind of appliance it is, when it is
used and how long it runs. The answer is checked here and only fills what the built-in word list did not
understand; it never overrides it. If the service fails or answers badly, nothing changes. Nothing else leaves
Home Assistant: no readings, no names of rooms, no addresses.

A second, separate opt-in (AI_ASK) adds an "Ask" button to the question about an unknown event. Pressing it sends
the facts of that one event (power, duration, phases, time of day, how often it happened, the names of the
appliances already named) and gets back at most three suggested names and one sentence. A name is kept only when
it is in the built-in library or is an appliance already named; the sentence is shown as written, as text only.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from .describe import _words

_LOGGER = logging.getLogger(__name__)

AI_ENTITY = "ai_task_entity"        # option: an ai_task.* entity id, empty = off
AI_ASK = "ai_ask_events"            # option: also let the AI Task suggest names for unknown events (opt-in, off)
TASK_NAME = "Cozify appliance"
TIMEOUT_S = 40
MAX_TEXT = 600


def _instructions(name: str, model: str, text: str) -> str:
    return (
        "A household electricity appliance is described by its owner. Answer only from what is written; "
        "if something is not written, leave it out. Never guess a brand or a model.\n"
        f"Name: {name[:80]}\nBrand and model: {model[:80]}\nDescription: {text[:MAX_TEXT]}")


def _structure() -> dict:
    kinds = list((_words().get("kinds") or {}))
    return {
        "kind": {"description": "The kind of appliance, one of the listed ones; leave out if none fits.",
                 "required": False, "selector": {"select": {"options": kinds}}},
        "when": {"description": "When it is mostly used: night or day; leave out if not written.",
                 "required": False, "selector": {"select": {"options": ["night", "day"]}}},
        "minutes_min": {"description": "Shortest run in minutes, if written.", "required": False,
                        "selector": {"number": {"min": 1, "max": 1440}}},
        "minutes_max": {"description": "Longest run in minutes, if written.", "required": False,
                        "selector": {"number": {"min": 1, "max": 1440}}},
    }


def clean(data: Any) -> dict:
    """Keep only what is valid: a known kind, night or day, and a sane time span in minutes."""
    out: dict = {}
    if not isinstance(data, dict):
        return out
    if data.get("kind") in (_words().get("kinds") or {}):
        out["kind"] = data["kind"]
    if data.get("when") in ("night", "day"):
        out["when"] = data["when"]
    try:
        lo, hi = float(data.get("minutes_min")), float(data.get("minutes_max") or data.get("minutes_min"))
    except (TypeError, ValueError):
        return out
    if 1 <= lo <= hi <= 1440:
        out["minutes"] = [lo, hi]
    return out


async def async_understand(hass, entity_id: str | None, name: str, model: str, text: str) -> dict:
    """What the AI Task made of the description, checked; {} when off, failed or nothing useful."""
    if not entity_id or not (text or model):
        return {}
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME,
                 "instructions": _instructions(name or "", model or "", text or ""), "structure": _structure()},
                blocking=True, return_response=True)
    except Exception as err:        # a service that is missing, slow or wrong must never break the flow
        _LOGGER.debug("AI Task did not answer: %s", err)
        return {}
    return clean((result or {}).get("data"))


MAX_NOTE = 240
MAX_SUGGESTIONS = 3


def short_text(text: str, sentences: int = 2, limit: int = 260) -> str:
    """A plain answer cut to its first sentences and a length, no markup or line breaks."""
    text = " ".join(re.sub(r"[<>`]", "", text).split())
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(parts[:sentences])[:limit].rstrip()


def when_text(moment, now) -> str:
    """A local time as people say it: "today 18:28", "yesterday 18:28" or "Sunday 20 Dec 18:28" (the minute is kept)."""
    days = (now.date() - moment.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else moment.strftime("%A %d %b")
    return f"{day} {moment:%H:%M}"


def event_facts(ev: dict, named: list[str], started: str, guesses: list[dict] | None = None) -> dict:
    """The facts about one unknown event that may leave Home Assistant: nothing else is ever added.
    `guesses` are what the built-in learning thinks, with its scores: the AI weighs them, it does not replace them.
    `started` is the local day and time of the start as people say it, to the minute (when_text): never rounded to the hour."""
    facts = {
        "power_kw": round((ev.get("power_w") or 0) / 1000, 1),
        "minutes": max(1, round(((ev.get("end") or ev.get("start") or 0) - (ev.get("start") or 0)) / 60)),
        "phases": ev.get("phases"),
        "started_local": started,          # "yesterday 18:28" (see when_text): never an ISO date, the AI repeats what it is given
        "times_lately": ev.get("similar") or 1,
        "already_named": sorted(named)[:30],
    }
    if guesses:
        facts["learning_guesses"] = [{"name": str(g["name"])[:60], "score": g["score"]} for g in guesses[:3]]
    return facts


def _ask_instructions(facts: dict, allowed: list[str]) -> str:
    return (
        "A household electricity meter saw something start that the owner has not named yet. Suggest what it "
        "most likely was. Choose only from the allowed names; if none fits, choose none. Never invent a brand "
        "or model. If learning_guesses are given they come from the built-in learning: keep them first unless "
        "the facts clearly contradict them. Also give one short, plain sentence (at most 25 words) that says why, in English: "
        "everyday words, no scores, no field names, no dates like 2026-12-20 (say 18:28, yesterday or the weekday).\n"
        "Facts on_screen say what the owner can use on screen; never point at a list or button that is not in it.\n"
        "If the facts hold a group, the name is for all of those similar events at once: use their count, spacing, power "
        "and length together (a repeating pattern is a good clue).\n"
        f"Facts: {json.dumps(facts, ensure_ascii=False)}\nAllowed names: {json.dumps(allowed, ensure_ascii=False)}")


def _ask_structure(allowed: list[str]) -> dict:
    return {
        "names": {"description": "Up to three of the allowed names, most likely first; leave out if none fits.",
                  "required": False,
                  "selector": {"select": {"options": allowed, "multiple": True}}},
        "note": {"description": "One short sentence on why.", "required": False, "selector": {"text": {}}},
    }


def clean_suggestions(data: Any, allowed: list[str]) -> dict:
    """Keep only valid names (from `allowed`, case-insensitive, no repeats, three at most) and a short plain
    sentence: no markup, no line breaks."""
    out: dict = {"names": [], "note": ""}
    if not isinstance(data, dict):
        return out
    by_low = {a.lower(): a for a in allowed}
    raw = data.get("names")
    for n in raw if isinstance(raw, list) else []:
        hit = by_low.get(str(n).strip().lower())
        if hit and hit not in out["names"]:
            out["names"].append(hit)
    out["names"] = out["names"][:MAX_SUGGESTIONS]
    note = data.get("note")
    if isinstance(note, str):
        out["note"] = short_text(note, 2, MAX_NOTE)
    return out


async def async_suggest(hass, entity_id: str | None, facts: dict, allowed: list[str]) -> dict | None:
    """Ask the user's AI Task what an unknown event was; None when it failed, else {"names", "note"}."""
    if not entity_id or not allowed:
        return None
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME + " event",
                 "instructions": _ask_instructions(facts, allowed), "structure": _ask_structure(allowed)},
                blocking=True, return_response=True)
    except Exception as err:        # a service that is missing, slow or wrong must never break naming
        _LOGGER.debug("AI Task did not answer: %s", err)
        return None
    return clean_suggestions((result or {}).get("data"), allowed)


def _explain_instructions(facts: dict) -> str:
    return (
        "A home electricity meter learned to recognise appliances. Explain in one or two plain sentences why the "
        "learning offers the names it does for this event. Use only the facts below: power, duration, phases, "
        "when it started, how often it happened, and what the learning thinks. Do not invent anything "
        "else; if the facts are not enough to explain, say exactly: not enough information. Plain everyday words: "
        "no scores or numbers for how sure the learning is, no technical jargon, no field names, and never the word "
        "'facts'; say times as 18:28 and days as today, yesterday or the weekday, never as 2026-12-20.\n"
        "If the facts hold a group, say it for all of those similar events together. The facts on_screen say what the "
        "owner can use on screen: never point at a list or button that is not in it.\n"
        f"Facts: {json.dumps(facts, ensure_ascii=False)}")


async def async_explain(hass, entity_id: str | None, facts: dict) -> str:
    """One or two plain sentences on why learning offers what it does; '' when off, failed or empty."""
    if not entity_id:
        return ""
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME + " explain",
                 "instructions": _explain_instructions(facts),
                 "structure": {"explanation": {"description": "One or two plain sentences.", "required": True,
                                               "selector": {"text": {}}}}},
                blocking=True, return_response=True)
    except Exception as err:        # a missing, slow or wrong service must never break naming
        _LOGGER.debug("AI Task did not answer: %s", err)
        return ""
    text = ((result or {}).get("data") or {}).get("explanation")
    if not isinstance(text, str):
        return ""
    return short_text(text, 2, 2 * MAX_NOTE)
