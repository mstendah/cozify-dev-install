"""The library that ships with every build, in the one versioned format of the shared library (schema 2).

Three sources are read together and none is changed: `nilm/library/models.json` (brand and model facts from the
manufacturers' documents), `nilm/library/community.json` (entries from many homes, baked in at release time) and,
when the owner switched the pull on and a newer file was read, that file (library_sync.py). This module only builds
the unified view and the merge: the starting signatures that recognition uses are still made by nilm/signatures.py
from seed.json and models.json, so nothing about the current use changes.

Numbers only: an entry never contains text that is run or followed; a file that is not exactly the format is dropped.
"""
from __future__ import annotations

import json
from typing import Any

from . import library_core as core
from .appliance_types import KIND_TYPE
from .nilm.signatures import LIB_DIR


def model_entries() -> list[dict]:
    """models.json as entries: type, brand, model, power per phase, the element step and the source (documentation)."""
    try:
        models = json.loads((LIB_DIR / "models.json").read_text(encoding="utf-8")).get("models", [])
    except (OSError, ValueError):
        return []
    out: list[dict] = []
    for m in models:
        kind = KIND_TYPE.get(m.get("kind"))
        phases, watts = m.get("phases"), m.get("power_w")
        if kind is None or phases not in (1, 3) or not isinstance(watts, (int, float)):
            continue
        item: dict[str, Any] = {"type": kind, "brand": m.get("brand"), "model": m.get("model"), "phases": phases,
                                "power_w": [watts / phases] * phases, "duration_min": [0, 0], "n": core.MIN_RUNS,
                                "meter": "phases" if phases == 3 else "total", "source": "documentation",
                                "confidence": 0.9 if m.get("confirmed") == "exact" else 0.6}
        if phases == 3:
            item["split"] = [round(1 / 3, 2)] * 2 + [round(1 - 2 * round(1 / 3, 2), 2)]
        if "elements" in m:
            item["elements"] = bool(m["elements"])
        out.append(item)
    return out


def bundled() -> list[dict]:
    """The checked entries that ship: documented models and the community file."""
    from .library_sync import shipped_entries
    entries = [e for e in (core.validate_item(i, approved=True) for i in model_entries()) if e]     # one by one: a
    return entries + shipped_entries()                                                             # bad row never hides the rest


def _key(item: dict) -> tuple:
    return (item["type"], item.get("brand"), item.get("model"), item["phases"], item["meter"],
            round(sum(item["power_w"]) / 500))


def merge(base: list[dict], newer: list[dict]) -> list[dict]:
    """The newer library on top of the bundled one: an entry of the same type, brand, model, phases and power class
    is replaced (the newer file knows more homes), anything else is added. The bundled entries stay when the newer
    file leaves them out, so a file can add and correct but never remove what ships."""
    out = {_key(i): i for i in base}
    for item in newer:
        old = out.get(_key(item))
        if old is not None and old.get("source") == "documentation" and item.get("source") != "documentation" \
                and not item.get("homes"):
            continue                    # a documented figure is not replaced by a single home's measurement
        out[_key(item)] = item
    return list(out.values())


def update_from(body: bytes, sha256: str | None, have_version: int = 0) -> tuple[list[dict], int] | None:
    """A newer library file: (entries, its version) when the checksum named for it matches, the size is in the limit,
    every entry is in the format and the version is newer than the one in use; else None. Nothing is run or fetched."""
    if not core.pinned(body, sha256):
        return None
    entries = core.decode(body)
    if entries is None:
        return None
    version = json.loads(bytes(body).decode("utf-8")).get("library_version", 0)
    return (entries, version) if version > have_version else None
