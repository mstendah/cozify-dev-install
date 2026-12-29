"""Small steady cycles in the phase power: the compressor of a fridge, a freezer or a wine cooler.

Such a load steps the meter by 15 to 100 W, on and off, again and again at an even rhythm. The event detector starts at
80 W, so these never become events; they sit inside the always-on floor. This finds them in the phase series
(pure Python, no numpy, to be run in an executor): for each phase it pairs the up and down steps of one size, and when
the steps come back at one period (and their on time is one length) it reports the cycle with its watts, on and off
minutes and the energy it explains. Nothing is named here: `compressors.py` matches the cycles to appliances.
"""
from __future__ import annotations

from collections.abc import Sequence
from statistics import median

GRID_S = 10.0
EDGE_W = 15.0               # the smallest step looked at
BAND_W = 10.0               # steps within one band are one size of step
MIN_HOURS = 30.0            # less than this is too little to see a rhythm of an hour
PERIOD_BIN_MIN = 4.0
ON_BIN_MIN = 3.0
MAX_PERIOD_MIN = 240.0


def _grid(points: Sequence[tuple[float, float]]) -> tuple[float, list[float]]:
    """The change points forward-filled onto a 10 s grid: (first time, values)."""
    pts = sorted((float(t), float(w)) for t, w in points if t is not None and w is not None)
    if len(pts) < 50:
        return 0.0, []
    t0, t1 = pts[0][0], pts[-1][0]
    n = int((t1 - t0) / GRID_S)
    out, j, cur = [], 0, pts[0][1]
    for i in range(n):
        t = t0 + i * GRID_S
        while j < len(pts) and pts[j][0] <= t:
            cur = pts[j][1]
            j += 1
        out.append(cur)
    return t0, out


def _edges(values: list[float], t0: float) -> list[tuple[float, float]]:
    """The steps (time, watts): a change over about 30 s, grouped while it goes on in one direction."""
    n = len(values)
    if n < 20:
        return []
    step = [0.0] * n
    for i in range(3, n - 3):
        step[i] = median(values[i:i + 3]) - median(values[i - 3:i])
    out: list[tuple[float, float]] = []
    i = 3
    while i < n - 3:
        if abs(step[i]) >= EDGE_W:
            j = i
            while j + 1 < n - 3 and (step[j + 1] > 0) == (step[i] > 0) and abs(step[j + 1]) >= 10:
                j += 1
            k = max(range(i, j + 1), key=lambda x: abs(step[x]))
            out.append((t0 + k * GRID_S, median(values[j + 1:j + 4]) - median(values[i - 3:i])))
            i = j + 1
        else:
            i += 1
    return out


def _peak(hist: list[int]) -> tuple[int, int]:
    best = max(range(len(hist)), key=lambda k: hist[k]) if hist else 0
    return best, (hist[best] if hist else 0)


def _band_cycle(ups: list[float], downs: list[float], mags: list[float], hours: float) -> dict | None:
    if len(ups) < 8 or len(downs) < 6:
        return None
    nbin = int(MAX_PERIOD_MIN / PERIOD_BIN_MIN)
    per = [0] * nbin
    for a in ups:
        for b in ups:
            d = (b - a) / 60.0
            if 10.0 < d < MAX_PERIOD_MIN:
                per[int(d / PERIOD_BIN_MIN)] += 1
    k, count = _peak(per)
    if count < 8:
        return None
    period = (k + 0.5) * PERIOD_BIN_MIN
    # a regular rhythm has its multiples too: the same peak at twice the period
    k2 = min(nbin - 1, int(2 * period / PERIOD_BIN_MIN))
    multiples = count + max(per[max(0, k2 - 1):k2 + 2])
    if multiples < 0.4 * len(ups):
        return None
    onbins = [0] * int(150 / ON_BIN_MIN)
    for a in ups:
        for b in downs:
            d = (b - a) / 60.0
            if 3.0 < d < 150.0:
                onbins[int(d / ON_BIN_MIN)] += 1
    ok, ocount = _peak(onbins)
    on = (ok + 0.5) * ON_BIN_MIN
    if ocount < 6 or not 0.1 <= on / period <= 0.95:
        return None
    step_w = median(mags)
    duty = on / period
    seen = len(ups) / max(hours * 60.0 / period, 1.0)       # how many of the expected starts were seen
    if seen < 0.4:
        return None
    avg_w = step_w * duty
    return {"step_w": round(step_w, 1), "period_min": round(period), "on_min": round(on), "off_min": round(period - on),
            "duty": round(duty, 2), "avg_w": round(avg_w, 1), "kwh_per_day": round(avg_w * 24 / 1000.0, 2),
            "starts": len(ups), "seen": round(min(seen, 1.0), 2), "regular": round(min(1.0, multiples / max(len(ups), 1)), 2)}


def _same(a: dict, b: dict) -> bool:
    return (a["phase"] == b["phase"] and abs(a["step_w"] - b["step_w"]) <= 6
            and abs(a["period_min"] - b["period_min"]) <= 0.15 * max(a["period_min"], b["period_min"]))


def detect(series: dict[str, Sequence[tuple[float, float]]]) -> list[dict]:
    """The cycles that show in the whole series and in both halves of it (a rhythm that only some hours have is not one)."""
    whole = _detect(series)
    if not whole:
        return []
    cut = {}
    for phase, points in series.items():
        pts = sorted(p for p in points if p[0] is not None and p[1] is not None)
        cut[phase] = pts[len(pts) // 2][0] if pts else 0.0
    first = _detect({k: [p for p in v if p[0] < cut[k]] for k, v in series.items()})
    second = _detect({k: [p for p in v if p[0] >= cut[k]] for k, v in series.items()})
    return [c for c in whole if any(_same(c, x) for x in first) and any(_same(c, x) for x in second)]


def _detect(series: dict[str, Sequence[tuple[float, float]]]) -> list[dict]:
    """The cycles found: {"phase", "step_w", "period_min", "on_min", "off_min", "duty", "avg_w", "kwh_per_day", ...}.
    series: {phase: [(time, watts)]} change points of the net power of each phase, a few days of them."""
    found: list[dict] = []
    for phase, points in series.items():
        t0, values = _grid(points)
        hours = len(values) * GRID_S / 3600.0
        if hours < MIN_HOURS / 2:
            continue
        edges = _edges(values, t0)
        mine: list[dict] = []
        lo = 15.0
        while lo <= 90.0:
            band = (lo, lo + BAND_W)
            ups = [(t, m) for t, m in edges if band[0] <= m <= band[1]]
            downs = [t for t, m in edges if band[0] <= -m <= band[1]]
            cyc = _band_cycle([t for t, _ in ups], downs, [m for _, m in ups], hours)
            if cyc:
                cyc["phase"] = phase
                mine.append(cyc)
            lo += 3.0
        mine.sort(key=lambda c: (-c["regular"], -c["starts"]))
        kept: list[dict] = []
        for c in mine:      # neighbouring bands see the same cycle: keep the most regular one of a size and rhythm
            if all(abs(c["step_w"] - k["step_w"]) > 7 or abs(c["period_min"] - k["period_min"]) > 0.15 * k["period_min"] for k in kept):
                kept.append(c)
        found += kept
    return sorted(found, key=lambda c: (c["phase"], c["step_w"]))
