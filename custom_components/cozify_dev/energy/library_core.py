"""The pure part of the shared appliance library: what a signature file may contain.

Design: docs/SHARED_LIBRARY.md. No Home Assistant imports, so the same checks serve the integration (reading
the shared library, exporting a contribution) and any tool a maintainer writes around the files.

One shape is used for a contribution and for an entry of the shared library:

    {"type": "sauna_heater", "brand": "Example", "model": "X1", "phases": 3, "power_w": [2300, 2300, 2300],
     "reactive_ratio": 0.02, "duration_min": [5, 60], "n": 14, "meter": "phases"}

Only the type, brand, model and numbers; never a name, an id, a time, a room or an address.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

from .appliance_types import TYPES

# Where the shared library is read from: "owner/name" of the Cozify repository on GitHub. Empty on purpose:
# nothing is ever requested from the network until Cozify has published its library and set this.
LIBRARY_REPO = ""
LIBRARY_BRANCH = "main"
LIBRARY_PATH = "custom_components/cozify/energy/nilm/library/community.json"
RAW_URL = "https://raw.githubusercontent.com"

SCHEMA = 2                      # 2 adds the shape of the step (split, rise, rhythm), the trust behind it and where it came from
ACCEPTED = (1, 2)               # a library or a contribution of the first schema is still read
MIN_RUNS = 5                    # confirmed cycles behind a signature (docs/SHARED_LIBRARY.md)
MAX_BYTES = 1_000_000
MAX_ENTRIES = 5000
POWER_STEP = 50                 # W: the power per phase is rounded to this
POWER_RANGE = (10, 30000)      # a small compressor cycle of a freezer is about 30 W
MAX_MINUTES = 1440
METERS = ("phases", "total")
FIELDS = {"type", "brand", "model", "phases", "power_w", "reactive_ratio", "duration_min", "n", "meter", "approved"}
FIELDS_V2 = FIELDS | {"split", "rise_s", "rhythm", "elements", "hours", "homes", "source", "confidence", "n_trusted"}
SOURCES = ("documentation", "measured", "learned")
TOP_KEYS = {"schema", "signatures", "export_id", "version", "library_version", "models"}
MODEL_KEYS = {"type", "brand", "model", "source"}
MAX_MODELS = 500
_ID = re.compile(r"^[0-9a-f]{16}$")
_VERSION = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.\-+]{0,23}$")
REQUIRED = {"type", "phases", "power_w", "duration_min", "n", "meter"}

_TEXT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-_./+]*$")
_DIGITS = re.compile(r"\d{5,}")                                         # a serial number or a phone number
_SERIAL = re.compile(r"SN[ \-_./+]*[A-Z]\d{2}[ \-_./+]*\d{3,}", re.I)              # a Cozify serial number
_ADDRESS = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")


def library_url() -> str | None:
    """Where the shared library file is, or None while no repository is set."""
    if not LIBRARY_REPO:
        return None
    return f"{RAW_URL}/{LIBRARY_REPO}/{LIBRARY_BRANCH}/{LIBRARY_PATH}"


def clean_text(value: Any, limit: int = 40) -> str | None:
    """A brand or model that is safe to keep and to share: short and plain, never a link, an address, an
    e-mail, a serial number or a long number."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > limit or not _TEXT.match(text) or "://" in text:
        return None
    if _DIGITS.search(text) or _SERIAL.search(text) or _ADDRESS.search(text) or text.replace(" ", "").isdigit():
        return None
    return text


def clean_model(value: Any, limit: int = 40) -> str | None:
    """A model name for the list of models a home has: like clean_text, but a model number may have five or six digits
    (FN 28262) when it also has letters; never a long number, a serial, an address or a link."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > limit or not _TEXT.match(text) or "://" in text:
        return None
    if re.search(r"\d{7,}", text) or _SERIAL.search(text) or _ADDRESS.search(text) or not re.search(r"[A-Za-z]", text):
        return None
    return text


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def round_power(watts: float) -> int:
    step = 5 if watts < 100 else POWER_STEP            # a small load (a freezer, 38 W) is not rounded to 50
    return int(round(watts / step)) * step


def _extras(item: dict, out: dict, approved: bool) -> bool:
    """The fields of schema 2, each checked and rounded; False when one is outside its shape. Never a phase identity:
    the split is the shares sorted from the largest, so it says how the power divides, not which phase carries what."""
    if "split" in item:
        sp = item["split"]
        if not (isinstance(sp, list) and len(sp) == out["phases"] and all(_number(x) and 0 <= x <= 1 for x in sp)
                and abs(sum(sp) - 1.0) <= 0.06):
            return False
        out["split"] = sorted((round(x, 2) for x in sp), reverse=True)
    if "rise_s" in item:
        if not _number(item["rise_s"]) or not 0 <= item["rise_s"] <= 900:
            return False
        out["rise_s"] = round(item["rise_s"], 1)
    if "rhythm" in item:
        r = item["rhythm"]
        if not (isinstance(r, dict) and set(r) <= {"period_s", "duty", "pulses"} and r
                and all(_number(v) for v in r.values())):
            return False
        if not (0 <= r.get("period_s", 0) <= 86400 and 0 <= r.get("duty", 0) <= 1 and 0 <= r.get("pulses", 0) <= 1000):
            return False
        out["rhythm"] = {k: round(v, 2) for k, v in sorted(r.items())}
    if "elements" in item:
        if not isinstance(item["elements"], bool):
            return False
        out["elements"] = item["elements"]
    if "hours" in item:
        h = item["hours"]
        if not (isinstance(h, dict) and h and set(h) <= {"night", "day"} and all(_number(v) and 0 <= v <= 1 for v in h.values())):
            return False
        out["hours"] = {k: round(v, 2) for k, v in sorted(h.items())}       # a share of the use, never a time tied to a date
    if "homes" in item:
        if not approved or not isinstance(item["homes"], int) or isinstance(item["homes"], bool) or not 1 <= item["homes"] <= 10_000_000:
            return False                                # how many homes stand behind it is only said by a library file
        out["homes"] = item["homes"]
    if "source" in item:
        if item["source"] not in SOURCES or (item["source"] == "documentation" and not approved):
            return False
        out["source"] = item["source"]
    if "confidence" in item:
        if not _number(item["confidence"]) or not 0 <= item["confidence"] <= 1:
            return False
        out["confidence"] = round(item["confidence"], 2)
    if "n_trusted" in item:
        nt = item["n_trusted"]
        if not isinstance(nt, int) or isinstance(nt, bool) or not 0 <= nt <= out["n"]:
            return False
        out["n_trusted"] = nt
    return True


def validate_item(item: Any, approved: bool = False, v2: bool = True) -> dict | None:
    """One signature, checked key by key and in its rounded form; None when anything is outside the shape.
    `approved` (Cozify checked this entry itself: it is a fact, no number of homes needed) is only taken from a
    library file, never from a contribution."""
    if not isinstance(item, dict) or set(item) - (FIELDS_V2 if v2 else FIELDS) or REQUIRED - set(item):
        return None
    if "approved" in item and (not approved or item["approved"] is not True):
        return None
    kind = item["type"]
    if not isinstance(kind, str) or kind not in TYPES or kind == "other":
        return None
    phases, power, minutes, n = item["phases"], item["power_w"], item["duration_min"], item["n"]
    if phases not in (1, 3) or isinstance(phases, bool) or item["meter"] not in METERS:
        return None
    if item["meter"] == "total" and phases != 1:
        return None                                     # a total power has no phases to tell apart
    if not (isinstance(power, list) and len(power) == phases and all(_number(w) for w in power)):
        return None
    watts = sorted((round_power(w) for w in power), reverse=True)
    if not all(POWER_RANGE[0] <= w <= POWER_RANGE[1] for w in watts):
        return None
    if not (isinstance(minutes, list) and len(minutes) == 2 and all(_number(m) for m in minutes)):
        return None
    lo, hi = (int(round(m / 5.0)) * 5 for m in minutes)
    if not 0 <= lo <= hi <= MAX_MINUTES:
        return None
    if not isinstance(n, int) or isinstance(n, bool) or not MIN_RUNS <= n <= 1_000_000:
        return None
    out: dict = {"type": kind, "phases": phases, "power_w": watts, "duration_min": [lo, hi], "n": n,
                 "meter": item["meter"]}
    for key in ("brand", "model"):
        if key in item:
            text = clean_model(item[key]) if key == "model" else clean_text(item[key])
            if text is None:
                return None
            out[key] = text
    if "model" in out and "brand" not in out:
        return None                                     # a model alone is not a make
    if "approved" in item:
        out["approved"] = True
    if "reactive_ratio" in item:
        ratio = item["reactive_ratio"]
        if not _number(ratio) or not 0 <= ratio <= 2:
            return None
        out["reactive_ratio"] = round(ratio, 2)
    if not _extras(item, out, approved):
        return None
    return out


def validate_models(models: Any) -> list[dict] | None:
    """The models a home says it has, with no measurement: {"type", "brand", "model", "source": "user-reported"}. Only a
    plain type, brand and model; None when anything else is in an entry (no name the owner gave, no text, no number)."""
    if not isinstance(models, list) or len(models) > MAX_MODELS:
        return None
    out = []
    for m in models:
        if not isinstance(m, dict) or set(m) != MODEL_KEYS or m["source"] != "user-reported":
            return None
        kind = m["type"]
        if not isinstance(kind, str) or kind not in TYPES or kind == "other":
            return None
        brand, model = clean_text(m["brand"]), clean_model(m["model"])
        if brand is None or model is None:
            return None
        out.append({"type": kind, "brand": brand, "model": model, "source": "user-reported"})
    return out


def validate(data: Any, approved: bool = False) -> list[dict] | None:
    """The entries of a library file or of a contribution; None when the file is not acceptable. One entry
    that is wrong makes the whole file wrong: a file is taken as it is or not at all. Only known keys are allowed at
    the top of the file; an export id is 16 hex digits, a version short plain text."""
    if not isinstance(data, dict) or data.get("schema") not in ACCEPTED or set(data) - TOP_KEYS:
        return None
    if "export_id" in data and not (isinstance(data["export_id"], str) and _ID.match(data["export_id"])):
        return None
    if "version" in data and not (isinstance(data["version"], str) and _VERSION.match(data["version"])):
        return None
    if "library_version" in data and (not isinstance(data["library_version"], int) or isinstance(data["library_version"], bool)
                                      or not 0 <= data["library_version"] <= 10_000_000):
        return None
    items = data.get("signatures")
    if not isinstance(items, list) or len(items) > MAX_ENTRIES:
        return None
    if "models" in data and validate_models(data["models"]) is None:
        return None
    out = []
    for item in items:
        checked = validate_item(item, approved, v2=data["schema"] == 2)
        if checked is None:
            return None
        out.append(checked)
    return out


def pinned(body: bytes, sha256: str | None) -> bool:
    """A newer library file is taken only when its checksum is the one the release (or the index of the library)
    names for its version. No pin given: not accepted. Numbers only, no code is ever run from a file."""
    import hashlib
    return isinstance(sha256, str) and bool(re.fullmatch(r"[0-9a-f]{64}", sha256)) and \
        hashlib.sha256(bytes(body)).hexdigest() == sha256


def decode(body: bytes) -> list[dict] | None:
    """The entries of a downloaded or shipped file, or None when it is too big, not JSON or not acceptable."""
    if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_BYTES:
        return None
    try:
        return validate(json.loads(bytes(body).decode("utf-8")), approved=True)       # a library file, not a contribution
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None


def candidate(kind: str, brand: str | None, model: str | None, phases: int, watts: list[float],
              ratio: float | None, seconds: tuple[float, float], n: int, meter: str, split: list[float] | None = None,
              rise_s: float | None = None, n_trusted: int | None = None) -> dict | None:
    """The shareable form of one learned signature, or None when it is too thin or not safe to share. The result
    went through the same check as a file that is read, so an export is always a file the library accepts."""
    item: dict = {"type": kind, "phases": phases, "power_w": [w for w in watts],
                  "duration_min": [seconds[0] / 60.0, seconds[1] / 60.0], "n": n, "meter": meter}
    if brand:
        item["brand"] = brand
        if model:
            item["model"] = model
    if ratio is not None:
        item["reactive_ratio"] = ratio
    if split and phases == 3 and None not in split:
        item["split"] = list(split)
    if rise_s is not None:
        item["rise_s"] = rise_s
    if n_trusted is not None:
        item["n_trusted"] = n_trusted
        item["source"] = "learned"
    return validate_item(item)


def label(item: dict) -> str:
    """One entry as a line a person can read: for the preview of an export and for the report."""
    who = " ".join(x for x in (item.get("brand"), item.get("model")) if x)
    text = f"{who + ' ' if who else ''}({item['type'].replace('_', ' ')}): {item['phases']} phase(s), "
    return text + f"about {sum(item['power_w'])} W, {item['n']} runs"
