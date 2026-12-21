"""Optional help from the user's own AI Task with "is this measured device the same as this appliance?".

Off unless the user picked an AI Task entity under Configure (Devices that help). The service is only given
numbers: the power and run length of the measured device, the power, phases, run length and kind of the learned
signature, and how often the two switched together. Never a name, a room, a time of day or a reading tied to
the home. It answers same, different or unsure, a confidence and one short reason. This module only checks the
answer; what is done with it is decided here in code:

* a clear "different" may be decided without asking, when the user switched that on (the answer is remembered
  like the user's own, and can be undone);
* everything else is asked as usual, with the AI's best guess as the first answer.

A merge is never decided by the AI. If the service fails or answers badly, the plain question is asked.
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)

AI_DECIDE = "ai_decide"             # option: let the AI decide the clear cases (default off)
TASK_NAME = "Cozify same appliance"
TIMEOUT_S = 40
CLEAR = 0.8                         # the confidence from which a "different" is decided without asking
DECISIONS = ("same", "different", "unsure")
LEANS = {"same": "same", "different": "different", "unsure": "not_sure"}   # decision -> answer key


def _instructions(facts: dict[str, Any]) -> str:
    plug, learned = facts["measured"], facts["learned"]
    return (
        "A home energy monitor learned an appliance signature from the main meter. A separate measuring device "
        "(a plug) switched on at about the same times, so they might be the same appliance. Decide from the "
        "numbers only; nothing else is known. Two appliances can draw similar power, so look at the run length "
        "and the kind too. Answer 'same', 'different' or 'unsure', a confidence from 0 to 1, and one short "
        "sentence of reason that talks to the owner as 'you'.\n"
        f"Measured device: highest power {plug.get('peak_w')} W, last use {plug.get('minutes') or 'unknown'} minutes"
        f"{', ' + plug['role'] if plug.get('role') else ''}.\n"
        f"Learned signature: {learned.get('power_w')} W on {learned.get('phases')} phase(s), "
        f"runs {learned.get('minutes_min')} to {learned.get('minutes_max')} minutes, "
        f"kind {learned.get('kind') or 'unknown'}.\n"
        f"They switched together {facts.get('together', 0)} times.")


def _structure() -> dict:
    return {
        "decision": {"description": "same, different or unsure.", "required": True,
                     "selector": {"select": {"options": list(DECISIONS)}}},
        "confidence": {"description": "How sure you are, 0 to 1.", "required": True,
                       "selector": {"number": {"min": 0, "max": 1, "step": 0.05}}},
        "reason": {"description": "One short sentence for the owner.", "required": False,
                   "selector": {"text": {}}},
    }


def short(text: Any, limit: int = 160) -> str:
    """One short plain sentence: no markup, the first sentence only, cut at a limit."""
    text = re.sub(r"[<>`]", "", str(text or "")).strip()
    first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return first[:limit].rstrip()


def clean(data: Any) -> dict[str, Any] | None:
    """The answer when it is usable: a known decision and a confidence between 0 and 1."""
    if not isinstance(data, dict) or data.get("decision") not in DECISIONS:
        return None
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        return None
    if not 0.0 <= confidence <= 1.0:
        return None
    return {"decision": data["decision"], "confidence": confidence, "reason": short(data.get("reason"))}


def automatic(result: dict[str, Any] | None) -> bool:
    """Only a clear "different" is ever decided without asking (nothing is lost if it was wrong)."""
    return bool(result) and result["decision"] == "different" and result["confidence"] >= CLEAR


def lean(result: dict[str, Any] | None) -> str:
    """The answer to put first on the question ("" when the AI has no opinion)."""
    return LEANS.get(result["decision"], "") if result and result["decision"] != "unsure" else ""


async def async_decide(hass, entity_id: str | None, facts: dict[str, Any]) -> dict[str, Any] | None:
    """What the AI Task made of the numbers, checked; None when off, failed or unusable."""
    if not entity_id:
        return None
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME, "instructions": _instructions(facts),
                 "structure": _structure()},
                blocking=True, return_response=True)
    except Exception as err:        # a service that is missing, slow or wrong must never stop the question
        _LOGGER.debug("AI Task did not answer: %s", err)
        return None
    return clean((result or {}).get("data"))
