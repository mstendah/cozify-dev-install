"""A sensor placed in or next to an appliance shows when the appliance runs, and that finds its load.

One idea for every kind of sensor: a temperature tag in a freezer (it falls while the compressor runs), a tag in a sauna or an oven
(it rises while it heats), or a plug or charger that measures the appliance itself (on while it draws power). The owner links a sensor
to an appliance with a start and an end time (a tag that is moved keeps what it showed before); the sensor's on periods are then
compared with the small cycles and events of the meter on every phase, and when one load follows them clearly that is the evidence on
the suggestion card. Nothing is named from here: the owner says yes. Pure Python, no Home Assistant imports.

How a kind of appliance shows on a sensor is data (appliance_types.SENSOR_RULES), not code.
"""
from __future__ import annotations

import re
import statistics

from .appliance_types import SENSOR_RULES
from .nilm import series as series_mod

MIN_RUNS = 10           # load runs needed before a judgement (about a day of a fridge)
MIN_HOURS = 20.0        # ... over at least this long
MIN_SHARE = 0.7         # share of the load's runs that the sensor shows
MIN_MARGIN = 0.3        # ... and how much more than at other times
SEVERAL = 0.15          # a second load this close in score: several fit
HIT = 0.5               # a run counts as shown when at least this much of it is inside a run of the other
SHIFTS = (0.33, 0.5, 0.67)      # "other times": the same runs moved by a part of their own period
MIN_SENSOR_RUNS = 6

POWER, COOLING, HEATING = "power", "cooling", "heating"


def rule(kind: str | None) -> dict | None:
    """How this kind of appliance shows on a temperature sensor ({"direction", "lag_s"}), or None when it does not."""
    return SENSOR_RULES.get(kind or "")


def runs_from_temperature(series: list[tuple[float, float]], direction: str) -> list[tuple[float, float]]:
    """When the appliance ran according to a temperature: falling = on for cooling, rising = on for heating. A door opened (a short rise
    in a freezer) or a defrost (a long rise) is not a run: only the direction of the appliance counts."""
    rows = sorted((float(t), float(v)) for t, v in series if v is not None)
    if direction == HEATING:
        rows = [(t, -v) for t, v in rows]
    return series_mod.cooling_runs(rows)


def runs_from_power(series: list[tuple[float, float]], floor_w: float | None = None) -> list[tuple[float, float]]:
    """When a plug or charger drew power: on while above a floor (a third of its usual load, at least 5 W)."""
    rows = sorted((float(t), float(v)) for t, v in series if v is not None)
    if not rows:
        return []
    if floor_w is None:
        top = sorted(v for _, v in rows)[int(0.9 * (len(rows) - 1))]
        floor_w = max(5.0, top / 3.0)
    out, start, last = [], None, None
    for t, v in rows:
        if v >= floor_w and start is None:
            start = t
        elif v < floor_w and start is not None:
            out.append((start, t))
            start = None
        last = t
    if start is not None and last is not None and last > start:
        out.append((start, last))
    return out


def _cover(run: tuple[float, float], others: list[tuple[float, float]]) -> float:
    """The share of this run that the other runs cover (0 to 1)."""
    a, b = run
    if b <= a:
        return 0.0
    got = 0.0
    for c, d in others:
        got += max(0.0, min(b, d) - max(a, c))
    return min(1.0, got / (b - a))


def _period(runs: list[tuple[float, float]]) -> float:
    gaps = sorted(b[0] - a[0] for a, b in zip(runs, runs[1:]) if b[0] > a[0])
    return min(4 * 3600.0, max(900.0, gaps[len(gaps) // 2])) if gaps else 3600.0


def _share(sensor_runs, load_runs, lag: float, shift: float = 0.0) -> float:
    """How many of the load's runs the sensor shows: at least half of the run is inside a run of the sensor (which answers `lag` later)."""
    if not load_runs:
        return 0.0
    mine = [(a - lag, b - lag) for a, b in sensor_runs]
    return sum(1 for s, e in load_runs if _cover((s + shift, e + shift), mine) >= HIT) / len(load_runs)


def _covered(sensor_runs, load_runs, lag: float) -> float:
    """How many of the sensor's runs have this load inside them (a big load that always runs would fit every sensor)."""
    if not sensor_runs:
        return 0.0
    return sum(1 for a, b in sensor_runs if _cover((a - lag, b - lag), load_runs) >= HIT) / len(sensor_runs)


def fit(sensor_runs: list[tuple[float, float]], loads: list[dict], lag_s: float = 300.0) -> dict:
    """Which load the sensor follows. loads: [{"id", "label", "runs": [(start, end)], ...}] from the small cycles and events of all phases.
    Returns {"verdict": "clear"|"several"|"none"|"few", "best": load | None, "share", "margin", "count", "total", "since", "others"}."""
    if len(sensor_runs) < MIN_SENSOR_RUNS:
        return {"verdict": "few", "why": "sensor_runs", "have": len(sensor_runs), "need": MIN_SENSOR_RUNS}
    scored = []
    for load in loads:
        runs = sorted((float(s), float(e)) for s, e in load.get("runs") or [] if e > s)
        if len(runs) < MIN_RUNS or (runs[-1][1] - runs[0][0]) / 3600.0 < MIN_HOURS:
            continue
        share = _share(sensor_runs, runs, lag_s)
        period = _period(runs)
        chance = max(_share(sensor_runs, runs, lag_s, k * period) for k in SHIFTS)
        back = _covered(sensor_runs, runs, lag_s)
        if share >= MIN_SHARE and share - chance >= MIN_MARGIN and back >= MIN_SHARE:
            mine = [(a - lag_s, b - lag_s) for a, b in sensor_runs]
            count = sum(1 for s, e in runs if _cover((s, e), mine) >= HIT)
            scored.append({"load": load, "share": round(share, 2), "margin": round(share - chance, 2), "back": round(back, 2),
                           "count": count, "total": len(runs), "since": runs[0][0], "score": share + (share - chance) + back})
    if not scored:
        usable = [1 for load in loads if len(load.get("runs") or []) >= MIN_RUNS]
        return {"verdict": "none" if usable else "few", "why": "no_fit" if usable else "load_runs"}
    scored.sort(key=lambda c: -c["score"])
    best = scored[0]
    if len(scored) > 1 and best["score"] - scored[1]["score"] < SEVERAL:
        return {"verdict": "several", "best": None, "others": [c["load"].get("label") for c in scored[:3]]}
    return {"verdict": "clear", "best": best["load"], "share": best["share"], "margin": best["margin"], "count": best["count"],
            "total": best["total"], "since": best["since"], "others": []}


def active(links: list[dict], appliance: str, at: float) -> list[dict]:
    """The links of an appliance that were in force at this time (a link has from and to; to is None while it is in place)."""
    return [k for k in links if k.get("appliance") == appliance and k["from"] <= at and (k.get("to") is None or at < k["to"])]


def set_link(links: list[dict], sensor: str, appliance: str, at: float, kind: str = "temperature") -> list[dict]:
    """The owner puts a sensor in or next to an appliance: the sensor's earlier link ends now, the appliance's earlier links to the
    same sensor stay as history. One sensor measures one appliance at a time."""
    out = []
    for k in links:
        if k["sensor"] == sensor and k.get("to") is None and k["appliance"] != appliance:
            k = {**k, "to": at}
        out.append(k)
    if not any(k["sensor"] == sensor and k["appliance"] == appliance and k.get("to") is None for k in out):
        out.append({"sensor": sensor, "kind": kind, "appliance": appliance, "from": at, "to": None})
    return out[-40:]


def end_link(links: list[dict], sensor: str, at: float) -> list[dict]:
    return [({**k, "to": at} if k["sensor"] == sensor and k.get("to") is None else k) for k in links]


# ---- the words: "the tag is in the freezer now" ------------------------------------------------------------------------------
_PUT = re.compile(r"\b(?:is|are|sits?|was put|have put|has been put|i put|i moved|moved|measures?|mäter|ligger|sitter|flyttade|lade|mittaa|on|ovat|siirsin|laitoin)\b"
                  r"|\b(?:in|on|inside|next to|at|i|på|vid|bredvid|nära|sisällä|vieressä|kohteessa|jääkaapissa)\b", re.I)
_NOT = re.compile(r"\?\s*$|\b(?:what|which|where|how|vad|vilken|var|hur|mikä|missä|miten)\b", re.I)


def _norm(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def runs_from_edges(ups: list[float], downs: list[float], longest_s: float = 4 * 3600.0) -> list[tuple[float, float]]:
    """A cycle's runs from the times of its steps up and down: each start with the first stop after it."""
    out, ds = [], sorted(downs)
    for u in sorted(ups):
        d = next((x for x in ds if x > u), None)
        if d is not None and d - u <= longest_s:
            out.append((float(u), float(d)))
    return out


def parse_words(text: str, sensors: list[dict], appliances: list[str], default: str | None = None) -> dict | None:
    """The owner says where a sensor is: a sensor of the home named in the sentence (by its friendly name or the first words of it) and an
    appliance named in the sentence, with a word of place. Returns {"sensor", "appliance"} or None. Questions are not statements."""
    if not text or len(text) > 240 or _NOT.search(text) or not _PUT.search(text):
        return None
    low = _norm(text)
    picked = None
    for s in sensors:
        names = {_norm(str(s.get("name") or "")), _norm(str(s.get("short") or ""))}
        for n in names:
            if n and len(n) >= 3 and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", low):
                picked = s if picked is None or len(n) > len(_norm(str(picked.get("name") or ""))) else picked
    if picked is None:
        return None
    rest = low.replace(_norm(str(picked.get("name") or "")), " ").replace(_norm(str(picked.get("short") or "")), " ")
    hits = [a for a in appliances if a and re.search(rf"(?<!\w){re.escape(_norm(a))}(?!\w)", rest)]
    if not hits and default:                       # said in the box of an appliance: "the tag is in it now" means that one
        hits = [default]
    if len(hits) != 1:
        return None
    return {"sensor": picked["id"], "appliance": hits[0]}


_LINE = {
    "en": "Its {what} {did} each of the {count} times this load ran since {when}.",
    "sv": "Dess {what} {did} vid var och en av de {count} gånger den här lasten gick sedan {when}.",
    "fi": "Sen {what} {did} jokaisella {count} kerralla, kun tämä kuorma kävi {when} jälkeen.",
}
_LINE_SOME = {
    "en": "Its {what} {did} in {count} of the {total} times this load ran since {when}.",
    "sv": "Dess {what} {did} vid {count} av de {total} gånger den här lasten gick sedan {when}.",
    "fi": "Sen {what} {did} {count}/{total} kerralla, kun tämä kuorma kävi {when} jälkeen.",
}
_WORDS = {
    "en": {"temperature": ("temperature", {"cooling": "fell", "heating": "rose"}), "power": ("plug", {"power": "drew power"})},
    "sv": {"temperature": ("temperatur", {"cooling": "sjönk", "heating": "steg"}), "power": ("kontakt", {"power": "drog ström"})},
    "fi": {"temperature": ("lämpötila", {"cooling": "laski", "heating": "nousi"}), "power": ("pistorasia", {"power": "veti virtaa"})},
}
_NONE = {
    "en": {"few": "I need about a day of the sensor and of the load before I can say.", "none": "I could not see any load that the sensor follows clearly.",
           "several": "More than one load fits the sensor about equally, so I cannot say which is it."},
    "sv": {"few": "Jag behöver ungefär ett dygn av sensorn och lasten innan jag kan säga.", "none": "Jag kunde inte se någon last som sensorn tydligt följer.",
           "several": "Flera laster passar sensorn ungefär lika bra, så jag kan inte säga vilken det är."},
    "fi": {"few": "Tarvitsen noin vuorokauden anturia ja kuormaa, ennen kuin voin sanoa.", "none": "En nähnyt kuormaa, jota anturi seuraisi selvästi.",
           "several": "Useampi kuorma sopii anturiin suunnilleen yhtä hyvin, joten en voi sanoa, mikä se on."},
}


def say(language: str, verdict: dict, kind: str, direction: str, when: str) -> str:
    """The evidence as one plain line (en/sv/fi; English when the language is not offered)."""
    lang = (language or "en")[:2] if (language or "en")[:2] in _LINE else "en"
    if verdict.get("verdict") != "clear":
        return _NONE[lang].get(verdict.get("verdict"), _NONE[lang]["none"])
    what, did = _WORDS[lang]["power" if kind == "power" else "temperature"]
    did = did.get("power" if kind == "power" else direction, "")
    table = _LINE if verdict["count"] == verdict["total"] else _LINE_SOME
    return table[lang].format(what=what, did=did, count=verdict["count"], total=verdict["total"], when=when)
