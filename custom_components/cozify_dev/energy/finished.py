""""The washing machine just finished": a statement of what ended a moment ago, matched to the runs the meter saw.

Plain rules, no AI. The sentence gives an appliance and (when it says so) how long ago; the unnamed runs that ended
in that period are looked at; the one that fits is named while its end is fresh, which makes it a timed example (trust
level 2 in the learning, the same as a name given while it ran). The answer always says what was done or why not.
"""
from __future__ import annotations

import re
from typing import Callable

NOW_S = 25 * 60.0           # "just finished": runs that ended up to this long ago are looked at
SLACK_S = 6 * 60.0          # "finished 10 minutes ago": runs that ended within this much of that
GAP_S = 120.0               # steps this close are one run
MAX_STEPS = 6
MIN_W = 40.0                # a step smaller than this says nothing

_DONE = (r"(?:(?:has |have |is |are |was |were |just |now |already |only )*(?:finished|done|ended|completed|stopped|ready)"
         r"|(?:är |blev |precis |nyss |just |nu )*(?:klar|klart|färdig|färdigt|slut|slutade|avslutad|avslutade|stannade)"
         r"|(?:on |oli |juuri |nyt )*(?:valmis|loppui|päättyi|pysähtyi|valmistui))")
_VERB = re.compile(r"\b" + _DONE + r"\b", re.I)
_AGO = re.compile(r"(\d{1,3})\s*(?:min(?:ute)?s?|minuut(?:tia|ti)|minuter)\s*(?:ago|sedan|sitten)|"
                  r"(?:för|for)\s*(\d{1,3})\s*min(?:uter)?\s*sedan", re.I)
_LEAD = re.compile(r"^(?:yes|no|ok|okay|but|and|so|ja|nej|men|kyllä|ei|mutta|please|hey)?[\s,.;:!-]*"
                   r"(?:will you learn from it[?.!]*\s*)?(?:the |my |our |min |mitt |vår |vårt |den |det |en |ett )?", re.I)
_ASK = re.compile(r"(?:what|when|which|why|how|is|are|did|has|have|do|does|vad|när|vilken|är|har|mikä|milloin|onko)\b", re.I)
_JUNK = re.compile(r"\([^)]*\)|[\"'`<>]")
_SAY = re.compile(r"(?:^|[\s,.;:])(?:the |my |our |den |det |min |mitt |vår |vårt )?([a-zåäö][a-zåäö\- ]{2,38}?)\s+$", re.I)


def parse(text: str, known: list[str]) -> dict | None:
    """{"name", "ago_s"} when the sentence says that an appliance has just finished (or finished N minutes ago), else
    None. A name the home already uses wins; otherwise the words before the verb, cleaned, are the name."""
    text = " ".join((text or "").split())
    if not text or len(text) > 240 or text.endswith("?") or _ASK.match(text):
        return None
    m = _VERB.search(text)
    if not m:
        return None
    before = _JUNK.sub(" ", text[:m.start()]).strip(" ,.;:")
    after = text[m.end():]
    ago = _AGO.search(text)
    ago_s = None
    if ago:
        ago_s = float(ago.group(1) or ago.group(2)) * 60.0
        if ago_s > 120 * 60.0:
            return None
    name = ""
    low = text.lower()
    for k in sorted(known, key=len, reverse=True):          # an appliance of the home named in the sentence
        if k and k.lower() in low and (k.lower() in before.lower() or k.lower() in after.lower()):
            name = k
            break
    if not name:
        tail = before.split(".")[-1].split(",")[-1].split(" but ")[-1].strip()
        tail = re.sub(r"^(?:yes|no|ok|okay|and|so|but|ja|nej|men|kyllä|ei|mutta)\b[\s,.]*", "", tail, flags=re.I)
        tail = _LEAD.sub("", tail + " ", count=1).strip()
        mm = _SAY.search(" " + tail + " ")
        name = (mm.group(1) if mm else tail).strip()
        name = re.sub(r"\s+(?:has|have|is|are|was|were|just|now|är|precis|nyss|on|oli|juuri|nyt)$", "", name, flags=re.I).strip()
        if len(name) < 3 or len(name.split()) > 4 or re.search(r"\b(?:it|this|that|det|den|se|tämä)\b", name, re.I):
            return None
        name = name[:1].upper() + name[1:]
    return {"name": name, "ago_s": ago_s}


def runs(rows: list[dict]) -> list[list[dict]]:
    """Steps (rows with id, start, end, power_w) that follow each other closely are one run; oldest run first."""
    out: list[list[dict]] = []
    for s in sorted(rows, key=lambda x: x["start"]):
        if out and s["start"] - max(x["end"] for x in out[-1]) <= GAP_S:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def decide(req: dict, steps: list[dict], named: list[dict], now: float) -> dict:
    """What to do with the sentence. {"ok": True, "assign": [ids], "run": {start, end, power_w, steps}, "others": [..]} or
    {"ok": False, "why": "none" | "named" | "small", "named": [...]}. `steps` are the unnamed events that ended in the
    period, `named` the events of that period that already have a name (they are never renamed here)."""
    big = [s for s in steps if s["power_w"] >= MIN_W]
    if not big:
        return {"ok": False, "why": "named" if named else "none", "named": named}
    gs = runs(big)
    target = now - (req["ago_s"] if req.get("ago_s") is not None else 0.0)
    best = min(gs, key=lambda g: abs(max(x["end"] for x in g) - target))
    top = sorted(best, key=lambda s: -s["power_w"])[:MAX_STEPS]
    run = {"start": min(x["start"] for x in best), "end": max(x["end"] for x in best),
           "power_w": max(x["power_w"] for x in best), "steps": len(best)}
    others = [{"end": max(x["end"] for x in g), "power_w": max(x["power_w"] for x in g)} for g in gs if g is not best]
    return {"ok": True, "assign": [s["id"] for s in top], "run": run, "others": others, "age_s": max(0.0, now - run["end"])}


def window(req: dict, now: float) -> tuple[float, float]:
    """(from, to) of the end times looked at."""
    if req.get("ago_s") is not None:
        return now - req["ago_s"] - SLACK_S - 120.0, now - max(0.0, req["ago_s"] - SLACK_S)
    return now - NOW_S - 120.0, now


LABELS = {
    "en": {"done": "Matched to the run at {at} ({kw} kW, {mins}). It is now an example of {name}{timed}. {others}",
           "timed": ", saved as one named while it was fresh, which counts most when learning",
           "late": ", saved with lower weight because it ended {mins} minutes ago",
           "others": "Other runs in that period were left alone.", "len": "{m} min",
           "named": "I saw a run at {at}, but it already has the name {label}, so I left it as it is.",
           "none": "I saw no run end in that period, so nothing was saved. Small loads (around 0.1 kW) can be too small for the meter to see; "
                   "if it was a longer or bigger run, tell me roughly when it started."},
    "sv": {"done": "Kopplad till körningen {at} ({kw} kW, {mins}). Den är nu ett exempel på {name}{timed}. {others}",
           "timed": ", sparad som namngiven medan den var färsk, vilket väger tyngst i inlärningen",
           "late": ", sparad med lägre vikt eftersom den slutade för {mins} minuter sedan",
           "others": "Andra körningar i perioden lämnades som de var.", "len": "{m} min",
           "named": "Jag såg en körning {at}, men den har redan namnet {label}, så jag lät den vara.",
           "none": "Jag såg ingen körning som slutade i den perioden, så inget sparades. Små laster (runt 0,1 kW) kan vara för små för mätaren; "
                   "om det var en längre eller större körning, säg ungefär när den startade."},
    "fi": {"done": "Yhdistetty ajoon {at} ({kw} kW, {mins}). Se on nyt esimerkki laitteesta {name}{timed}. {others}",
           "timed": ", tallennettu tuoreena nimettynä, mikä painaa eniten oppimisessa",
           "late": ", tallennettu pienemmällä painolla, koska se päättyi {mins} minuuttia sitten",
           "others": "Muut jakson ajot jätettiin ennalleen.", "len": "{m} min",
           "named": "Näin ajon {at}, mutta sillä on jo nimi {label}, joten jätin sen ennalleen.",
           "none": "En nähnyt yhtään ajoa, joka olisi päättynyt tuona aikana, joten mitään ei tallennettu. Pienet kuormat (noin 0,1 kW) voivat olla mittarille liian pieniä; "
                   "jos ajo oli pidempi tai suurempi, kerro suunnilleen milloin se alkoi."},
}


def answer(language: str, name: str, got: dict, at: Callable[[float], str], fresh_s: float) -> str:
    """The plain sentence that says what was done (or why nothing was), in the language of Home Assistant."""
    t = LABELS.get(language, LABELS["en"])
    if not got["ok"]:
        if got["why"] == "named" and got.get("named"):
            n = got["named"][0]
            return t["named"].format(at=at(n["start"]), label=n["label"])
        return t["none"]
    run = got["run"]
    mins = max(1, round((run["end"] - run["start"]) / 60))
    kw = f"{run['power_w'] / 1000:.1f}" if language == "en" else f"{run['power_w'] / 1000:.1f}".replace(".", ",")
    timed = t["timed"] if got["age_s"] <= fresh_s else t["late"].format(mins=round(got["age_s"] / 60))
    return t["done"].format(at=at(run["start"]), kw=kw, mins=t["len"].format(m=mins), name=name, timed=timed,
                            others=t["others"] if got["others"] else "").strip()
