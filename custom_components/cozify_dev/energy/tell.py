"""Tell the learning what happened, in your own words: "the dishwasher ran 35 minutes between 13:00 and 13:35".

The user's own AI Task only reads the sentence (appliance names and a time window, checked here). What is then
done is decided here, from the events the learning has stored in that window, never by the AI:

  * one appliance: the biggest unknown steps in the window are proposed as that appliance;
  * several appliances: only when they came one after the other (the user said in which order) and the steps in
    the window are as many separate groups as appliances; otherwise nothing is learned and the reasons are
    given, so that the AI can word a better way (run them one by one, use a plug, ...).

Nothing is named before the user confirms the proposal. Opt-in with the AI Task and the "ask about events" option
(ai.py); the sentence and the appliance names are what is sent, nothing else.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

TASK_NAME = "Cozify tell"
TIMEOUT_S = 40
MAX_SENTENCE = 400
MAX_NAMES = 4
MAX_WINDOW = timedelta(hours=24)
MAX_AGE = timedelta(days=10)            # the recorded history does not go further back
MIN_W = 300.0                           # smaller steps are many (fridges, standby) and say nothing
GAP_S = 120.0                           # steps closer than this belong to the same group
MAX_STEPS = 6                           # steps proposed for one appliance
NOW_WINDOW = timedelta(minutes=5)       # "just now": the next minutes are watched


def _structure() -> dict:
    return {
        "appliances": {"description": "The appliances the user names, as short names, in the order they came when "
                                      "the user said so.", "required": True,
                       "selector": {"text": {"multiple": True}}},
        "ordered": {"description": "true only when the user said which came first.", "required": False,
                    "selector": {"boolean": {}}},
        "start": {"description": "Local start, as YYYY-MM-DDTHH:MM. For 'just now' or 'started now' use the current "
                                 "time.", "required": True, "selector": {"text": {}}},
        "end": {"description": "Local end, as YYYY-MM-DDTHH:MM; leave out when it is still going or not said.",
                "required": False, "selector": {"text": {}}},
    }


def _instructions(sentence: str, now: datetime) -> str:
    return (
        "A home owner tells which appliances ran and when. Read only what is written; never guess a time or an "
        "appliance. Times are local. Give the appliances, the start and the end (if said).\n"
        f"Current local time: {now.strftime('%Y-%m-%dT%H:%M')}\nSentence: {sentence[:MAX_SENTENCE]}")


def _local(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        got = datetime.strptime(value.strip()[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None
    return got.replace(tzinfo=dt_util.get_default_time_zone())


def clean(data: Any, now: datetime) -> dict | None:
    """Keep only a sane request: 1 to 4 short names and a window within the last ten days, at most a day long.
    A window with no end is the next five minutes from the start."""
    if not isinstance(data, dict):
        return None
    names = []
    for n in data.get("appliances") if isinstance(data.get("appliances"), list) else []:
        n = re.sub(r"[<>`]", "", str(n)).strip()[:40]
        if n and n.lower() not in [x.lower() for x in names]:
            names.append(n)
    start, end = _local(data.get("start")), _local(data.get("end"))
    if not names or len(names) > MAX_NAMES or start is None:
        return None
    if end is None or end <= start:
        end = start + NOW_WINDOW
    if start < now - MAX_AGE or start > now + NOW_WINDOW or end - start > MAX_WINDOW:
        return None
    return {"appliances": names, "ordered": bool(data.get("ordered")), "start": start, "end": min(end, now + NOW_WINDOW)}


async def async_parse(hass, entity_id: str | None, sentence: str) -> dict | None:
    """What the AI Task read from the sentence, checked; None when off, failed or not understood."""
    sentence = (sentence or "").strip()
    if not entity_id or not sentence:
        return None
    now = dt_util.now()
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME, "instructions": _instructions(sentence, now),
                 "structure": _structure()}, blocking=True, return_response=True)
    except Exception as err:        # a missing, slow or wrong service must never break anything
        _LOGGER.debug("AI Task did not answer: %s", err)
        return None
    return clean((result or {}).get("data"), now)


def groups(steps: list[dict]) -> list[list[dict]]:
    """Steps (in time order) that follow each other closer than GAP_S are one group."""
    out: list[list[dict]] = []
    for s in sorted(steps, key=lambda x: x["start"]):
        if out and s["start"] - max(x["end"] for x in out[-1]) <= GAP_S:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def assess(request: dict, steps: list[dict]) -> dict:
    """Decide what can be learned. {"ok": True, "assign": [(cycle id, name)], "why": "..."} or
    {"ok": False, "reasons": [...]} with facts only (the AI words them, it cannot change the verdict)."""
    names = request["appliances"]
    big = [s for s in steps if s["power_w"] >= MIN_W]
    if not big:
        return {"ok": False, "reasons": ["no_steps"], "facts": {"steps_in_window": 0, "appliances": len(names)}}
    gs = groups(big)
    facts = {"steps_in_window": len(big), "separate_groups": len(gs), "appliances": len(names),
             "overlapping_groups": sum(1 for g in gs if len({s["phases"] for s in g}) > 1)}
    if len(names) == 1:
        top = sorted(big, key=lambda s: -s["power_w"])[:MAX_STEPS]
        return {"ok": True, "assign": [(s["id"], names[0]) for s in top], "facts": facts}
    reasons = []
    if not request.get("ordered"):
        reasons.append("order_not_given")
    if len(gs) != len(names):
        reasons.append("groups_differ_from_appliances")
    if reasons:
        return {"ok": False, "reasons": reasons, "facts": facts}
    return {"ok": True, "facts": facts,
            "assign": [(max(g, key=lambda s: s["power_w"])["id"], n) for g, n in zip(gs, names)]}


async def async_alternative(hass, entity_id: str | None, verdict: dict) -> str:
    """One or two plain sentences with a better way, from the reasons only; '' when off or failed."""
    if not entity_id:
        return ""
    prompt = (
        "A home owner tried to teach an electricity meter which appliances ran in a time window, but that cannot "
        "work. Using only the facts, say in one or two plain sentences why, and suggest a better way: run the "
        "appliances one after the other with a pause of a few minutes and tell each start, or use a smart plug "
        "on one of them, or pick a quiet time, or describe the appliance in words instead. No jargon.\n"
        f"Facts: {json.dumps({'reasons': verdict.get('reasons'), **(verdict.get('facts') or {})})}")
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": TASK_NAME + " advice", "instructions": prompt,
                 "structure": {"advice": {"description": "One or two plain sentences.", "required": True,
                                          "selector": {"text": {}}}}},
                blocking=True, return_response=True)
    except Exception as err:
        _LOGGER.debug("AI Task did not answer: %s", err)
        return ""
    text = ((result or {}).get("data") or {}).get("advice")
    return " ".join(re.sub(r"[<>`]", "", text).split())[:480] if isinstance(text, str) else ""


def recognised_text(language: str, name: str, start, end, kwh: float) -> str:
    """The plain answer to a statement about an appliance that the learning had already recognised for that time."""
    a, b = start.strftime("%H:%M"), end.strftime("%H:%M")
    k = f"{kwh:.1f}".replace(".", ",")
    if language == "sv":
        return f"Ja, jag såg {name} från {a} till {b}, ungefär {k} kWh. Inget att göra."
    if language == "fi":
        return f"Kyllä, näin laitteen {name} ajalla {a}–{b}, noin {k} kWh. Ei tehtävää."
    return f"Yes, I saw {name} from {a} to {b}, about {k} kWh. Nothing to do."
