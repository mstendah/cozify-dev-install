"""Devices found in the home and what the learning uses them for, with no question to the owner.

A plug, a charger or a heat pump that measures its own power is found by itself. It is used (taken off the house
meter so the rest can be understood) once the learning has seen which phase it sits on, which takes a few of its
on and off changes. Until then, and when it cannot be used at all, the list says so in plain words.
"""
from __future__ import annotations

from .nilm.meters import SHARE_MIN_OBS as SHARE_MIN      # the same number the learning needs

USING, LEARNING, ESTIMATED, MIRROR, FAST = "using", "learning", "estimated", "mirror", "fast"


def row(name: str, watts: float, observations: int, shares, role: str, mirror: bool, pulsed: bool, estimates: bool) -> dict:
    """{name, watts, status, progress, kind}: progress is 0..1 of what the learning needs before it uses the device."""
    kind = "charger" if role in ("charger", "vehicle") else "climate" if role == "climate" else "plug"
    if mirror:
        status = MIRROR
    elif pulsed:
        status = FAST
    elif shares:
        status = ESTIMATED if estimates else USING
    else:
        status = LEARNING
    return {"name": name, "watts": round(watts), "status": status, "kind": kind,
            "progress": 1.0 if status not in (LEARNING,) else round(min(1.0, observations / SHARE_MIN), 2)}


def summary(rows: list[dict]) -> dict:
    out = {"found": len(rows), "using": 0, "learning": 0, "not_used": 0}
    for r in rows:
        if r["status"] in (USING, ESTIMATED):
            out["using"] += 1
        elif r["status"] == LEARNING:
            out["learning"] += 1
        else:
            out["not_used"] += 1
    return out
