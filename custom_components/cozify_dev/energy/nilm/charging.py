"""Which car a charging session was for, decided for each session from the cars' own data.

Pure Python without Home Assistant imports. A charger does not always charge the same car, so a lasting
charger-and-car pair (meters.py, `known_twins`) is only right for a home with one car. Here every closed charging
session of a charger is looked at on its own:

- time decides first: one car's own session starts and ends within `lag_s` of the charger's session (a car's cloud
  sensor reports late) at about the same power: the session belongs to that car. When no car is that close in power,
  a car whose session starts and ends within `LOOSE_LAG_S` still fits if its power is not clearly above the
  charger's peak and not far below the charger's average: the car reads the battery side (losses, about 13 % lower)
  and a cloud sensor that updates every few minutes can miss the charger's peak. Cars that fit closely always win
  over cars that fit loosely, and more than one of either is unclear;
- more than one car fits: unclear, and the session keeps the charger's own name (never a guess). Two sensors of
  the same car (two integrations showing one car, known as twins) are one car, named once;
- no car fits, every known car has reported since the session ended and none of them was charging meanwhile
  (a session overlapping the charger's): a guest car;
- no car fits but some car has said nothing since, or one was charging at the same time without fitting well enough
  (a slow sensor, a car at another charger): unclear, the charger's name. Never a guess.

With no car known at all nothing can be told, so the charger's name stays too.
"""
from __future__ import annotations

from dataclasses import dataclass

LAG_S = 900.0           # a car may report this long after the charger saw the session
POWER_TOL = 0.15        # the car's power is within this share of the charger's (charging losses, rounding)

LOOSE_LAG_S = 300.0     # the looser power test asks for the times to agree this closely
HIGH_TOL = 0.15         # a car never reads more than this above the charger's peak
LOW_SHARE = 0.4         # ... and not less than this share of the charger's average power (a missed peak, losses)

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
    same: tuple = ()            # the other sensors known to show this same car (twins)


@dataclass(frozen=True)
class Decision:
    kind: str                   # CAR, GUEST or UNCLEAR
    car: str | None = None      # the car's entity id, for CAR


def _fits(charge: Charge, session, lag_s: float) -> bool:
    start, end, peak = session
    return (abs(start - charge.start) <= lag_s and abs(end - charge.end) <= lag_s
            and abs(peak - charge.peak_w) <= POWER_TOL * max(peak, charge.peak_w))


def _average_w(charge: Charge) -> float:
    span = charge.end - charge.start
    return charge.kwh * 3.6e6 / span if span > 0 and charge.kwh > 0 else charge.peak_w


def _fits_loose(charge: Charge, session, lag_s: float) -> bool:
    start, end, peak = session
    return (abs(start - charge.start) <= min(lag_s, LOOSE_LAG_S) and abs(end - charge.end) <= min(lag_s, LOOSE_LAG_S)
            and peak <= (1 + HIGH_TOL) * charge.peak_w and peak >= LOW_SHARE * min(_average_w(charge), charge.peak_w))


def _overlaps(charge: Charge, car: CarData) -> bool:
    """The car was charging while the charger was, whether or not the two fit each other well enough."""
    return any(start < charge.end and end > charge.start for start, end, _ in car.sessions)


def decide(charge: Charge, cars: list[CarData], lag_s: float = LAG_S) -> Decision:
    """The car of one session, from what the cars have reported so far."""
    fitting = [c for c in cars if any(_fits(charge, s, lag_s) for s in c.sessions)]
    if not fitting:
        fitting = [c for c in cars if any(_fits_loose(charge, s, lag_s) for s in c.sessions)]
    one: list[CarData] = []             # one sensor for each car: twins of one car count once (the first listed)
    for c in fitting:
        if not any(c.car in o.same or o.car in c.same for o in one):
            one.append(c)
    if len(one) == 1:
        return Decision(CAR, one[0].car)
    if len(one) > 1 or not cars:
        return Decision(UNCLEAR)
    if all(c.last_report >= charge.end for c in cars) and not any(_overlaps(charge, c) for c in cars):
        return Decision(GUEST)
    return Decision(UNCLEAR)


def why(charge: Charge, car: CarData, lag_s: float = LAG_S) -> dict:
    """What one car sensor said about a session, and why it did or did not fit (for the learning's status)."""
    if not car.sessions:
        return {"car": car.car, "fits": False, "why": "no session recorded", "last_report": car.last_report}
    s = min(car.sessions, key=lambda x: abs(x[0] - charge.start) + abs(x[1] - charge.end))
    reasons = []
    if abs(s[0] - charge.start) > lag_s:
        reasons.append(f"start off by {round(s[0] - charge.start)} s")
    if abs(s[1] - charge.end) > lag_s:
        reasons.append(f"end off by {round(s[1] - charge.end)} s")
    strict = abs(s[2] - charge.peak_w) <= POWER_TOL * max(s[2], charge.peak_w)
    if not strict and not reasons:
        if _fits_loose(charge, s, lag_s):
            return {"car": car.car, "fits": True, "why": "fits loosely: times agree, power lower than the charger's peak",
                    "start": round(s[0]), "end": round(s[1]), "peak_w": round(s[2]), "last_report": round(car.last_report),
                    "same_as": list(car.same)}
        reasons.append(f"peak {round(s[2])} W against {round(charge.peak_w)} W")
    elif not strict:
        reasons.append(f"peak {round(s[2])} W against {round(charge.peak_w)} W")
    return {"car": car.car, "fits": not reasons, "why": "fits" if not reasons else ", ".join(reasons),
            "start": round(s[0]), "end": round(s[1]), "peak_w": round(s[2]), "last_report": round(car.last_report),
            "same_as": list(car.same)}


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
