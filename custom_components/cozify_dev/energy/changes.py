"""Changes the one box proposes beyond a single correction: about the measured devices, what to remember, and
several changes at once. Each is applied only after the user's tap and returns how to take it back (None when it
cannot be taken back: a removed appliance, two appliances merged into one).

What is kept between restarts is one note in the learning's database: the facts to remember, the sensors the
user stopped following and the devices the user wants shown.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .appliance_types import TYPE_KEYS

NOTE = "changes"
MAX_FACT = 200

Undo = Callable[[], Awaitable[None]]


def empty() -> dict:
    return {"facts": [], "ignored": {}, "pinned": []}


def load(store) -> dict:
    return {**empty(), **(store.note(NOTE) or {})}


async def _save(rt) -> None:
    rt.meters.pinned = set(rt.notes["pinned"])
    await rt.hass.async_add_executor_job(rt.store.set_note, NOTE, rt.notes)


def devices(rt) -> dict[str, dict]:
    """The measured devices by a name of their own each: what they are, what they draw now and whether they are
    followed and shown as an appliance."""
    shown = set(rt.appliances())
    rows = [(eid, m.name, m.role or "plug or meter", round(m.watts), True) for eid, m in rt.meters.meters.items()]
    rows += [(eid, name, "plug or meter", 0, False) for eid, name in rt.notes["ignored"].items()]
    out: dict[str, dict] = {}
    for eid, name, kind, watts, followed in sorted(rows, key=lambda r: (r[1], r[0])):
        label, n = name, 2
        while label in out:
            label, n = f"{name} ({n})", n + 1
        out[label] = {"entity": eid, "name": name, "kind": kind, "watts": watts, "followed": followed,
                      "appliance": followed and name in shown}
    return out


async def _remember(rt, fact: str) -> Undo:
    """Keep a fact the owner told (chat.py): lasting, or for a period when it says so. Undo takes it away again."""
    from . import chat

    now = dt_util.utcnow().timestamp()
    parsed = chat.parse_fact(fact, now, dt_util.DEFAULT_TIME_ZONE) or {"text": fact[:MAX_FACT], "from": None, "to": None}
    row, created = rt.memory.add(parsed, now)
    await rt._save_memory()

    async def undo() -> None:
        if created and rt.memory.remove(row["id"]):
            await rt._save_memory()

    return undo


@callback
def _follow(rt, eid: str) -> None:
    """Follow a sensor again that was stopped before the last start: find it and listen to it."""
    rt._discover()
    if eid in rt._kind:
        rt._unsub.append(async_track_state_change_event(rt.hass, [eid], rt._on_auto))


async def _add(rt, eid: str) -> Undo:
    """Follow the device and show it as an appliance, also before it has drawn anything."""
    was_pinned, was_ignored = eid in rt.notes["pinned"], rt.notes["ignored"].pop(eid, None)
    if was_ignored is not None:
        kept = rt._stopped.pop(eid, None)
        if kept:
            rt.meters.meters[eid], rt._kind[eid], rt._names[eid] = kept
        else:
            _follow(rt, eid)
    if not was_pinned:
        rt.notes["pinned"].append(eid)
    await _save(rt)

    async def undo() -> None:
        if not was_pinned and eid in rt.notes["pinned"]:
            rt.notes["pinned"].remove(eid)
        if was_ignored is not None:
            await _stop(rt, eid)
        else:
            await _save(rt)

    return undo


async def _stop(rt, eid: str) -> Undo:
    """Stop following a sensor: it is no appliance and no hint any more."""
    meter = rt.meters.meters.pop(eid, None)
    name = meter.name if meter else rt._names.get(eid, eid)
    was_pinned = eid in rt.notes["pinned"]
    if was_pinned:
        rt.notes["pinned"].remove(eid)
    rt.notes["ignored"][eid] = name
    kind, label = rt._kind.pop(eid, None), rt._names.pop(eid, name)
    if meter:
        rt._stopped[eid] = (meter, kind, label)
    await _save(rt)

    async def undo() -> None:
        await _add(rt, eid)
        if not was_pinned and eid in rt.notes["pinned"]:
            rt.notes["pinned"].remove(eid)
            await _save(rt)

    return undo


async def _name_device(rt, eid: str, new: str) -> None:
    """Give one measured device a name, shown yet or not."""
    meter = rt.meters.meters[eid]
    old = meter.name
    if old == new:
        return
    if old in rt.metered_appliances():
        await rt.async_rename(old, new)
        return
    meter.name = rt._names[eid] = rt._meter_names[eid] = new
    await rt.hass.async_add_executor_job(rt.store.name_meters, [eid], new)


async def _link(rt, eid: str, car: str) -> Undo:
    """A charger that always charges one car: it carries the car's name, the car's own sensor is the same load,
    and the fact is remembered."""
    meter = rt.meters.meters[eid]
    old, own = meter.name, rt._meter_names.get(eid)
    new = old if car.casefold() in old.casefold() else f"{old}, {car}"
    await _name_device(rt, eid, new)
    cars = [e for e, m in rt.meters.meters.items()
            if m.role == "vehicle" and (car.casefold() in m.name.casefold() or m.name.casefold() in car.casefold())]
    pairs = []
    if len({rt.meters.meters[e].origin for e in cars}) == 1:     # one car only: never guess between two
        pairs = [frozenset((eid, e)) for e in cars if frozenset((eid, e)) not in rt.meters.known_twins]
    for pair in pairs:
        rt.meters.known_twins.add(pair)
        await rt.hass.async_add_executor_job(rt.store.save_twin, *sorted(pair))
    undo_add = await _add(rt, eid)
    undo_fact = await _remember(rt, f"{old} always charges {car}")

    async def undo() -> None:
        await undo_fact()
        await undo_add()
        for pair in pairs:
            rt.meters.known_twins.discard(pair)
            await rt.hass.async_add_executor_job(rt.store.drop_twin, *sorted(pair))
        await _name_device(rt, eid, old)
        if own is None:
            rt._meter_names.pop(eid, None)
            await rt.hass.async_add_executor_job(rt.store.unname_meter, eid)

    return undo


async def _correct(rt, item: dict) -> Undo | None:
    """Rename or merge, change type or remove: the same code as the appliance card."""
    name, do = item["a"], item["do"]
    merge = do == "rename" and item["b"] in rt.appliances()
    rt.async_pick_edit(name)
    before = rt.editing.get("type")
    if do == "rename":
        rt.async_edit(new=item["b"])
        await rt.async_edit_apply("rename")
    elif do == "change_type":
        rt.async_edit(type=item["b"])
        await rt.async_edit_apply("rename")
    else:
        await rt.async_edit_apply("forget")
        return None
    if merge or (do == "change_type" and before not in TYPE_KEYS):
        return None

    async def undo() -> None:
        if do == "rename":
            await rt.async_rename(item["b"], name)
        else:
            rt.async_pick_edit(name)
            rt.async_edit(type=before)
            await rt.async_edit_apply("rename")

    return undo


def possible(rt, item: dict) -> bool:
    """Whether what was proposed can still be done."""
    if item["do"] in ("rename", "remove", "change_type"):
        return item["a"] in rt.appliances()
    if item["do"] == "remember":
        return True
    if item["do"] == "add":
        return item["eid"] in rt.meters.meters or item["eid"] in rt.notes["ignored"]
    return item["eid"] in rt.meters.meters


async def apply(rt, item: dict) -> Undo | None:
    do = item["do"]
    if do == "remember":
        return await _remember(rt, item["b"])
    if do == "add":
        return await _add(rt, item["eid"])
    if do == "stop":
        return await _stop(rt, item["eid"])
    if do == "link":
        return await _link(rt, item["eid"], item["b"])
    return await _correct(rt, item)
