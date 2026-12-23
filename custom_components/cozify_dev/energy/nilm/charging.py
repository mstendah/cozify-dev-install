"""Which car a charging session was for, decided for each session from the cars' own data.

Pure Python without Home Assistant imports. A charger does not always charge the same car, so a lasting
charger-and-car pair (meters.py, `known_twins`) is only right for a home with one car. Here every closed charging
session of a charger is looked at on its own:

- one car's own session starts and ends within `lag_s` of the charger's session (a car's cloud sensor reports late)
  at about the same power: the session belongs to that car;
- more than one car fits: unclear, and the session keeps the charger's own name (never a guess);
- no car fits and every known car has reported since the session ended, so they would have shown it: a guest car;
- no car fits but some car has said nothing since: unclear (its data may just be late or missing), the charger's name.

With no car known at all nothing can be told, so the charger's name stays too.
"""
from __future__ import annotations

from dataclasses import dataclass

LAG_S = 900.0           # a car may report this long after the charger saw the session
POWER_TOL = 0.15        # the car's power is within this share of the charger's (charging losses, rounding)

CAR, GUEST, UNCLEAR = "car", "guest", "unclear"


@dataclass(frozen=True)
class Charge:
    """One closed charging session of a charger."""
    charger: str
    start: float
    end: float
    peak_w: float
    kwh: float


@dataclass(frozen=True)
class CarData:
    """What one car's own sensor has told: its sessions as (start, end, peak W) and when it last reported."""
    car: str
    sessions: tuple
    last_report: float


@dataclass(frozen=True)
class Decision:
    kind: str                   # CAR, GUEST or UNCLEAR
    car: str | None = None      # the car's entity id, for CAR


def _fits(charge: Charge, session, lag_s: float) -> bool:
    start, end, peak = session
    return (abs(start - charge.start) <= lag_s and abs(end - charge.end) <= lag_s
            and abs(peak - charge.peak_w) <= POWER_TOL * max(peak, charge.peak_w))


def decide(charge: Charge, cars: list[CarData], lag_s: float = LAG_S) -> Decision:
    """The car of one session, from what the cars have reported so far."""
    fitting = [c for c in cars if any(_fits(charge, s, lag_s) for s in c.sessions)]
    if len(fitting) == 1:
        return Decision(CAR, fitting[0].car)
    if len(fitting) > 1 or not cars:
        return Decision(UNCLEAR)
    if all(c.last_report >= charge.end for c in cars):
        return Decision(GUEST)
    return Decision(UNCLEAR)


def book(charges: list[Charge], cars: list[CarData], price_at=None, lag_s: float = LAG_S) -> list[dict]:
    """Every session with its decision and its energy and cost: price_at(ts) is c/kWh at a time, or None."""
    out = []
    for ch in charges:
        d = decide(ch, cars, lag_s)
        price = price_at(ch.start) if price_at else None
        out.append({"charger": ch.charger, "start": ch.start, "end": ch.end, "kwh": round(ch.kwh, 3),
                    "cost": round(ch.kwh * price / 100.0, 3) if price is not None else None,
                    "kind": d.kind, "car": d.car})
    return out


def totals(booked: list[dict]) -> dict[str, dict]:
    """Energy and cost per who it is booked to: a car's entity id, "guest", or the charger's entity id."""
    out: dict[str, dict] = {}
    for b in booked:
        key = b["car"] if b["kind"] == CAR else "guest" if b["kind"] == GUEST else b["charger"]
        row = out.setdefault(key, {"kwh": 0.0, "cost": 0.0, "priced": True, "kind": b["kind"]})
        row["kwh"] = round(row["kwh"] + b["kwh"], 3)
        if b["cost"] is None:
            row["priced"] = False
        else:
            row["cost"] = round(row["cost"] + b["cost"], 3)
    return out
