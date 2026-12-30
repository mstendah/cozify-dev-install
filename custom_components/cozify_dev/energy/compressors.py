"""Matching the small steady cycles found in the phase power (nilm/smallcycles.py) to the cooling appliances the home told about.

A fridge, a freezer or a wine cooler runs its compressor on and off all day, a step of 15 to 100 W, far below what the
event detector sees. When the household list has such an appliance and nothing is named after it yet, the cycle that fits
it best (its documented yearly energy when the model is known, else the usual range of its kind) becomes a proposed row
in the always-on list, with the evidence in one line. The owner confirms it (yes), removes it (no) or leaves it (not
sure); nothing is booked before a yes. Two appliances never get the same cycle, and one that fits two cycles about
equally is not proposed at all.
"""
from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable

# usual average watts of the compressor over a day, by kind (a room cooler than the test 25 C lowers it a little)
RANGE_W = {"fridge": (7.0, 30.0), "freezer": (18.0, 60.0), "wine_cooler": (5.0, 30.0)}
WINE = re.compile(r"\b(?:wine|vin|viini|wein|vino|winecooler)\b", re.I)
MIN_SCORE = 0.5
AMBIGUOUS = 0.25        # a second cycle this close in score: not sure which, so not proposed
HOURS_PER_YEAR = 8760.0


def kind_of(item: dict, model: dict | None) -> str | None:
    """fridge, freezer or wine_cooler for an appliance of the list, or None when it is not a cooling appliance."""
    text = f"{item.get('name') or ''} {item.get('description') or ''} {item.get('brand') or ''}"
    if WINE.search(text):
        return "wine_cooler"
    if model and model.get("kind") in ("fridge", "freezer"):
        return model["kind"]
    return {"refrigerator": "fridge", "freezer": "freezer"}.get(item.get("type") or "")


def expected_w(kind: str, model: dict | None) -> float | None:
    """The average watts the maker's yearly energy figure means, when the model is known and states it."""
    kwh = (model or {}).get("annual_kwh")
    return round(float(kwh) * 1000.0 / HOURS_PER_YEAR, 1) if kwh else None


def _score(kind: str, model: dict | None, cyc: dict) -> float:
    lo, hi = RANGE_W[kind]
    avg = cyc["avg_w"]
    exp = expected_w(kind, model)
    if exp:
        fit = 1.0 - abs(math.log(avg / exp)) / math.log(2.2)       # within a factor 2.2 of the documented average
    else:
        if not lo <= avg <= hi:
            return 0.0
        mid = math.sqrt(lo * hi)
        fit = 0.75 - 0.5 * abs(math.log(avg / mid)) / math.log(hi / lo)
    return max(0.0, fit) * (0.8 + 0.2 * min(1.0, cyc.get("regular", 0.5) / 0.6))


def rhythm_of(runs: list) -> dict | None:
    """How a fridge with its own temperature sensor runs: {"period_min", "on_min"} from its compressor runs [(start, end)]
    over the last days, or None when there are too few to say."""
    runs = sorted((float(s), float(e)) for s, e in runs if e > s)
    if len(runs) < 8:
        return None
    gaps = sorted((b[0] - a[0]) / 60.0 for a, b in zip(runs, runs[1:]) if 0 < b[0] - a[0] < 4 * 3600)
    lens = sorted((e - s) / 60.0 for s, e in runs)
    if len(gaps) < 6:
        return None
    return {"period_min": gaps[len(gaps) // 2], "on_min": lens[len(lens) // 2]}


def _distance(rhythm: dict, cyc: dict) -> float:
    return (abs(rhythm["period_min"] - cyc["period_min"]) / cyc["period_min"]
            + abs(rhythm["on_min"] - cyc["on_min"]) / max(cyc["on_min"], 1))


def sensor_cycles(rhythms: list[dict], cycles: list[dict]) -> list[dict]:
    """The cycle each sensor fridge runs at: the nearest one in period and on time, only when it is near enough and
    clearly nearer than the next one (two cycles of a home can have about the same period)."""
    out = []
    for r in rhythms or []:
        ranked = sorted(cycles, key=lambda c: _distance(r, c))
        if not ranked or _distance(r, ranked[0]) > 0.45:
            continue
        if len(ranked) > 1 and _distance(r, ranked[1]) - _distance(r, ranked[0]) < 0.15:
            continue
        if ranked[0] not in out:
            out.append(ranked[0])
    return out


def _phase_number(phase) -> int | None:
    """"p1" (the second power sensor of the meter) is phase 2 to the owner; anything else is not a phase number."""
    m = re.fullmatch(r"p(\d+)", str(phase or ""))
    return int(m.group(1)) + 1 if m else None


def _maker_source(model: dict | None) -> str | None:
    """Where the maker's figure comes from, in a few words (the first source named in the catalogue entry)."""
    src = str((model or {}).get("src") or "").split(";")[0].strip()
    return src[:90] or None


def evidence(kind: str, model: dict | None, k: dict, score: float, less: bool, phases: int, rivals: list[str]) -> dict:
    """The figures behind a suggestion, made once here so the page and the list show the same numbers: what the meter
    shows, what the maker says (when the model is known), else the usual range of the kind, and how sure this is."""
    avg = float(round(k["avg_w"]))            # the figures shown agree with each other: yearly kWh and the percent come from the shown watts
    out = {"kind": kind, "run_w": round(k["step_w"]), "year_kwh": round(avg * HOURS_PER_YEAR / 1000.0),
           "range_w": None, "in_range": None, "maker_kwh": None, "maker_src": None, "fit_pct": None,
           "sure": "possible" if less or score < 0.7 else "fits", "similar": rivals,
           "phase": _phase_number(k.get("phase")) if phases > 1 else None,
           "day_and_night": (k.get("seen") or 0) >= 0.8, "regular": (k.get("regular") or 0) >= 0.6}
    exp = expected_w(kind, model)
    if exp:
        out.update(maker_kwh=round(float(model["annual_kwh"]), 1), maker_src=_maker_source(model),
                   fit_pct=round(abs(avg - round(exp)) / round(exp) * 100.0))
    else:
        lo, hi = RANGE_W[kind]
        out.update(range_w=[round(lo), round(hi)], in_range=lo <= avg <= hi)
    return out


def matches_anchor(anchor: dict, cyc: dict, phases: int) -> bool:
    """The same cycle as one shown before: the same phase and about the same step and rhythm."""
    if not anchor:
        return False
    ph = _phase_number(cyc.get("phase")) if phases > 1 else None
    close = lambda a, b, tol: bool(a) and bool(b) and abs(float(a) - float(b)) <= tol * max(float(a), float(b))     # noqa: E731
    return (anchor.get("phase") == ph and close(anchor.get("step_w"), cyc.get("step_w"), 0.2)
            and close(anchor.get("period_min"), cyc.get("period_min"), 0.15) and close(anchor.get("on_min"), cyc.get("on_min"), 0.25))


def proposals(items: list[dict], cycles: list[dict], find_model: Callable[[str, str], dict | None],
              taken: set[str], rhythms: list[dict] | None = None, phases: int = 1, anchors: dict | None = None,
              diag: dict | None = None) -> list[dict]:
    """Rows for the always-on list: {"key", "kind", "name", "label", "watts", "low", "high", "state", "source"}.
    items: the household list; cycles: what smallcycles.detect found; taken: names that already have events or a meter.
    anchors: {name: the cycle shown for it before}: it keeps that cycle while it is still found. diag (filled in): per item of the
    list, why it has a row or not, and its best scores, so that a missing suggestion is never silent."""
    diag = diag if diag is not None else {}
    diag.clear()
    want = []
    by_name = {(i.get("name") or "").strip(): i for i in items}
    for i in items:
        name = (i.get("name") or "").strip()
        if not name or name in taken:
            continue
        text = " ".join(x for x in (i.get("brand"), i.get("model"), i.get("description"), name) if x)
        model = find_model("freezer", text) or find_model("fridge", text)
        kind = kind_of(i, model)
        if kind:
            want.append((name, kind, model))
    if not want or not cycles:
        for name, kind, _m in want:
            diag[name] = {"kind": kind, "why": "no small cycle found yet", "scores": []}
        return []
    # a fridge with its own temperature sensor is already counted from the sensor: the cycle that runs at the sensor's
    # rhythm is that fridge, and no other appliance of the list gets it (this is what tells a fridge from a wine cooler)
    mine = sensor_cycles(rhythms or [], cycles)
    cyc = [c for c in cycles if c not in mine]
    # An appliance that was proposed before keeps its cycle while that same cycle is still found: a cycle found later (a rival
    # or a new one on another phase) neither takes it nor blocks it. Only what has no such history is chosen below.
    held: list[tuple[tuple, dict]] = []
    for w in list(want):
        a = (anchors or {}).get(w[0])
        found = next((c for c in cyc if matches_anchor(a, c, phases)), None) if a and w[1] != "fridge" else None
        if found is not None:
            held.append((w, found))
            want.remove(w)
            cyc = [c for c in cyc if c is not found]
            diag[w[0]] = {"kind": w[1], "why": "kept: the cycle shown before is still found", "scores": [round(_score(w[1], w[2], found), 2)]}
    skip = len(mine)                    # that many fridges of the list are the sensor's: counted already, not proposed again
    keep = []
    for w in want:
        if w[1] == "fridge" and skip > 0:
            skip -= 1
            diag[w[0]] = {"kind": w[1], "why": "counted from its own temperature sensor", "scores": []}
            continue
        keep.append(w)
    want = keep
    rows = [_row(w, k, by_name, phases, score=_score(w[1], w[2], k)) for w, k in held]
    if not cyc or not want:
        for name, kind, _m in want:
            diag[name] = {"kind": kind, "why": "no cycle left for it", "scores": []}
        return rows
    table = [[_score(k, m, c) for c in cyc] for _, k, m in want]
    # each appliance gets its own cycle: the assignment with the highest total (at most 6 appliances are tried)
    best, best_sum = (), -1.0
    n = len(cyc)
    for pick in itertools.permutations(range(n), min(len(want), n)):
        total = sum(table[a][c] for a, c in enumerate(pick))
        if total > best_sum:
            best, best_sum = pick, total
    # two appliances that could swap cycles at almost no loss (a fridge and a wine cooler of about the same average) are
    # not told apart by this: neither is proposed
    unsure = set()
    for a1, a2 in itertools.combinations(range(len(best)), 2):
        c1, c2 = best[a1], best[a2]
        if table[a1][c1] + table[a2][c2] - (table[a1][c2] + table[a2][c1]) < AMBIGUOUS:
            unsure |= {a1, a2}
    for a, (name, kind, _m) in enumerate(want):
        top = sorted(table[a], reverse=True)[:2]
        diag[name] = {"kind": kind, "scores": [round(x, 2) for x in top], "why": ""}
    for a, c in enumerate(best):
        name, kind, model = want[a]
        score = table[a][c]
        if a in unsure:
            diag[name]["why"] = "another appliance of the list fits its cycle about as well (swap)"
            continue
        if score < MIN_SCORE:
            diag[name]["why"] = "its best cycle is outside the usual range"
            continue
        rivals = [table[a][o] for o in range(n) if o != c and o not in best]    # a cycle another appliance got is no rival
        close = bool(rivals) and max(rivals) >= score - AMBIGUOUS and max(rivals) >= MIN_SCORE
        k = cyc[c]
        similar = [want[o][0] for o in range(len(want)) if o != a and table[o][c] >= MIN_SCORE]      # fits this cycle too
        # two cycles fit about equally: the better fit is proposed, honestly as "possibly" (the owner's yes decides), not dropped
        rows.append(_row(want[a], k, by_name, phases, similar=similar, score=score, tie=close))
        diag[name]["why"] = "proposed as possibly: two cycles fit about equally" if close else "proposed"
    return rows


def _row(w: tuple, k: dict, by_name: dict, phases: int, similar=None, score: float | None = None, tie: bool = False) -> dict:
    """The proposed row of an appliance of the list for the cycle k."""
    name, kind, model = w
    similar = similar or []
    exp = expected_w(kind, model)
    line = (f"{name}: found in your meter, a small load that runs about {k['on_min']} minutes of every {k['period_min']}, "
            f"about {round(k['avg_w'])} W on average")
    if exp:
        line += f" (the maker's figure for this model is about {round(exp)} W)"
    less = (kind == "wine_cooler" and not exp) or tie
    return {"key": f"cycle:{re.sub(r'[^a-z0-9]+', '_', name.casefold()).strip('_')[:40]}", "kind": "fridge_freezer",
            "name": name, "label": ("Possibly: " if less else "Probably: ") + line + ".",
            "found": {"on_min": k["on_min"], "period_min": k["period_min"], "avg_w": round(k["avg_w"]),
                      "maker_w": round(exp) if exp else None, "model": " ".join(
                          x for x in ((model or {}).get("brand"), (model or {}).get("model")) if x) or None,
                      "less_sure": less, "step_w": k["step_w"], "starts": k.get("starts"),
                      "brand": by_name.get(name, {}).get("brand") or None,
                      "model_name": by_name.get(name, {}).get("model") or None,
                      "type": by_name.get(name, {}).get("type") or None,
                      **evidence(kind, model, k, score, less, phases, similar)}, "watts": round(k["avg_w"], 1),
            "low": None, "high": None, "state": "proposed", "source": "meter"}
