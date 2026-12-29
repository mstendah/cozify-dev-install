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


def proposals(items: list[dict], cycles: list[dict], find_model: Callable[[str, str], dict | None],
              taken: set[str]) -> list[dict]:
    """Rows for the always-on list: {"key", "kind", "name", "label", "watts", "low", "high", "state", "source"}.
    items: the household list; cycles: what smallcycles.detect found; taken: names that already have events or a meter."""
    want = []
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
        return []
    cyc = list(cycles)
    table = [[_score(k, m, c) for c in cyc] for _, k, m in want]
    # each appliance gets its own cycle: the assignment with the highest total (at most 6 appliances are tried)
    best, best_sum = (), -1.0
    n = len(cyc)
    for pick in itertools.permutations(range(n), min(len(want), n)):
        total = sum(table[a][c] for a, c in enumerate(pick))
        if total > best_sum:
            best, best_sum = pick, total
    rows = []
    for a, c in enumerate(best):
        name, kind, model = want[a]
        score = table[a][c]
        rivals = [table[a][o] for o in range(n) if o != c]
        if score < MIN_SCORE or (rivals and max(rivals) >= score - AMBIGUOUS and max(rivals) >= MIN_SCORE):
            continue
        k = cyc[c]
        exp = expected_w(kind, model)
        line = f"{name}: found in your meter, a small load that runs about {k['on_min']} minutes of every {k['period_min']}, about {round(k['avg_w'])} W on average"
        if exp:
            line += f" (the maker's figure for this model is about {round(exp)} W)"
        rows.append({"key": f"cycle:{re.sub(r'[^a-z0-9]+', '_', name.casefold()).strip('_')[:40]}", "kind": "fridge_freezer",
                     "name": name, "label": line + ". Right?", "watts": round(k["avg_w"], 1),
                     "low": None, "high": None, "state": "proposed", "source": "meter"})
    return rows
