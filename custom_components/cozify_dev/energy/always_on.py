"""The always-on list: what is on all the time, with estimated watts the owner confirms, corrects or removes.

The integration measures the home's constant floor itself (the lowest level of the quiet hours). This module proposes the
devices that explain it, from what Home Assistant knows is in the home and a data file of typical watts per kind (library
data, not code), and books the confirmed list as identified energy per device. Nothing is booked before the owner
confirms a row, the booked sum never exceeds the measured floor (a list above it is scaled down, said so, and never makes
energy up), and what is left stays "not yet explained". Plain words only: no phases, nothing technical.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "nilm" / "library" / "always_on.json"
CONFIRMED, REMOVED, PROPOSED = "confirmed", "removed", "proposed"
MAX_ROWS = 60
MAX_W = 5000.0


@lru_cache(maxsize=1)
def kinds() -> list[dict]:
    try:
        return json.loads(DATA.read_text(encoding="utf-8")).get("kinds", [])
    except (OSError, ValueError):
        return []


def kind_of(text: str, domains: set[str] | frozenset[str] = frozenset()) -> dict | None:
    """The kind a device's name, model and entity domains point to (the first whose word is found as a whole word)."""
    hay = f" {re.sub(r'[^\w+]+', ' ', (text or '').casefold())} "
    for k in kinds():
        for w in k["words"]:
            if f" {w.casefold()} " in hay or (len(w) > 4 and w.casefold() in hay):
                return k
    if "climate" in domains:
        return next((k for k in kinds() if k["id"] == "heatpump_standby"), None)
    return None


SOFTWARE = frozenset({"mcp_server", "bluetooth", "hassio", "hacs", "backup", "sun", "homeassistant", "mobile_app", "zone",
                      "person", "met", "workday", "systemmonitor", "cloud", "default_config", "cozify", "cozify_dev"})
NOT_DEVICES = re.compile(r"\b(?:hci\d+|adapter|dongle|group|mcp|supervisor|add-?on)\b|\+\s*\d+\s*$|,\s|\s&\s", re.I)
MAC = re.compile(r"\b(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2}\b|\b[0-9a-f]{12,}\b|\b(?=\w*\d)(?=\w*[a-z])[0-9a-z]{10,}\b", re.I)
SAME_WORDS = {"vänster": "left", "vasen": "left", "höger": "right", "oikea": "right", "central": "", "main": ""}
GENERIC = frozenset({"wallbox", "charger", "laddare", "laddbox", "latauspiste", "the", "my", "smart", "nest", "google", "hub",
                     "display", "speaker", "tv", "television", "heat", "pump", "indoor", "outdoor", "unit", "värmepump"})
ONE_ROW = frozenset({"nas", "heatpump_standby"})      # a home has one server of the home, and one row per heat pump maker
FIRST_ROWS = 12                                       # rows shown before "show more"


def clean_name(name: str) -> str:
    """The name without any address or serial number in it (a MAC address, a long hex id, a bracket with one)."""
    out = re.sub(r"\([^)]*\)", lambda m: "" if MAC.search(m.group(0)) or re.search(r"\d{4,}", m.group(0)) else m.group(0), name or "")
    out = MAC.sub("", out)
    return " ".join(out.replace("()", "").split()).strip(" -_,")


def _stem(name: str) -> str:
    words = [SAME_WORDS.get(w, w) for w in re.sub(r"[^\w]+", " ", name.casefold()).split()]
    return " ".join(sorted(w for w in words if w and w not in GENERIC and not w.isdigit()))


def _links(d: dict) -> set:
    """What ties two registry devices of different integrations to one physical device: a shared connection or id."""
    out = {("c", str(c[0]), str(c[1]).casefold()) for c in d.get("connections") or ()}
    for i in d.get("identifiers") or ():
        if len(str(i[-1])) >= 8:
            out.add(("i", str(i[-1]).casefold()))
    return out


def proposal(devices: list[dict], measured: set[str], cycling: bool = False, home_name: str = "",
             meter_area: str | None = None) -> list[dict]:
    """Rows to ask about: one per physical device. devices: [{"id", "name", "text" (model and manufacturer), "domains", and
    when known "integrations", "connections", "identifiers", "via", "area", "manufacturer"}]; measured: names of devices
    that measure themselves (their kind's standby is already counted: never proposed); cycling: fridges are seen cycling
    already, so they are not proposed here. Services, software, adapters, groups, the home itself and anything with an
    address in its name are left out; the same device seen by several integrations is one row."""
    low = {m.casefold() for m in measured}
    measured_kinds = set()
    for m in measured:
        mk = kind_of(m)
        if mk:
            measured_kinds.add(mk["id"])
    home = (home_name or "").strip().casefold()
    cands = []
    for d in devices:
        raw = (d.get("name") or "").strip()
        name = clean_name(raw)
        if not name or name.casefold() in low or name.casefold() == home or (raw.casefold() in low):
            continue
        if SOFTWARE & set(d.get("integrations") or ()) or NOT_DEVICES.search(raw) or NOT_DEVICES.search(d.get("text") or ""):
            continue
        k = kind_of(f"{name} {d.get('text') or ''}", set(d.get("domains") or ()))
        if k is None or (k.get("cycling") and cycling) or k["id"] in measured_kinds:
            continue
        cands.append({"d": d, "name": name, "k": k, "links": _links(d)})
    # the same device through several integrations: devices sharing a connection or an id, and a child of another device
    # of the same kind (an indoor unit of a multi-split heat pump), are one
    parent = list(range(len(cands)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen: dict = {}
    for n, c in enumerate(cands):
        for link in c["links"]:
            if link in seen:
                parent[find(n)] = find(seen[link])
            else:
                seen[link] = n
    by_id = {c["d"].get("id"): n for n, c in enumerate(cands) if c["d"].get("id")}
    for n, c in enumerate(cands):
        up = by_id.get(c["d"].get("via"))
        if up is not None and cands[up]["k"]["id"] == c["k"]["id"]:
            parent[find(n)] = find(up)
    groups: dict[int, list[dict]] = {}
    for n, c in enumerate(cands):
        groups.setdefault(find(n), []).append(c)
    one: dict[tuple, dict] = {}
    for members in groups.values():
        best = min(members, key=lambda c: (len(c["name"]), c["name"].casefold()))
        k = best["k"]
        maker = (best["d"].get("manufacturer") or "").casefold()
        key = (k["id"],) if k["id"] == "nas" else (k["id"], maker or _stem(best["name"])) if k["id"] == "heatpump_standby" \
            else (k["id"], _stem(best["name"]) or best["name"].casefold())
        mine = one.get(key)
        if mine is None or (best["d"].get("area") == meter_area and mine["d"].get("area") != meter_area):
            one[key] = best
    rows = []
    for key, c in one.items():
        lo, typ, hi = c["k"]["watts"]
        shown = c["name"] if c["k"]["id"] != "heatpump_standby" else (c["d"].get("manufacturer") or "").strip() + " heat pump" if c["d"].get("manufacturer") else c["name"]
        rows.append({"key": f"{c['k']['id']}:{c['d'].get('id')}", "kind": c["k"]["id"], "name": shown.strip() or c["name"],
                     "label": c["k"]["label"], "watts": typ, "low": lo, "high": hi, "state": PROPOSED, "source": "home",
                     "_near": c["d"].get("area") == meter_area if meter_area else True})
    rows.sort(key=lambda r: (not r.pop("_near"), -r["watts"], r["name"].casefold()))
    return rows[:MAX_ROWS]


def shown_count(rows: list[dict], floor_w: float | None) -> int:
    """How many rows the first list shows: what the owner has answered, then the biggest proposals, at most FIRST_ROWS of
    them and (when the floor is known) not more than add up to about the floor."""
    answered = [r for r in rows if r.get("state") == CONFIRMED or r.get("source") == "owner"]
    total = float(sum(r.get("watts") or 0 for r in answered))
    n = len(answered)
    left = FIRST_ROWS
    for r in rows:
        if r in answered:
            continue
        if left <= 0 or (floor_w and n >= len(answered) + 4 and total >= 1.2 * floor_w):
            break
        total += r.get("watts") or 0
        n += 1
        left -= 1
    return n


def merge(proposed: list[dict], saved: dict) -> list[dict]:
    """The rows the owner sees: proposals with what they answered (confirmed with their own watts, or removed), and what
    they added themselves. saved: {key: {"state", "watts", "name", "own"}}."""
    out, used = [], set()
    for r in proposed:
        s = saved.get(r["key"])
        used.add(r["key"])
        if s is None:
            out.append(r)
        elif s.get("state") != REMOVED:
            out.append({**r, "state": s.get("state", PROPOSED), "watts": _watts(s.get("watts"), r["watts"]),
                        **({"tested": s["tested"]} if s.get("tested") else {})})
    for key, s in saved.items():
        if key in used or s.get("state") == REMOVED or not s.get("own"):
            continue
        out.append({"key": key, "kind": "own", "name": s.get("name") or "Something always on", "label": "Added by you",
                    "watts": _watts(s.get("watts"), None), "low": None, "high": None, "state": s.get("state", CONFIRMED),
                    "source": "owner"})
    return out


def _watts(value, default):
    try:
        w = float(value)
    except (TypeError, ValueError):
        return default
    return min(MAX_W, max(0.0, w)) if w == w else default


def booking(rows: list[dict], floor_w: float | None) -> dict:
    """The confirmed rows booked against the measured floor: per device watts, the sum, what is left. A confirmed sum
    above the floor is scaled down in proportion (and flagged); a row without watts is not booked (it has no estimate)."""
    floor = max(0.0, float(floor_w or 0.0))
    mine = [r for r in rows if r.get("state") == CONFIRMED and r.get("watts")]
    asked = sum(r["watts"] for r in mine)
    scale = 1.0 if asked <= floor or asked <= 0 else floor / asked
    booked = [{"key": r["key"], "name": r["name"], "watts": round(r["watts"] * scale, 1), "asked_w": r["watts"],
               "kwh_per_day": round(r["watts"] * scale * 24 / 1000.0, 3)} for r in mine]
    explained = round(sum(b["watts"] for b in booked), 1)
    return {"floor_w": round(floor, 1), "rows": booked, "explained_w": explained,
            "unexplained_w": round(max(0.0, floor - explained), 1), "over_floor": asked > floor > 0 or (asked > 0 and floor == 0),
            "scale": round(scale, 3)}


def proposal_w(rows: list[dict], floor_w: float | None) -> float:
    """What confirming the proposed rows would add to the explained watts, the same sum as the list's own preview line
    ("Confirming all explains about N W"): the rows still only proposed, capped by what the floor leaves after the confirmed ones."""
    todo = sum(float(r.get("watts") or 0) for r in rows if r.get("state") != CONFIRMED and r.get("source") != "owner")
    room = max(0.0, float(floor_w or 0.0) - booking(rows, floor_w)["explained_w"])
    return round(min(todo, room), 1)


def today_kwh(book: dict, hours: float) -> dict[str, float]:
    """kWh so far today per booked device."""
    return {b["name"]: round(b["watts"] * hours / 1000.0, 3) for b in book["rows"]}
