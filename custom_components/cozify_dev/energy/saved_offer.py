"""A recognised starter name offered under the owner's own name for the same kind of appliance.

When the household list has exactly one appliance of a fixed-power kind (a microwave, a toaster, a kettle, ...) and the
starter library guesses that kind ("Microwave oven") for unnamed events, the guess is shown and counted under the name
the owner gave their own appliance. Nothing is named by this alone: an unnamed event still waits for the owner's tap
in "What was this?" (the saved name is the first thing offered), and what the library already named by itself is
shown under the owner's name instead of a second appliance.
"""
from __future__ import annotations

from .appliance_types import KIND_TYPE

# fixed-power kinds: a heater that changes level (hob, oven) or a load with many shapes is left to the owner
ALIAS_KINDS = frozenset({"microwave", "coffee_machine", "dishwasher", "washer", "dryer"})
BUILT_IN = ("seed", "community")


def saved_alias(items: list[dict], sigs) -> dict[str, str]:
    """{starter name: the owner's own name} for each kind the household list has exactly one appliance of."""
    by_type: dict[str, list[str]] = {}
    for i in items:
        name = (i.get("name") or "").strip()
        if name and i.get("type"):
            by_type.setdefault(i["type"], []).append(name)
    out: dict[str, str] = {}
    for sig in sigs:
        if sig.source not in BUILT_IN or sig.kind not in ALIAS_KINDS or sig.id.startswith(("desc:", "model:")):
            continue
        mine = by_type.get(KIND_TYPE.get(sig.kind, ""), [])
        if len(mine) == 1 and mine[0] != sig.name:
            out[sig.name] = mine[0]
    return out
