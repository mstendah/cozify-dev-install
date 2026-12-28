"""Stored events that a measured device explains afterwards.

Pure Python without Home Assistant imports.

A device that measures its own power names the meter's step the moment it happens, but only when its own reading arrives
within a minute or so of the step. Steps stored before that rule was good enough (a small plug's 100 W step, a plug that
reports late) stayed unnamed although the device's own recorded power shows it was running at the time. This looks at
those events again, with the device's own 5-minute figures, and names an unnamed event after a device only when ALL of
this holds:

- the event is unnamed (never one that carries any name, whoever gave it);
- the device's own 5-minute power stepped up at the time of the event's start (the step is the level after minus the level
  before, which is steady on both sides: a switch-on or a change of level, not a load that wanders);
- the event's step is about the device's own power in that bucket (the small-plug tolerance for a device under 150 W,
  the large one above);
- exactly one device fits (two that fit equally well: nothing is named);
- no event that already has a name starts within a minute of it on the same phases with about the same power (that one
  is the device's step and this is something else, or a part of it);
- the event does not run far beyond the device's own run (a step joined to a much later one is not the device's).
"""
from __future__ import annotations

BUCKET_S = 300.0
ON_FLOOR_W = 40.0            # a device is on above this (or a quarter of its 95th percentile)
BEFORE_S = 360.0             # the device's switch-on may be this long before the event's start (its bucket is 5 minutes) ...
AFTER_S = 120.0              # ... or this long after it (a cloud sensor that reports late is still in the same bucket)
POWER_FIT = (0.5, 1.6)       # the event's step is this share of the device's own power ...
SMALL_TOL = (30.0, 0.25)     # ... and, for a device under BIG_W, within max(30 W, 25 %) of it
BIG_TOL = (150.0, 0.2)       # ... for a bigger one within max(150 W, 20 %)
BIG_W = 150.0
LONGER_THAN_RUN_S = 600.0    # an event ending this long after the device went back down is not the device's
MIN_STEP_W = 30.0            # a step of the device's own power smaller than this is not looked at
STEADY = 0.5                 # the level next to the step may wander by at most this share of the step
FALL_SHARE = 0.6             # the device is "back down" when it has given back this share of the step
OTHER_NAME_S = 60.0          # a named event this close to it, on the same phases, owns the step


def total_w(c: dict) -> float:
    return sum(abs(c.get(f"dp{i}") or 0.0) for i in (1, 2, 3))


def phases(c: dict) -> frozenset:
    return frozenset(i for i in (1, 2, 3) if abs(c.get(f"dp{i}") or 0.0) >= 0.2 * max(total_w(c), 1.0))


def fits(event_w: float, device_w: float) -> bool:
    if not device_w or not POWER_FIT[0] * device_w <= event_w <= POWER_FIT[1] * device_w:
        return False
    tol = max(SMALL_TOL[0], SMALL_TOL[1] * event_w) if device_w < BIG_W else max(BIG_TOL[0], BIG_TOL[1] * event_w)
    return abs(event_w - device_w) <= tol


def rises(series: dict[float, float]) -> list[dict]:
    """A device's own switch-ons and steps up from its 5-minute means: [{t, step_w, fall_t}].

    The step is the level two buckets after the bucket that holds it minus the level just before (a step in the middle of a
    5-minute bucket is split between two means; their sum is the whole step). It counts only when the level changes once
    there (the buckets on both sides are steady), so a wandering load is not taken for a switch-on. fall_t is when the level
    went back down by most of the step (None when it stayed up)."""
    out: list[dict] = []
    ts = sorted(series)
    for t in ts:
        a, b, c = series.get(t - BUCKET_S), series.get(t), series.get(t + BUCKET_S)
        if a is None or c is None:
            continue
        step = c - a
        if step < MIN_STEP_W:
            continue
        if series.get(t - 2 * BUCKET_S) is not None and abs(a - series[t - 2 * BUCKET_S]) > STEADY * step:
            continue
        if series.get(t + 2 * BUCKET_S) is not None and abs(series[t + 2 * BUCKET_S] - c) > STEADY * step:
            continue
        if not min(a, c) <= b <= max(a, c):
            continue
        fall = None
        for u in ts:
            if u > t + BUCKET_S and series[u] <= a + (1 - FALL_SHARE) * step and u - t < 8 * 3600:
                fall = u
                break
        out.append({"t": t, "step_w": step, "fall_t": fall})
    return out


def lines_ok(lines: frozenset | None, ph: frozenset) -> bool:
    """A step is on the phases the device uses: a device on several phases owns only steps on those phases and on more than
    one of them, a one-phase device a step on its phase. Where the device's phases are not known nothing is excluded."""
    if not lines:
        return True
    if len(lines) > 1:
        return len(ph) > 1 and ph <= lines
    return ph == lines


def plan(events: list[dict], series_by_name: dict[str, dict[float, float]], lines_by_name: dict | None = None,
         no_wander: frozenset | set = frozenset(), blocked: frozenset | set = frozenset()) -> list[dict]:
    """Which unnamed events to name after which device: [{id, name, device_w, event_w, kwh, why}], strong evidence only.

    events: dicts with id, start, end, dp1..dp3 and `named` (True when the event carries any name or is set aside).
    series_by_name: each measured device's own 5-minute means in W (one series per device name).
    lines_by_name: the phases a device is known to use (frozenset of 1..3); no_wander: devices whose small steps are never
    taken from their level alone (chargers and cars: a charge is big and steady, a small blip beside it is another load);
    blocked: event ids that must not be named (the owner took the name back)."""
    lines_by_name = lines_by_name or {}
    named = [e for e in events if e.get("named")]
    rises_of = {name: rises(s) for name, s in series_by_name.items() if s}
    out: list[dict] = []
    taken: set[tuple[str, float]] = set()
    for e in sorted(events, key=lambda e: e["start"]):
        if e.get("named") or e.get("end") is None or e["id"] in blocked:
            continue
        w, ph = total_w(e), phases(e)
        if w < 20.0:
            continue
        fit = []
        for name, rr in rises_of.items():
            for r in rr:
                if not r["t"] - BEFORE_S <= e["start"] <= r["t"] + BUCKET_S + AFTER_S or (name, r["t"]) in taken:
                    continue
                if not fits(w, r["step_w"]) or not lines_ok(lines_by_name.get(name), ph):
                    continue
                if r["fall_t"] is not None and e["end"] > r["fall_t"] + BUCKET_S + LONGER_THAN_RUN_S:
                    continue                           # the event goes on long after the device was back down
                fit.append((abs(w - r["step_w"]), name, r))
        if len({f[1] for f in fit}) != 1:
            continue                                   # none, or two devices fit: nothing is named
        err, name, r = min(fit, key=lambda f: f[0])
        if any(abs(o["start"] - e["start"]) <= OTHER_NAME_S and phases(o) & ph and fits(total_w(o), w) for o in named):
            continue                                   # another named event owns this step
        taken.add((name, r["t"]))
        out.append({"id": e["id"], "name": name, "device_w": round(r["step_w"]), "event_w": round(w),
                    "kwh": w * max(e["end"] - e["start"], 0.0) / 3.6e6,
                    "why": f"{name} stepped up by {round(r['step_w'])} W in its own 5-minute figures at {int(r['t'])}; the event's step is {round(w)} W"})
    return out + wander(events, series_by_name, {o["id"] for o in out}, lines_by_name, no_wander, blocked)


WANDER_MIN_W = 100.0         # a device that wanders (a TV, a computer) counts as in use above this level ...
WANDER_STANDBY = 1.8         # ... and above this many times its standby (the lowest level it keeps) ...
WANDER_MAX_EVENT = 300.0     # ... the small steps it makes are at most this big ...
WANDER_SHARE = 0.8           # ... and at most this share of its level
WANDER_MIN_SHARE = 0.05      # ... and at least this share of it (under 5 % of its level is never taken this way)
WANDER_MAX_S = 1800.0        # a wandering step is short
WANDER_MOVE = (0.5, 2.0)     # the device's own power changed between two 5-minute means around the event by about the step: this share ...
WANDER_MOVE_ADD_W = 30.0     # ... of it up to this many times it plus 30 W
WANDER_SCORE = 0.3           # an event the library already guesses at this well is not taken (it may be the fridge)


def wander(events: list[dict], series_by_name: dict[str, dict[float, float]], done: set, lines_by_name: dict,
           no_wander: frozenset | set, blocked: frozenset | set) -> list[dict]:
    """Small short steps while a measured device that wanders is in use: its own power changes by about the size of the step
    around the time of the event, around a level far above its standby, and the step is on the phases it uses. A TV cabinet at
    250 W that goes to 330 W and back is the TV; a step that the library knows (a fridge), that the device's own power
    does not follow in size, that is on other phases or under 5 % of its level is left alone; chargers and cars never get one."""
    named = [e for e in events if e.get("named")]
    out: list[dict] = []
    for e in events:
        if e.get("named") or e["id"] in done or e["id"] in blocked or e.get("end") is None or (e.get("score") or 0.0) >= WANDER_SCORE:
            continue
        w, ph = total_w(e), phases(e)
        if not 20.0 <= w <= WANDER_MAX_EVENT or e["end"] - e["start"] > WANDER_MAX_S:
            continue
        b = e["start"] - e["start"] % BUCKET_S
        last = e["end"] - e["end"] % BUCKET_S
        fit = []
        for name, series in series_by_name.items():
            if name in no_wander or not lines_ok(lines_by_name.get(name), ph):
                continue
            around = [series.get(b + k * BUCKET_S) for k in range(-1, 3)]
            if series.get(b) is None or series.get(last) is None or any(v is None for v in around[1:3]):
                continue
            standby = min(series.values())
            lvl = min(series[b], series[last])          # in use during the whole event, not only next to it
            if lvl < max(WANDER_MIN_W, WANDER_STANDBY * standby) or not WANDER_MIN_SHARE * lvl <= w <= WANDER_SHARE * lvl:
                continue
            ts = [t for t in (b - BUCKET_S, b, last) if series.get(t) is not None and series.get(t + BUCKET_S) is not None]
            change = max((abs(series[t + BUCKET_S] - series[t]) for t in ts), default=0.0)
            if not WANDER_MOVE[0] * w <= change <= WANDER_MOVE[1] * w + WANDER_MOVE_ADD_W:
                continue
            fit.append(name)
        if len(fit) != 1:
            continue
        if any(abs(o["start"] - e["start"]) <= OTHER_NAME_S and phases(o) & ph for o in named):
            continue
        out.append({"id": e["id"], "name": fit[0], "device_w": None, "event_w": round(w),
                    "kwh": w * max(e["end"] - e["start"], 0.0) / 3.6e6,
                    "why": f"{fit[0]} was in use (far above its standby) and its own power changed by about the {round(w)} W step"})
    return out
