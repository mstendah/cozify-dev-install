"""Correct what learning knows, in your own words: "the sauna is really the floor heating", "forget the toaster",
"the Jura is a coffee machine".

The user's own AI Task only reads the sentence into one action on one existing appliance (rename or merge, remove,
change type), checked here against the appliances that exist. It never applies anything: the proposal is shown in
plain words and the user confirms with one tap; then the same rename, merge, forget and type code runs as for the
buttons on the appliance card. Opt-in with the AI Task and the "ask about events" option (ai.py).
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from .appliance_types import TYPE_KEYS

_LOGGER = logging.getLogger(__name__)

TASK_NAME = "Cozify correct"
TIMEOUT_S = 40
MAX_SENTENCE = 300
ACTIONS = ("rename", "remove", "change_type")


def _structure(appliances: list[str]) -> dict:
    return {
        "action": {"description": "rename (also to merge with another appliance), remove, or change_type.",
                   "required": True, "selector": {"select": {"options": list(ACTIONS)}}},
        "appliance": {"description": "The existing appliance the sentence is about.", "required": True,
                      "selector": {"select": {"options": appliances}}},
        "new_name": {"description": "The new name, for rename only.", "required": False, "selector": {"text": {}}},
        "type": {"description": "The new type, for change_type only.", "required": False,
                 "selector": {"select": {"options": sorted(TYPE_KEYS)}}},
    }


def _instructions(sentence: str, appliances: list[str]) -> str:
    return (
        "A home owner corrects what an electricity meter learned about their appliances. Turn the sentence into "
        "exactly one action on one of the existing appliances. Do not guess: if the sentence does not clearly "
        "name one existing appliance and one action, leave out the action.\n"
        f"Sentence: {sentence[:MAX_SENTENCE]}")


def clean(data: Any, appliances: list[str]) -> dict | None:
    """One valid action: a known action, an existing appliance, a short new name (rename) or a known type."""
    if not isinstance(data, dict) or data.get("action") not in ACTIONS:
        return None
    by_low = {a.lower(): a for a in appliances}
    target = by_low.get(str(data.get("appliance") or "").strip().lower())
    if target is None:
        return None
    out = {"action": data["action"], "appliance": target, "new_name": "", "type": ""}
    if data["action"] == "rename":
        new = re.sub(r"[<>`]", "", str(data.get("new_name") or "")).strip()[:40]
        if not new or new.lower() == target.lower():
            return None
        out["new_name"] = by_low.get(new.lower(), new)         # an existing name merges the two
    elif data["action"] == "change_type":
        if data.get("type") not in TYPE_KEYS:
            return None
        out["type"] = data["type"]
    return out


async def async_parse(hass, entity_id: str | None, sentence: str, appliances: list[str]) -> dict | None:
    """The one action the AI Task read from the sentence, checked; None when off, failed or unclear."""
    sentence = (sentence or "").strip()
    if not entity_id or not sentence or not appliances:
        return None
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME, "instructions": _instructions(sentence, appliances),
                 "structure": _structure(appliances)}, blocking=True, return_response=True)
    except Exception as err:        # a missing, slow or wrong service must never break anything
        _LOGGER.debug("AI Task did not answer: %s", err)
        return None
    return clean((result or {}).get("data"), appliances)
