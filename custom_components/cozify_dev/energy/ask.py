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

from . import announce, boost_test, fix, tell
from .ai import PHASE_HINT, short_text
from .appliance_types import TYPE_KEYS

_LOGGER = logging.getLogger(__name__)

TASK_NAME = "Cozify ask"
TIMEOUT_S = 40
MAX_SENTENCE = 400
MAX_ANSWER = 900            # an answer may run to a few sentences
MAX_FACT = 400
FIX_INTENTS = fix.ACTIONS
DEVICE_INTENTS = {"add_appliance": "add", "stop_following": "stop", "link_charger": "link"}
INTENTS = (*FIX_INTENTS, *DEVICE_INTENTS, "remember", "several", "name_event", "tell", "announce", "question", "other")
MAX_PARTS = 4
INTENTS_SMALL = (*FIX_INTENTS, *DEVICE_INTENTS, "remember", "several", "name_event", "tell", "announce", "question")
SAYS = ("question", "statement", "correction", "request")      # what the owner's message is, by its meaning
LOOKUPS = ("device_history", "presence", "events", "profile")   # the look-ups the AI may ask for (homecontext.py runs them)
MAX_LOOKUPS = 2
MAX_NAMES = 5


def _structure(appliances: list[str], devices: list[str], *, can_look: bool = False) -> dict:
    """A small schema. The names of appliances, devices and types are not listed here (a long list makes some AI
    services refuse the schema as too complex); they are in the instructions and every answer is checked against
    them in clean()."""
    text = {"text": {}}
    out = {
        "says": {"description": (
            "What the owner's message is, by its meaning and not its punctuation: question (they want to know "
            "something, with or without a question mark), statement (they tell you something: use it as evidence), "
            "correction (they say you or the app is wrong) or request (they ask you to do something)."),
            "required": True, "selector": {"select": {"options": list(SAYS)}}},
        "answer": {"description": (
            "Always give it: the reply to the owner as 'you', one to six short plain sentences. A question is answered "
            "in the first sentence. A statement is never repeated back: say what follows from it (what it rules out, "
            "what stays likely, what you would do next). If something essential is unclear, ask one short question "
            "here. Say what you checked and could not check. No field names, no scores, no dates like 2026-12-21."),
            "required": True, "selector": text},
        "intent": {"description": (
            "What to DO, only when asked to change something. rename, remove or change_type: correct an existing "
            "appliance. name_event: the owner says what the unnamed event on screen was. tell: which appliances ran "
            "and when (in the past). announce: the owner says an appliance WILL run, with a start (and an end or a length) "
            "ahead of now: give its name (a new one as said), start (now if not said) and end; no remember for it. Also announce, with value starting 'test': the owner wants to try out one of the suggested appliances now (name; no start). add_appliance, stop_following or link_charger: about a measured device. remember: only a "
            "lasting fact about the home and nothing else to do. several: more than one change is asked for. question: "
            "nothing to change, just the answer (also for statements and questions)."),
            "required": True, "selector": {"select": {"options": list(INTENTS_SMALL)}}},
        "ruled_out": {"description": "Appliance names (exactly as listed) that what the owner told you rules out for this event.",
                      "required": False, "selector": {"text": {"multiple": True}}},
        "best": {"description": f"Up to {MAX_NAMES} appliance names (exactly as listed), the likeliest first, after taking "
                                 "everything into account. Leave out when you cannot narrow it down.",
                 "required": False, "selector": {"text": {"multiple": True}}},
        "remember": {"description": (
            "Each lasting or time-limited fact the owner states about the home, an appliance, a charger or a period, as one "
            "short sentence of its own that makes sense alone (for example 'The dehumidifier is in the cellar.'). One "
            "sentence per statement: a time window is part of that sentence ('FROM..TO | sentence'), never a second sentence without it. A fact "
            "about a period is written 'FROM..TO | sentence', with FROM and TO either as a time before now (-36h, -2d, "
            "-90min) or as a local time (2026-12-24T20:50) or the word now; never do the sums yourself (for example "
            "'nobody home for the last 36 hours' is '-36h..now | Nobody was home.'; 'away since Monday 18:00' is "
            "'2026-12-21T18:00..now | Nobody was home.'). Leave out when there is none."), "required": False, "selector": {"text": {"multiple": True}}},
        "name": {"description": "The appliance, measured device or event name the message is about, as listed.",
                 "required": False, "selector": text},
        "value": {"description": "rename: the new name. change_type: the new type. link_charger: the car's name. "
                                 "remember: the fact as one short sentence. announce for a test: 'test', or 'test unplug 15' when the owner asked to pull its plug for 15 minutes (only when they say so, never propose it for a freezer or fridge yourself). tell: 'ordered' only when the owner said "
                                 "which came first.", "required": False, "selector": text},
        "parts": {"description": "several: each change as a sentence of its own that can be understood alone.",
                  "required": False, "selector": {"text": {"multiple": True}}},
        "appliances": {"description": "tell: the appliances named, in the order they came.",
                       "required": False, "selector": {"text": {"multiple": True}}},
        "start": {"description": "tell or announce: local start as YYYY-MM-DDTHH:MM ('now' = the current time).",
                  "required": False, "selector": text},
        "end": {"description": "tell or announce: local end as YYYY-MM-DDTHH:MM (a length said, like 1h 45min, is added to the start); leave out when not said.", "required": False,
                "selector": text},
        "fault": {"description": (
            "Only when the owner describes a clear fault of this app itself (a number that is plainly wrong, something that "
            "does not work, a message that is wrong): 'WHAT IS WRONG | WHAT WAS EXPECTED | A POSSIBLE FIX', each one plain "
            "sentence, the last two only when you can say them. Leave out for a question, a wish, a wrong guess of an "
            "appliance (naming it fixes that) and anything you can answer or fix in this chat."),
            "required": False, "selector": text},
    }
    if can_look:
        out["lookups"] = {"description": (
            f"Only when a look-up would settle the question (at most {MAX_LOOKUPS}), each as 'kind: argument'. "
            "device_history: <device name> (what that device did around each event); presence: <FROM>/<TO> (whether "
            "someone was home); events: <FROM>/<TO> (the app's events in a period); profile: <appliance name> (its usual "
            "power, length, phase, hours). FROM and TO are local YYYY-MM-DDTHH:MM. You are called again with the "
            "results and then give the answer."), "required": False, "selector": {"text": {"multiple": True}}}
    return out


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
                  remembered: list[str], last, *, context: dict | None = None, results: dict | None = None,
                  rejected: list[str] | None = None, allowed: list[str] | None = None, can_look: bool = False,
                  about: dict | None = None, testable: list[str] | None = None) -> str:
    look = ("- If you need something that is not given below, you may ask for one or two look-ups (`lookups`) from the "
            "list in that field; you are called again with the results. Otherwise say what you could not check.\n"
            if can_look else
            "- Nothing more can be looked up now: answer with what you have and say what you could not check.\n")
    convo = history(last)
    return (
        "You are the assistant of a home-energy app that learns which appliances ran, from the electricity meter. "
        + ("The owner is talking to you about one of their own appliances, given below. "
           if about else
           "The owner is talking to you about the unnamed event (or group of similar events) on screen, or about their "
           "appliances. ")
        + "Talk with them like a thoughtful colleague who has the data in front of them.\n"
        "HOW TO READ THE MESSAGE\n"
        "- Decide what it is from its meaning, not its punctuation (a question often has no question mark): question, "
        "statement, correction or request (field `says`).\n"
        "- A question: your first sentence answers it directly. Then add only what helps.\n"
        "- A statement (for example that nobody was home, or what ran just before) is evidence. Accept it; do not repeat "
        "it back and do not say you cannot verify it. Work out what follows from it: which possible appliances it rules "
        "out, which stay likely and what would settle it. Fill `ruled_out` and `best`.\n"
        "- If nobody was home, everything a person has to start by hand (cooking, kettle, sauna, washing, drying) is ruled "
        "out for those events: list all of those among the appliances in `ruled_out`, and look for things that start by "
        "themselves (pump, dehumidifier, heating, cooling, battery charger, timer).\n"
        "- A correction is the new truth: say what changes because of it.\n"
        "- A code like 7531 or A01-7531 may be a serial number, a name or an id, not a time. Look for it in the meters, "
        "devices and appliances below before reading it as a time. If you still cannot tell, ask one short question.\n"
        "- If a meter below is marked reads_the_same_supply_as another, the two readers read the same supply: say yes, the "
        "same supply, and that the events are recorded by the other reader; never say it is a different meter.\n"
        "- A fact below marked 'time not clear' needs its period: ask one short question about when it applied, unless the "
        "message already says.\n"
        "- If something essential is unclear, ask ONE short question instead of guessing.\n"
        "- If the owner describes a clear fault of the app itself (not a wrong appliance guess, which naming fixes), say so "
        "plainly in `answer`, and fill `fault`. The owner may "
        "then send a report to the maker; it is theirs to read, change and send.\n"
        f"- {PHASE_HINT} When the owner asks which phase, say it.\n"
        "- Use `tests` and `said_elsewhere_about_the_same_appliances` when given: never propose a test that runs or was done, "
        "never say there is no measurement of an appliance that has a test result.\n"
        "HOW TO ANSWER\n"
        "- Write `answer` and `remember` in the language of the owner's message (Swedish message, Swedish answer), even when "
        "the earlier turns, names and this text are in another language.\n"
        "- Start with the answer or the conclusion. Never start with 'You say', 'You mention' or a summary of the message.\n"
        "- Use only what is given below and the conversation; never invent a fact about this home. Say what you checked and "
        "what you could not check.\n"
        f"{look}"
        "- Everyday words, as to a neighbour: no field names, scores, technical terms or the word 'data'. Times as a clock time (18:28), "
        "days as today, yesterday or the weekday and date, never as 2026-12-20. General knowledge of typical "
        "appliances is welcome, marked 'In general, ...', never as a fact about this home.\n"
        "- If the event is a group, the owner answers all of those similar events at once: say 'these events' and use "
        "their count, spacing, power and length together; a name you choose applies to every one of them.\n"
        "- A stated power far from the measured runs never overrides them (it may be kWh per run): ask once.\n"
        "- Facts the owner states go in `remember` (kept at once; they can undo it). Event facts' on_screen says what "
        "the owner can tap right now: never tell them to pick from a list or press a button that is not there; they can "
        "always type a name.\n"
        "- house_meter_during_event and measured_devices_during_event are what the meter and the measured devices (a charger "
        "too) showed then: never ask the owner to look that up. An event that does not fit them is doubtful: say so.\n"
        "DATA\n"
        f"Current local time: {now.strftime('%A %d %B %Y, %H:%M')}\n"
        + (f"The appliance the owner is asking about, with what its page shows (kWh, cost in the currency given, times it "
           f"ran): {json.dumps(about, ensure_ascii=False)}\n" if about else "")
        + f"Unnamed event on screen (null if none): {json.dumps(event, ensure_ascii=False)}\n"
        + (f"Around the event: {json.dumps(context, ensure_ascii=False)}\n" if context else "")
        + f"Existing appliances (use these names exactly): {json.dumps(appliances, ensure_ascii=False)}\n"
        + (f"Suggested appliances that can be tested now (use these names exactly for intent test): {json.dumps(testable, ensure_ascii=False)}\n" if testable else "")
        + (f"Other names you may use in `ruled_out` and `best`: {json.dumps(allowed, ensure_ascii=False)}\n" if allowed else "")
        + f"Appliance types for change_type (use the key exactly): {json.dumps(sorted(TYPE_KEYS))}\n"
        "Measured devices are known without learning (state a reading with its age_s: '1.4 kW 30 s ago'): "
        f"{json.dumps(_brief(devices), ensure_ascii=False)}\n"
        f"Facts the owner has told you that apply here: {json.dumps(remembered, ensure_ascii=False)}\n"
        + (f"Ruled out earlier for this question: {json.dumps(rejected, ensure_ascii=False)}\n" if rejected else "")
        + (f"Summary of the earlier conversation: {json.dumps(convo['summary'], ensure_ascii=False)}\n" if convo["summary"] else "")
        + f"The conversation so far, oldest first, each as [owner, you]; the message below may be a follow-up "
        f"(null if none): {json.dumps(convo['turns'] or None, ensure_ascii=False)}\n"
        + (f"Look-up results: {json.dumps(results, ensure_ascii=False)}\n" if results else "")
        + f"Owner's message: {sentence[:MAX_SENTENCE]}")


def _plain(value: Any, limit: int) -> str:
    return short_text(value, 2, limit) if isinstance(value, str) else ""


def _answer(value: Any) -> str:
    """The reply to the owner: up to six sentences."""
    return short_text(value, 6, MAX_ANSWER) if isinstance(value, str) else ""


def history(last) -> dict:
    """The conversation as the AI is shown it: {"summary": ..., "turns": [[sentence, reply], ...]} (chat.py keeps it)."""
    if isinstance(last, dict):
        return {"summary": str(last.get("summary") or ""), "turns": [[q, a] for q, a in last.get("turns") or []]}
    turns = []
    for t in last or []:
        try:
            turns.append([str(t[0]), str(t[1])])
        except (TypeError, IndexError, KeyError):
            continue
    return {"summary": "", "turns": turns}


def _brief(devices: dict) -> list[dict]:
    """What of the measured devices leaves Home Assistant: names and numbers, no entity ids."""
    return [{"name": label, **{k: d[k] for k in ("kind", "watts", "age_s", "followed", "appliance") if k in d}}
            for label, d in devices.items()]


def _names(value: Any, allowed: list[str]) -> list[str]:
    """The names in a list the AI gave, as they are spelled in `allowed` (case aside); anything else is dropped."""
    by_low = {a.lower(): a for a in allowed}
    out: list[str] = []
    for n in value if isinstance(value, list) else []:
        hit = by_low.get(str(n).strip().lower())
        if hit and hit not in out:
            out.append(hit)
    return out[:MAX_NAMES]


def parse_lookups(value: Any) -> list[tuple[str, str]]:
    """The look-ups the AI asked for ('kind: argument'): known kinds only, at most MAX_LOOKUPS, no repeats."""
    out: list[tuple[str, str]] = []
    for raw in value if isinstance(value, list) else []:
        kind, _sep, arg = str(raw or "").partition(":")
        kind, arg = kind.strip().lower(), re.sub(r"[<>`]", "", arg).strip()[:120]
        if kind in LOOKUPS and arg and (kind, arg) not in out:
            out.append((kind, arg))
    return out[:MAX_LOOKUPS]


def clean(data: Any, appliances: list[str], has_event: bool, now, devices: dict | None = None,
          allowed: list[str] | None = None, testable: list[str] | None = None) -> dict | None:
    """One checked result {"kind": "fix"|"tell"|"name"|"answer"|"changes"|"lookup", ...}, or None when it is not
    usable. Lasting facts the owner stated come with it as "facts" (a list of short sentences, a period written
    'FROM..TO | sentence'), the names the owner's words rule out or make likeliest as "ruled_out" and "best" and
    the look-ups the AI asked for as "lookups"."""
    if not isinstance(data, dict):
        return None
    got = _clean_one(data, appliances, has_event, now, devices, testable)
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
    names = allowed or appliances
    extras = {"ruled_out": _names(data.get("ruled_out"), names), "best": _names(data.get("best"), names),
              "lookups": parse_lookups(data.get("lookups"))}
    if got is not None and (got["kind"] in ("fix", "tell", "announce", "test", "name", "several") or (
            got["kind"] == "changes" and any(i["do"] != "remember" for i in got["items"]))):
        extras["lookups"] = []          # something is to be changed: the proposal is shown at once, nothing more is looked up
    if got is None and extras["lookups"]:
        got = {"kind": "lookup"}
    if got is not None:
        got.update({k: v for k, v in extras.items() if v})
        if data.get("says") in SAYS:
            got["says"] = data["says"]
        fault = fault_of(data)
        if fault and got["kind"] in ("answer", "lookup"):       # never where naming or correcting in the chat puts it right
            got["fault"] = fault
    return got


def fault_of(data: dict) -> dict | None:
    """A clear fault of the app the owner described: {happened, expected, suggestion} in plain short text, or None.
    The AI writes it as 'what is wrong | what was expected | a possible fix'."""
    raw = data.get("fault")
    if not isinstance(raw, str):
        return None
    parts = [_plain(x, 300) for x in raw.split("|")[:3]] + ["", ""]
    if not parts[0]:
        return None
    return {"happened": parts[0], "expected": parts[1], "suggestion": parts[2]}


def _clean_one(data: dict, appliances: list[str], has_event: bool, now, devices: dict | None, testable: list[str] | None = None) -> dict | None:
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
    if intent == "announce" and str(data.get("value") or "").strip().lower().startswith("test"):
        known = {t.casefold(): t for t in testable or []}
        name = known.get(str(data.get("name") or "").strip().casefold())
        words = str(data.get("value") or "").lower().split()[1:]
        way = "unplug" if words and words[0] == "unplug" and "unplug" in boost_test.WAYS else ""
        try:
            minutes = max(5, min(30, int(float(words[1])))) if way and len(words) > 1 else None
        except ValueError:
            minutes = None
        return {"kind": "test", "name": name, "way": way, **({"minutes": minutes} if minutes else {})} if name else None
    if intent == "announce":
        got = announce.clean(data, appliances, now) or announce.clean_new(data, appliances, now)      # an appliance the home does not know yet is watched too
        return {"kind": "announce", "announce": got} if got else None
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
                      last=None, context: dict | None = None, results: dict | None = None,
                      rejected: list[str] | None = None, allowed: list[str] | None = None,
                      can_look: bool = False, about: dict | None = None, testable: list[str] | None = None) -> dict | None:
    """What the AI Task made of the sentence, checked; None when off, failed or not usable. When the service refuses
    the structure (some refuse any they find too complex) the question is asked again in plain words and the
    reply in words is the answer."""
    sentence = (sentence or "").strip()
    if not entity_id or not sentence:
        return None
    now = dt_util.now()
    instructions = _instructions(sentence, appliances, event, now, devices or {}, remembered or [], last,
                                 context=context, results=results, rejected=rejected, allowed=allowed, can_look=can_look,
                                 about=about, testable=testable)
    try:
        data = await _call(hass, entity_id, instructions, _structure(appliances, list(devices or {}), can_look=can_look))
    except Exception as err:        # a missing, slow or wrong service must never break anything
        _LOGGER.warning("The AI Task did not accept the box's question with a structure (%s): %s; asking again "
                        "in plain words", type(err).__name__, err)
        try:
            data = await _call(hass, entity_id, instructions + "\nReply in up to six short plain sentences "
                               "that address every part of the message.", None)
        except Exception as err2:   # noqa: BLE001
            _LOGGER.warning("The AI Task did not answer the box (%s): %s", type(err2).__name__, err2)
            return None
        data = {"intent": "question", "answer": data} if isinstance(data, str) else data
    got = clean(data, appliances, event is not None, now, devices, allowed, testable)
    if got is None:
        _LOGGER.warning("The AI Task answered the box, but not with anything that can be used (%s)",
                        sorted(data) if isinstance(data, dict) else type(data).__name__)
    return got
