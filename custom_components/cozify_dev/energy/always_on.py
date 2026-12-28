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


def proposal(devices: list[dict], measured: set[str], cycling: bool = False) -> list[dict]:
    """Rows to ask about. devices: [{"id", "name", "text" (model and manufacturer), "domains"}]; measured: names of
    devices that measure themselves (their own standby is already counted: never proposed again); cycling: fridges are
    seen cycling already, so they are not proposed here."""
    rows, seen = [], set()
    low = {m.casefold() for m in measured}
    for d in devices:
        name = (d.get("name") or "").strip()
        if not name or name.casefold() in low:
            continue
        k = kind_of(f"{name} {d.get('text') or ''}", set(d.get("domains") or ()))
        if k is None or (k.get("cycling") and cycling):
            continue
        key = f"{k['id']}:{d['id']}"
        if key in seen:
            continue
        seen.add(key)
        lo, typ, hi = k["watts"]
        rows.append({"key": key, "kind": k["id"], "name": name, "label": k["label"], "watts": typ, "low": lo, "high": hi,
                     "state": PROPOSED, "source": "home"})
    return rows[:MAX_ROWS]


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
            out.append({**r, "state": s.get("state", PROPOSED), "watts": _watts(s.get("watts"), r["watts"])})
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


def today_kwh(book: dict, hours: float) -> dict[str, float]:
    """kWh so far today per booked device."""
    return {b["name"]: round(b["watts"] * hours / 1000.0, 3) for b in book["rows"]}
