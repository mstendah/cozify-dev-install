"""An announced run is a test: "the washing machine starts around 22:00 and runs about 1h 45min".

The owner's AI Task only reads the sentence (the appliance, the start, the end); what is done is decided here:

  * the window is watched from the announced start (a little before it, in case the run begins early);
  * when it is over, the steps of the home's meter that the learning has not named are looked at, the ones that fit the
    appliance (its phases and power, when the home has seen it before; otherwise only a size that says something);
  * exactly one run in the window, of a length that fits what was said: it is that appliance ("you told me beforehand");
  * nothing in the window: nothing is named and the owner is told so in one line;
  * more than one run: unclear, nothing is named (it could be either).

Pure: no Home Assistant, no clock, no store. The runtime does the reading and the naming.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

SLACK_S = 900.0                 # a run may begin this long before the announced start
GRACE_S = 600.0                 # the window is judged this long after its end (events are stored when they end)
GAP_S = 900.0                   # steps closer than this are one run (a washing machine pauses between its heats)
MIN_W = 300.0                   # smaller steps are many (fridges, standby) and say nothing
SHORT_K = 0.25                  # a run shorter than this share of the announced length is something else
MAX_AHEAD = timedelta(hours=36)
MAX_WINDOW = timedelta(hours=12)
DEFAULT_RUN = timedelta(hours=2)        # an end that was not said
SEEN, NOTHING, UNCLEAR, WAITING = "seen", "nothing", "unclear", "waiting"


def _local(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        got = datetime.strptime(value.strip()[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None
    return got.replace(tzinfo=dt_util.get_default_time_zone())


def clean(data: Any, appliances: list[str], now: datetime) -> dict | None:
    """The appliance (exactly one of the home's names) and a window that is still ahead (or has just begun), at most 12 hours long."""
    if not isinstance(data, dict):
        return None
    known = {a.casefold(): a for a in appliances}
    raw = [str(data.get("name") or "")] + [str(x) for x in (data.get("appliances") if isinstance(data.get("appliances"), list) else [])]
    name = next((known[r.strip().casefold()] for r in raw if r.strip().casefold() in known), None)
    start, end = _local(data.get("start")), _local(data.get("end"))
    if name is None or start is None:
        return None
    if end is None or end <= start:
        end = start + DEFAULT_RUN
    if start < now - timedelta(minutes=10) or start > now + MAX_AHEAD or end - start > MAX_WINDOW:
        return None
    return {"name": name, "from": start.timestamp(), "to": end.timestamp()}


def clean_new(data: Any, appliances: list[str], now: datetime) -> dict | None:
    """Something the home does not know yet: a free name as the owner said it, a start (now when none is said) and a window of
    two hours when no end is said. It is watched like any announced run; what is seen becomes a suggestion, never a name."""
    if not isinstance(data, dict):
        return None
    known = {a.casefold() for a in appliances}
    name = re.sub(r"[<>`]", "", str(data.get("name") or "")).strip()[:40]
    if not name or name.casefold() in known:
        return None
    start, end = _local(data.get("start")), _local(data.get("end"))
    if start is None:
        start = now.replace(second=0, microsecond=0)
    if end is None or end <= start:
        end = start + DEFAULT_RUN
    if start < now - timedelta(minutes=10) or start > now + MAX_AHEAD or end - start > MAX_WINDOW:
        return None
    return {"name": name, "from": start.timestamp(), "to": end.timestamp(), "new": True}


def runs(events: list[dict]) -> list[list[dict]]:
    """Events (start, end, power_w) in time order; those closer than GAP_S are one run."""
    out: list[list[dict]] = []
    for e in sorted(events, key=lambda x: x["start"]):
        if out and e["start"] - max(x.get("end") or x["start"] for x in out[-1]) <= GAP_S:
            out[-1].append(e)
        else:
            out.append([e])
    return out


def judge(window: dict, events: list[dict]) -> dict:
    """{"state": seen|nothing|unclear, "ids": [...], "start": ts, "end": ts, "count": n}. `events` are the unnamed events the home has
    for the window, each already checked against the appliance by the runtime (phases and power: "fits" False leaves it out)."""
    lo, hi = window["from"] - SLACK_S, window["to"]
    length = max(window["to"] - window["from"], 60.0)
    found = []
    for run in runs([e for e in events if e.get("fits", True) is not False and e["power_w"] >= MIN_W and lo <= e["start"] <= hi]):
        span = max(x.get("end") or x["start"] for x in run) - run[0]["start"]
        if span >= SHORT_K * length:
            found.append(run)
    if not found:
        return {"state": NOTHING, "ids": [], "count": 0}
    if len(found) > 1:
        return {"state": UNCLEAR, "ids": [], "count": len(found)}
    run = found[0]
    return {"state": SEEN, "ids": [e["id"] for e in run], "count": 1, "start": run[0]["start"],
            "end": max(x.get("end") or x["start"] for x in run)}


# --- the words (the home's language; nothing else is said) -------------------------------------------------------------
WORDS = {
    "en": {"watch": "I will watch for it between {1} and {2} and tell you what I saw.", "seen": "{0} started at {1}, as you said. I have named it {0}.",
           "nothing": "I saw nothing that looked like {0} between {1} and {2}.",
           "unclear": "I saw {3} runs that could be {0} between {1} and {2}, so I named none of them.", "title": "{0}",
           "watch_new": "I will watch for something new starting between {1} and {2}. If one load starts, it shows on Appliances as {0} ? for you to say Yes or Not this.",
           "seen_new": "I saw one new load start at {1}. It is on Appliances as {0} ?: say Yes or Not this there.",
           "nothing_new": "I saw nothing new start between {1} and {2}. Nothing was saved.",
           "unclear_new": "I saw {3} different loads start between {1} and {2}, so I saved nothing."},
    "sv": {"watch": "Jag håller utkik mellan {1} och {2} och berättar vad jag såg.", "seen": "{0} startade {1}, som du sa. Jag har döpt den till {0}.",
           "nothing": "Jag såg inget som liknade {0} mellan {1} och {2}.",
           "unclear": "Jag såg {3} körningar som kunde vara {0} mellan {1} och {2}, så jag döpte ingen av dem.", "title": "{0}",
           "watch_new": "Jag håller utkik efter något nytt som startar mellan {1} och {2}. Om en last startar syns den under Apparater som {0} ? så att du kan säga Ja eller Inte den här.",
           "seen_new": "Jag såg en ny last starta {1}. Den finns under Apparater som {0} ?: säg Ja eller Inte den här där.",
           "nothing_new": "Jag såg inget nytt starta mellan {1} och {2}. Inget sparades.",
           "unclear_new": "Jag såg {3} olika laster starta mellan {1} och {2}, så jag sparade inget."},
    "fi": {"watch": "Seuraan sitä välillä {1}–{2} ja kerron, mitä näin.", "seen": "{0} käynnistyi klo {1}, kuten sanoit. Nimesin sen {0}:ksi.",
           "nothing": "En nähnyt mitään, mikä muistutti kohdetta {0}, välillä {1}–{2}.",
           "unclear": "Näin {3} käyntiä, jotka voisivat olla {0}, välillä {1}–{2}, joten en nimennyt mitään.", "title": "{0}",
           "watch_new": "Seuraan, käynnistyykö jotain uutta välillä {1}–{2}. Jos jokin kuorma käynnistyy, se näkyy Laitteet-sivulla nimellä {0} ?, ja voit vastata Kyllä tai Ei tämä.",
           "seen_new": "Näin yhden uuden kuorman käynnistyvän {1}. Se on Laitteet-sivulla nimellä {0} ?: vastaa siellä Kyllä tai Ei tämä.",
           "nothing_new": "En nähnyt mitään uutta käynnistyvän välillä {1}–{2}. Mitään ei tallennettu.",
           "unclear_new": "Näin {3} eri kuormaa käynnistyvän välillä {1}–{2}, joten en tallentanut mitään."},
}


def say(language: str, key: str, name: str, a: str = "", b: str = "", n: int = 0) -> str:
    table = WORDS.get((language or "en")[:2]) or WORDS["en"]
    return table[key].replace("{0}", name).replace("{1}", a).replace("{2}", b).replace("{3}", str(n))
