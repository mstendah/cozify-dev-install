"""Contribute learned signatures to the shared library: a file the user makes on purpose and attaches to a pull
request. Design: docs/SHARED_LIBRARY.md.

Nothing is sent from here, ever: there is no network write and no token. The action `export_signatures` only
builds the file and offers it behind the same signed, half-hour link as the problem report. What the file
contains is, per learned appliance, its type, its brand and model when the user wrote them, and the rounded
numbers of its signature (library_core.py). Never the name the user gave, a room, an id, a time, an address or any
text the user wrote about the home. The user reads the preview, and the file, before attaching it.
"""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from . import household, library_core as core
from .appliance_types import TYPE_KEY_SET, TYPE_KIND
from .const import DOMAIN
from .naming import guess_type

FILE_PREFIX = "cozify-signatures-"
SHARE_LEARNED = "share_learned_anonymously"       # option of a meter's appliance learning, off by default
MIN_TRUSTED = 3                                   # of a signature's examples, this many named while the event ran


def integration_version() -> str:
    try:
        v = json.loads((Path(__file__).parent.parent / "manifest.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        v = None
    return v if isinstance(v, str) and core._VERSION.match(v) else "0"


def _absent_kinds(options: dict) -> set[str]:
    """Kinds of appliance the household said it does not have: they are not contributed."""
    if household.HAVE not in options:
        return set()
    have = set(options.get(household.HAVE) or [])
    if options.get(household.HEATING) == "heat_pump":
        have.add("air_heat_pump")
    return set(household.KINDS) - have


def candidates(rt) -> tuple[list[dict], dict[str, int]]:
    """(entries, how many were left out and why) from the signatures learned from the user's own labels."""
    options = rt.entry.options
    absent = _absent_kinds(options)
    blind = bool(rt.engine.library.blind)
    out: list[dict] = []
    left = {"too_few_runs": 0, "no_type": 0, "phases": 0, "not_in_household": 0, "not_shareable": 0, "not_timed": 0}
    trusted = rt.store.trusted_counts()
    for row in rt.store.personal_rows():
        if row["n"] < core.MIN_RUNS:
            left["too_few_runs"] += 1
            continue
        if trusted.get(row["name"], 0) < MIN_TRUSTED:
            left["not_timed"] += 1             # only what the owner named while it ran (trust level 1-2) is shared
            continue
        details = rt.details_of(row["name"])
        kind = details["type"] if details["type"] in TYPE_KEY_SET else guess_type(row["name"])
        if kind == "other" or kind not in TYPE_KEY_SET:
            left["no_type"] += 1
            continue
        if TYPE_KIND.get(kind) in absent:
            left["not_in_household"] += 1
            continue
        if row["phases"] not in (1, 3):
            left["phases"] += 1
            continue
        total = float(row["power_w"])
        shares = [row["s1"], row["s2"], row["s3"]]
        if row["phases"] == 3:
            shares = [1 / 3] * 3 if None in shares else shares
            watts = [total * s for s in shares]
        else:
            watts = [total]
        split = sorted(shares, reverse=True) if row["phases"] == 3 and None not in shares else None   # never which phase
        numbers = (row["phases"], watts, row["q_ratio"], (row["dur_min"], row["dur_max"]), row["n"],
                   "total" if blind else "phases", split, row.get("rise"), min(trusted.get(row["name"], 0), row["n"]))
        item = core.candidate(kind, details["make"], details["model"], *numbers)
        if item is None and (details["make"] or details["model"]):
            item = core.candidate(kind, None, None, *numbers)           # unusable brand or model text: numbers only
        if item is None:
            left["not_shareable"] += 1
            continue
        out.append(item)
    out.extend(cycle_entries(rt))
    return out, left


def cycle_entries(rt) -> list[dict]:
    """A small load the owner confirmed as one of their saved appliances (a freezer found in the meter): the measured step,
    on time and rhythm with the brand and model of that appliance. Only a confirmed row with a brand and a model of its own."""
    out = []
    for row in rt.always_on_rows():
        fd = row.get("found") or {}
        if row.get("source") != "meter" or row.get("state") != "confirmed" or not fd.get("brand") or not fd.get("model_name"):
            continue
        kind = fd.get("type")
        if kind not in TYPE_KEY_SET or kind == "other" or not fd.get("starts") or not fd.get("step_w"):
            continue
        brand, model = core.clean_text(fd["brand"]), core.clean_model(fd["model_name"])
        if not brand or not model:
            continue
        item = {"type": kind, "brand": brand, "model": model, "phases": 1, "power_w": [fd["step_w"]],
                "duration_min": [fd["on_min"], fd["on_min"]], "n": int(fd["starts"]), "meter": "total",
                "rhythm": {"period_s": fd["period_min"] * 60, "duty": round(fd["on_min"] / max(fd["period_min"], 1), 2)},
                "source": "measured"}
        clean = core.validate_item(item)
        if clean:
            out.append(clean)
    return out


def _brand_model(item: dict) -> tuple[str, str]:
    """The brand and the model of a saved appliance: its own two fields, and when one is missing the text it was saved with
    ("Miele K 28202 D", "fridge: Miele K 28202 D (385 l)") read for a known brand followed by a model."""
    from .appliance_list import _brands, parse

    brand, model = (item.get("brand") or "").strip(), (item.get("model") or "").strip()
    if brand and model:
        return brand, model
    text = " ".join(x for x in (brand, model, item.get("description"), item.get("name")) if x)
    for known in _brands():
        for m in re.finditer(r"(?<!\w)" + re.escape(known) + r"(?!\w)", text, re.IGNORECASE):
            got = parse(text[m.start():])
            if got["brand"] and got["model"]:
                return got["brand"], got["model"]
    return brand, model


def models_report(rt) -> tuple[list[dict], list[dict]]:
    """(models, left out). A model is a saved appliance with a type, a brand and a model, as the home says it has it (no
    measurement): {"type", "brand", "model", "source": "user-reported"}. The local library record of this home IS the
    household list (it is updated the moment an appliance is saved); this is its shareable form. Never the name the owner
    gave, the description or anything else they wrote. Each appliance that is not in it is said with a plain reason for the
    owner's own preview: [{"name", "why"}], why one of no_type, no_brand, no_model, unusable_model, unusable_brand, same."""
    from .appliance_list import items

    seen, out, left = set(), [], []
    # the household list, and then the appliances the learning knows (named, measured, recognised): what the owner typed in their
    # Edit form (type, make, model) is read through details_of, so both places feed the library; the same checks, de-duplicated
    cands = list(items(rt.entry.options))
    by_name = {(c.get("name") or "").strip().casefold(): c for c in cands}
    details = getattr(rt, "details_of", None)
    for name in sorted(getattr(rt, "appliances", lambda: {})() or []):
        if details is None:
            break
        try:
            got = details(name)
        except Exception:                                   # noqa: BLE001 - one odd appliance must not hide the others
            continue
        if not got or not (got.get("make") or got.get("model")):
            continue
        have = by_name.get(name.strip().casefold())
        if have is None:
            cands.append({"type": got.get("type") or "other", "name": name, "brand": got.get("make") or "", "model": got.get("model") or ""})
        elif not (have.get("brand") and have.get("model")):          # the list has the appliance without its make or model: the Edit form's fill it in
            have["brand"] = have.get("brand") or got.get("make") or ""
            have["model"] = have.get("model") or got.get("model") or ""
            if have.get("type") in (None, "", "other") and got.get("type"):
                have["type"] = got["type"]
    for i in cands:
        name = (i.get("name") or i.get("type") or "").strip()[:40]
        kind = i.get("type")
        if kind not in TYPE_KEY_SET or kind == "other":
            left.append({"name": name, "why": "no_type"})
            continue
        brand, model = _brand_model(i)
        if not brand and not model:
            left.append({"name": name, "why": "no_model"})
            continue
        if not brand:
            left.append({"name": name, "why": "no_brand"})
            continue
        if not model:
            left.append({"name": name, "why": "no_model"})
            continue
        cb, cm = core.clean_text(brand), core.clean_model(model)
        if not cb or not cm:
            left.append({"name": name, "why": "unusable_brand" if not cb else "unusable_model"})
            continue
        key = (kind, cb.casefold(), cm.casefold())
        if key in seen:
            left.append({"name": name, "why": "same"})
            continue
        seen.add(key)
        out.append({"type": kind, "brand": cb, "model": cm, "source": "user-reported"})
    return sorted(out, key=lambda m: (m["type"], m["brand"].casefold(), m["model"].casefold())), left


def models_of(rt) -> list[dict]:
    return models_report(rt)[0]


def build(items: list[dict], models: list[dict] | None = None) -> dict:
    """The file: the entries, the models, the integration version and a random id made for this export alone (no home id)."""
    data = {"schema": core.SCHEMA, "signatures": items, "export_id": secrets.token_hex(8), "version": integration_version()}
    if models:
        data["models"] = models
    return data


def validate_contribution(data) -> list[dict] | None:
    """The strict check of a file about to leave the home (or arriving at a maintainer): the library's check as a
    contribution (no `approved`, `homes` or `documentation` claims), and nothing in it that the check would not
    write itself, so an unknown key, an unrounded number or stray text is not possible."""
    items = core.validate(data, approved=False)
    if items is None or data.get("schema") != core.SCHEMA or not data.get("export_id") or not data.get("version"):
        return None
    if any(i.get("homes") or i.get("approved") or i.get("source") == "documentation" for i in items):
        return None
    clean = {"schema": core.SCHEMA, "signatures": items, "export_id": data["export_id"], "version": data["version"]}
    if "models" in data:
        clean["models"] = core.validate_models(data["models"])
    return items if json.loads(json.dumps(data)) == clean else None


def share_view(rt, enabled: bool) -> dict:
    """What the switch shares, exactly: the file as it would be sent and what was left out and why. Nothing is sent
    from here; with the switch off the file is still shown so the owner can read it before turning it on."""
    items, left = candidates(rt)
    models, models_left = models_report(rt)
    data = build(items, models)
    if validate_contribution(data) is None:             # never offer a file the strict check refuses
        data, items, models = build([]), [], []
    return {"enabled": bool(enabled), "count": len(items), "models": len(models), "models_left_out": models_left, "left_out": left, "file": data,
            "preview": preview(items, models)}


def preview(items: list[dict], models: list[dict] | None = None) -> str:
    return "\n".join([core.label(i) for i in items] + [f"{m['brand']} {m['model']} ({m['type'].replace('_', ' ')})" for m in models or []])


async def async_export(hass: HomeAssistant, rt) -> dict:
    """The file for a pull request: {count, left_out, preview, file_name, file_url, contribution}."""
    from homeassistant.components.http.auth import async_sign_path

    from ..problem_report import LINK_VALID, ReportView, _serve
    items, left = await hass.async_add_executor_job(candidates, rt)
    models, models_left = await hass.async_add_executor_job(models_report, rt)
    if not items and not models:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nothing_to_contribute")
    data = build(items, models)
    name = f"{FILE_PREFIX}{secrets.token_hex(8)}.json"
    reports = hass.data.setdefault(DOMAIN, {}).setdefault("reports", {})
    while len(reports) >= 5:
        reports.pop(next(iter(reports)))
    token = secrets.token_urlsafe(16)
    reports[token] = (name, json.dumps(data, indent=2, sort_keys=True) + "\n")
    url = async_sign_path(hass, ReportView.url.format(token=token), LINK_VALID) if _serve(hass) else ""
    return {"count": len(items), "models": len(models), "models_left_out": models_left, "left_out": left, "preview": preview(items, models), "file_name": name,
            "file_url": url, "made": dt_util.utcnow().isoformat(timespec="minutes"), "contribution": data}
