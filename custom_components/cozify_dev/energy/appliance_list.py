"""The one list of the home's appliances, kept in a learning's options.

Each item: type (appliance_types.TYPES), name, brand, model, description, count. Two sources fill it: the
household questions (an item with `household`: its kind) and what the user describes or names (the others).
The older options `household_models` and `described` are read while the list is not there, and are left in
place as they were.

A brand and model are taken out of free text only when certain: a known brand at the start of the text. The
text is otherwise kept whole as the description.
"""
from __future__ import annotations

import re

from .appliance_types import KIND_TYPE, TYPE_KEY_SET
from .describe import DESCRIBED, _words, text_of
from .household import HAVE, MODELS
from .nilm.signatures import _norm, load_models

APPLIANCES = "appliances"       # option: the list
OLD_KEYS = (MODELS, DESCRIBED)
MAX_COUNT = 99

# the household kinds (household.KINDS): their type and the English name of an item made from the question
_HOUSEHOLD = {
    "ev": ("ev_charger", "Electric car charger"), "sauna": ("sauna_heater", "Electric sauna heater"),
    "air_heat_pump": ("air_heat_pump", "Air heat pump"), "water_heater": ("water_heater", "Water heater"),
    "floor_heating": ("floor_heating", "Floor heating"), "car_heater": ("other", "Car heater"),
    "dishwasher": ("dishwasher", "Dishwasher"), "washer": ("washing_machine", "Washing machine"),
    "dryer": ("tumble_dryer", "Tumble dryer"),
}
_COUNT = re.compile(r"^(\d{1,2})\s*(?:x|×|\*)\s+(?=\S)", re.IGNORECASE)
_RATING = re.compile(r"(?<![\w-])\d+(?:[.,]\d+)?\s?(?:w|kw|v|a|kg|l|cm|mm|m2|h|min|hz|kwh)(?![\w-])", re.IGNORECASE)
_YEAR = re.compile(r"(?<![\w-])(?:19|20)\d\d(?![\w-])")


def load() -> None:
    """Read the catalogue and word lists once (call in an executor)."""
    load_models()
    _words()


def _brands() -> list[str]:
    known = {m["brand"] for m in load_models() if m.get("brand")} | set(_words().get("brands") or [])
    return sorted(known, key=len, reverse=True)


def _starts(text: str, word: str) -> bool:
    return text.lower().startswith(word.lower()) and re.match(r"$|[\s,.;:()]", text[len(word):]) is not None


def _model_at(brand: str, after: str) -> str:
    """The model right after the brand, or "" when that is not certain."""
    if re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", after, re.IGNORECASE):
        return ""                   # the brand again: more than one unit is named
    names = [n for m in load_models() if m.get("brand") == brand for n in (m["model"], *m.get("aliases", []))]
    for name in sorted(names, key=len, reverse=True):
        # "Acme Nova" of "Acme Nova X9" would be half a model
        if _starts(after, name) and not re.match(r"\s+[\w-]*\d", after[len(name):]):
            return after[:len(name)]
    words = re.split(r"[.,;:(\n]| - ", after, maxsplit=1)[0].split()
    if not 1 <= len(words) <= 4 or not any(c.isdigit() for c in words[-1]) and not words[-1].isupper():
        return ""
    for i, word in enumerate(words):
        series = i == 0 and len(words) == 2 and word.istitle()
        if not (any(c.isdigit() for c in word) or word.isupper() or series):
            return ""
    found = " ".join(words)
    if found.isdigit() or _RATING.search(found) or _YEAR.search(found) or not any(c.isdigit() for c in found):
        return ""                   # a rating, a size, a year or a bare number
    return found


def parse(text: str) -> dict:
    """{"brand", "model", "description", "count"} of a free text such as "2 x Acme X-1, in the evenings".
    The description is empty only when the brand and model say all the text said."""
    text = (text or "").strip()
    count, rest = 1, text
    if (found := _COUNT.match(text)) and not _RATING.match(text[found.end():]):   # not "3 x 16 A"
        count, rest = max(1, int(found.group(1))), text[found.end():]
    brand = model = ""
    for known in _brands():
        if _starts(rest, known):
            brand = known
            after = rest[len(known):].strip()
            model = _model_at(known, after)
            break
    said = f"{brand} {model}".strip()
    whole = bool(model) and _norm(rest) == _norm(said)
    return {"brand": brand, "model": model, "description": "" if whole else text, "count": count}


def _item(kind: str, name: str, brand: str = "", model: str = "", description: str = "", count: int = 1, **more) -> dict:
    return {"type": kind, "name": name, "brand": brand, "model": model, "description": description,
            "count": count, **more}


def guessed_type(name: str, text: str) -> str:
    from .appliance_types import TYPE_KIND
    from .describe import understand
    from .naming import guess_type
    from .household import SEED_KIND

    got = understand(name, text)
    if got["model"] and got["model"].get("kind") in KIND_TYPE:
        return KIND_TYPE[got["model"]["kind"]]
    for guess in (guess_type(name), KIND_TYPE.get(SEED_KIND.get(got["base"] or "")), guess_type(text)):
        if guess in TYPE_KEY_SET and guess != "other":
            return guess
    return "other"


def guessed_item(name: str, brand: str = "", model: str = "", text: str = "") -> dict:
    """An item for an appliance the user told about by name (brand, model and a free text are optional)."""
    return _item(guessed_type(name, text), name, brand, model, text)


def household_item(kind: str, text: str = "") -> dict:
    """The item of one of the household questions, from what was typed under it."""
    type_, name = _HOUSEHOLD.get(kind, ("other", kind))
    return _item(type_, name, household=kind, **parse(text))


def described_item(old: dict) -> dict:
    """An item of the older `described` option: {name, text, sometimes type, brand, model, ai}."""
    name = (old.get("name") or "").strip()
    text = (old.get("text") or "").strip()
    brand = (old.get("brand") or "").strip()
    model = (old.get("model") or "").strip()
    count = 1
    if brand:                       # the model field used to hold "brand model"
        if _starts(model, brand):
            model = model[len(brand):].strip()
        description = text
    elif model:                     # "brand and model" typed in one field
        got = parse(model)
        brand, model, count = got["brand"], got["model"], got["count"]
        if not (brand and model):
            brand, model = "", (old.get("model") or "").strip()
        description = text
    else:
        got = parse(text)
        brand, model, count, description = got["brand"], got["model"], got["count"], got["description"]
    kind = (old.get("type") or "").strip() or guessed_type(name, " ".join(x for x in (brand, model, text) if x))
    item = _item(kind, name, brand, model, description, count)
    if old.get("ai"):
        item["ai"] = old["ai"]
    return item


def from_old(options) -> list[dict]:
    """The list the two older options make. Every entry of both becomes one item."""
    out = [household_item(kind, text) for kind, text in (options.get(MODELS) or {}).items() if (text or "").strip()]
    return out + [described_item(d) for d in options.get(DESCRIBED) or []]


def items(options) -> list[dict]:
    """The appliances of a learning's options (copies)."""
    found = options.get(APPLIANCES)
    return [dict(i) for i in found] if found is not None else from_old(options)


def described(options) -> list[dict]:
    """The items the user described or named: all but the household questions' ones nothing more was told about."""
    return [i for i in items(options) if not i.get("household") or i.get("told")]


def shown(item: dict) -> str:
    """The one "brand and model" line of the household card."""
    if item.get("model"):
        line = " ".join(x for x in (item.get("brand"), item["model"]) if x)
    else:
        line = item.get("description") or item.get("brand") or ""
    count = item.get("count") or 1
    return f"{count} x {line}" if line and count > 1 and not _COUNT.match(line) else line


def models(options) -> dict[str, str]:
    """{kind: the line shown} of the household questions' items."""
    return {i["household"]: shown(i) for i in items(options) if i.get("household") and shown(i)}


def model_texts(options) -> dict[str, str]:
    """{kind: the whole text} of the household questions' items, for the learning."""
    return {i["household"]: text_of(i) for i in items(options) if i.get("household") and text_of(i)}


def _relined(old: dict, line: str) -> dict:
    """A household item whose brand and model line was changed: the rest of what was told stays."""
    new = household_item(old["household"], line)
    told, was = old.get("description") or "", shown(old)
    if told.lower().startswith(was.lower()):
        told = told[len(was):].strip(" ,.;:-")
    if told and _norm(told) not in _norm(line):
        new["description"] = f"{new['description'] or line}. {told}"
    if old.get("told"):
        new["told"] = True
    return new


def with_household(options, have: list[str], typed: dict[str, str]) -> list[dict]:
    """The list after the household questions were answered. An unchanged line keeps its item as it was; a
    kind the home no longer has, or whose line was cleared, loses its item."""
    now = items(options)
    out = [i for i in now if not i.get("household")]
    before = {i["household"]: i for i in now if i.get("household")}
    made = []
    for kind in have:
        line = (typed.get(kind) or "").strip()
        if not line:
            continue
        old = before.get(kind)
        if old is None:
            made.append(household_item(kind, line))
        elif shown(old) == line:
            made.append(old)
        else:
            made.append(_relined(old, line))
    return made + out


def merged(current: dict, other: dict) -> dict:
    """Options `current` over `other` with neither list of appliances lost (entries joined together)."""
    out = {**other, **current}
    if not any(APPLIANCES in o or any(k in o for k in OLD_KEYS) for o in (other,)):
        return out
    have = items(current)
    seen = {(i.get("household") or "", i["name"].lower()) for i in have}
    have += [i for i in items(other) if (i.get("household") or "", i["name"].lower()) not in seen]
    out[APPLIANCES] = have
    return out


def migrated(options: dict) -> dict:
    """The options with the list made from the older two, which stay as they are."""
    if APPLIANCES in options or not any(k in options for k in OLD_KEYS):
        return dict(options)
    return {**options, APPLIANCES: from_old(options)}


def public(options) -> list[dict]:
    """The list as the action and the sensor give it: also what the home was said to have with nothing told
    about it, unless an appliance of that type is already listed."""
    keys = ("type", "name", "brand", "model", "description", "count")
    found = items(options)
    kinds = {i.get("household") for i in found}
    types = {i["type"] for i in found} - {"other"}
    found += [household_item(k) for k in options.get(HAVE) or []
              if k in _HOUSEHOLD and k not in kinds and _HOUSEHOLD[k][0] not in types]
    return [{k: i.get(k, 1 if k == "count" else "") for k in keys} for i in found]
