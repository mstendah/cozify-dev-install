"""What the owner says while a test runs: "I pulled the plug at 12:10", "I'll put it back in 10 s", "I heard the compressor start".

Plain rules, no AI: a sentence that says the owner did the action of the test, put it back, or noticed the appliance do something,
and when. The time the owner states is the best evidence there is, so the running test looks at the meter around that time
(boost_test.Session.mark). The answer always says what was done or what will be looked at.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

DID, BACK, HEARD = "did", "back", "heard"

# the order matters: "plugged back in" contains "plug"
_BACK = re.compile(
    r"\b(?:plugg?ed|put|pushed|inserted|insert|plug|stuck)\b[^.?!]{0,24}\b(?:back|in)\b|\bplug(?:ged)? (?:it )?(?:back )?in\b|\bback in\b|"
    r"\b(?:satte|sätter|stoppade|kopplade|kopplar|sätta)\b[^.?!]{0,24}\b(?:i|in|tillbaka)\b|"
    r"\b(?:laitoin|laitan|pistin|pistän|kytkin|kytken)\b[^.?!]{0,24}\b(?:takaisin|kiinni|seinään)\b", re.I)
_DID = re.compile(
    r"\b(?:pulled|pull|unplugg?ed|unplug|took out|take out|removed|remove|yanked|switched (?:it )?(?:on|off)|turned (?:it )?(?:on|off)|i did it|done it)\b|"
    r"\b(?:drog|drar|tog ur|tar ur|kopplade ur|kopplar ur|jag gjorde det|gjort)\b|"
    r"\b(?:vedin|vedän|irrotin|irrotan|otin|tein sen|kytkin pois|sammutin)\b", re.I)
_HEARD = re.compile(
    r"\b(?:heard|hear|noticed|notice|saw|see)\b[^.?!]{0,40}|\b(?:compressor|motor|fan|it)\b[^.?!]{0,16}\b(?:started|starts|kicked in|came on|comes on|stopped)\b|"
    r"\b(?:hörde|hör|märkte|kompressorn)\b[^.?!]{0,40}|\b(?:kuulin|kuulen|huomasin|kompressori)\b[^.?!]{0,40}", re.I)
_WHEN_CLOCK = re.compile(r"(?<![\d.:])([01]?\d|2[0-3])[:.]([0-5]\d)(?![\d:])")
_UNIT = r"(s|sec|secs|seconds?|sek|sekunder|sekuntia|sekunnin|min|mins|minutes?|minuter|minuuttia|minuutin)"
_AGO = re.compile(r"(\d{1,3})\s*" + _UNIT + r"\s*(?:ago|sedan|sitten)\b", re.I)
_AHEAD = re.compile(r"\b(?:in|om)\s*(\d{1,3})\s*" + _UNIT + r"\b|\b(\d{1,3})\s*" + _UNIT + r"\s*päästä\b", re.I)
_NOW = re.compile(r"\b(?:now|just now|right now|nu|nyss|precis nu|nyt|juuri nyt|juuri)\b", re.I)


def _seconds(n: str, unit: str) -> float:
    return float(n) * (60.0 if unit.lower().startswith("min") else 1.0)


def when(text: str, now: float, tz=None) -> float:
    """The time the sentence states (a clock time today, "in 10 s", "2 minutes ago"); now when it says none."""
    m = _AGO.search(text)
    if m:
        return now - _seconds(m.group(1), m.group(2))
    m = _AHEAD.search(text)
    if m:
        n, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        return now + _seconds(n, unit)
    c = _WHEN_CLOCK.search(text)
    if c:
        base = datetime.fromtimestamp(now, tz)
        at = base.replace(hour=int(c.group(1)), minute=int(c.group(2)), second=0, microsecond=0)
        if at.timestamp() > now + 300:              # a clock time later than now is yesterday's (the test runs for an hour at most)
            at -= timedelta(days=1)
        return at.timestamp()
    return now


def parse(text: str, now: float, tz=None) -> dict | None:
    """{"kind": did | back | heard, "at": timestamp} when the sentence says what the owner did or noticed, else None.
    A question is not a report."""
    text = " ".join((text or "").split())
    if not text or len(text) > 240 or text.endswith("?"):
        return None
    kind = BACK if _BACK.search(text) else DID if _DID.search(text) else HEARD if _HEARD.search(text) else None
    if kind is None:
        return None
    return {"kind": kind, "at": when(text, now, tz)}


_SAY = {
    "en": {"noted": "Noted: {what} at {clock}. I look at the meter around then and tell you what I saw.",
           "own": "I saw about {w} W {dir} on phase {phase} at {clock}, right when you said. {extra}",
           "other": "I saw about {w} W {dir} on phase {phase} at {clock}, not on phase {expected} where I looked for {name}. It may sit on phase {phase}.",
           "none": "I saw no change of about {w} W on any phase within a minute of {clock}.",
           "up": "rise", "down": "drop", "counting": "The test of {name} is now counting from that moment.",
           "did": "you did it", "back": "you put it back", "heard": "you noticed it"},
    "sv": {"noted": "Uppfattat: {what} kl. {clock}. Jag tittar på mätaren runt den tiden och säger vad jag såg.",
           "own": "Jag såg cirka {w} W {dir} på fas {phase} kl. {clock}, precis när du sa. {extra}",
           "other": "Jag såg cirka {w} W {dir} på fas {phase} kl. {clock}, inte på fas {expected} där jag letade efter {name}. Den kan sitta på fas {phase}.",
           "none": "Jag såg ingen förändring på cirka {w} W på någon fas inom en minut från {clock}.",
           "up": "öka", "down": "minska", "counting": "Testet av {name} räknar nu från den stunden.",
           "did": "du gjorde det", "back": "du satte tillbaka den", "heard": "du märkte det"},
    "fi": {"noted": "Selvä: {what} klo {clock}. Katson mittaria sen ajan ympäriltä ja kerron, mitä näin.",
           "own": "Näin noin {w} W {dir} vaiheessa {phase} klo {clock}, juuri kun sanoit. {extra}",
           "other": "Näin noin {w} W {dir} vaiheessa {phase} klo {clock}, ei vaiheessa {expected}, josta etsin kohdetta {name}. Se voi olla vaiheessa {phase}.",
           "none": "En nähnyt noin {w} W muutosta missään vaiheessa minuutin sisällä ajasta {clock}.",
           "up": "nousta", "down": "laskea", "counting": "Laitteen {name} testi laskee nyt siitä hetkestä.",
           "did": "teit sen", "back": "laitoit sen takaisin", "heard": "huomasit sen"},
}


def say(language: str, key: str, **v) -> str:
    """One plain line, in the home's language. key: noted | own | other | none; v: what (did/back/heard), clock, w, dir (up/down), phase,
    expected (the phase looked at), name, extra (counting: a second sentence)."""
    lang = (language or "en")[:2] if (language or "en")[:2] in _SAY else "en"
    table = _SAY[lang]
    fields = {"what": table.get(v.get("what", ""), ""), "clock": v.get("clock", ""), "w": "" if v.get("w") is None else str(round(v["w"])),
              "dir": table.get(v.get("dir", ""), ""), "phase": "" if v.get("phase") is None else str(v["phase"]),
              "expected": "" if v.get("expected") is None else str(v["expected"]), "name": v.get("name", ""),
              "extra": table["counting"].format(name=v.get("name", "")) if v.get("extra") else ""}
    return table[key].format(**fields).strip()
