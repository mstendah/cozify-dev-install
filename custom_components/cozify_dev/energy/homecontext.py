"""What the AI chat may know about the home around an event, and the look-ups it may ask for.

Two parts, with different promises (see ai.py):

* basics() is the numbers of the app's own learning: the other groups of unnamed events, the appliances already named
  with their usual power, length and hours, and how much the whole house drew before and after the events. They carry
  no names of rooms, people or places. They go with every question to the AI service the owner picked.
* home() and the look-ups for presence and devices read the home itself: the home's name in Home Assistant, the
  names of its areas, the meters and their serial numbers, whether anyone was home at the time of each event, and
  which other devices changed within a couple of minutes of each event. They go to the AI service only when the
  owner has switched on "Share more about my home with the AI" (off by default). Even then: no coordinates or
  addresses, no tokens and never the name of a person (only "someone home" or "nobody home"); a device that changes
  in many of the events is named, one that changed once is not.

Everything here is read only: it never changes anything in the home.
"""
from __future__ import annotations

import logging
import re
import statistics
from datetime import datetime, timedelta

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .ai import when_text
from .nilm.signatures import active_lines

_LOGGER = logging.getLogger(__name__)

MAX_EVENTS = 15            # the newest events of a group that are looked at
NEAR_S = 120               # a device that changes this close to an event is "near" it
LOOK_S = 300               # the window of a device-history look-up
MIN_REPEAT = 3             # a device is named only when it changed near at least this many events (and half of them)
MAX_DEVICES = 6
MAX_AREAS = 20
MAX_LOOK_ROWS = 12
LOOK_DOMAINS = ("light", "switch", "climate", "media_player", "cover", "lock", "fan", "vacuum", "water_heater",
                "binary_sensor", "input_boolean", "sensor")
WATCH_W = 50.0             # a power sensor "changed" when it moved this much
PEOPLE = ("person",)       # presence is read from these only; the names are never sent
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


def fmt_gap(seconds: float | None) -> str | None:
    """A spacing in the unit that fits: minutes, hours or days."""
    if seconds is None:
        return None
    m = round(seconds / 60)
    if m < 90:
        return f"{max(1, m)} min"
    h = round(seconds / 3600)
    if h < 48:
        return f"{h} hours" if h != 1 else "1 hour"
    d = round(seconds / 86400)
    return f"{d} days" if d != 1 else "1 day"


def _local(ts: float) -> datetime:
    return dt_util.as_local(dt_util.utc_from_timestamp(ts))


def _when(ts: float) -> str:
    return when_text(_local(ts), dt_util.now())


def _row(st) -> tuple[float | None, str]:
    """(when it changed, state) of a recorder row, whether it is a state or the short form (a dict)."""
    from .nilm_runtime import _timestamp

    if isinstance(st, dict):
        return _timestamp(st.get("last_changed") or st.get("last_updated")), str(st.get("state"))
    return _timestamp(getattr(st, "last_changed", None)), str(getattr(st, "state", ""))


def _kw(w) -> float:
    return round((w or 0) / 1000, 1)


class HomeContext:
    """The context of one question, read from the runtime of the learning."""

    def __init__(self, rt) -> None:
        self.rt = rt
        self.hass = rt.hass

    # --- which events -------------------------------------------------------------------------
    def event_times(self, ids: list[int]) -> list[float]:
        """When the events of the question started, the newest first (at most MAX_EVENTS)."""
        by_id = {e["id"]: e for e in self.rt.stats.get("unknown_events", [])}
        times = sorted((by_id[i]["start"] for i in ids if i in by_id), reverse=True)
        return times[:MAX_EVENTS]

    # --- the app's own numbers (always) -----------------------------------------------------------
    async def basics(self, ids: list[int]) -> dict:
        out: dict = {}
        events = self.rt.stats.get("unknown_events", [])
        mine = set(ids)
        others = []
        for g in self.rt.group_summaries():
            if mine & set(g["ids"]):
                continue
            row = {"events": g["n"], "typical_power_kw": _kw(g["power_typ"]),
                   "minutes": sorted({max(1, round(g["dur_min"] / 60)), max(1, round(g["dur_max"] / 60))}),
                   "phase": g.get("lines") or None, "latest": _when(g["last"])}
            if g.get("gap_typ") is not None and g["n"] >= 3:
                row["usually_apart"] = fmt_gap(g["gap_typ"])
            if g.get("runs"):
                row["separate_runs"], row["days"], row["rhythm"] = g["runs"], g.get("days"), g.get("rhythm")
                row["energy_kwh"] = g.get("kwh")
                if g.get("plateau_s") is not None:
                    row["first_step_or_block_minutes"] = round(g["plateau_s"] / 60, 1)
                if g.get("period_s") is not None:
                    row["pulses_every_minutes"] = round(g["period_s"] / 60, 1)
            others.append(row)
        if others:
            out["other_groups_of_unnamed_events"] = others[:6]
        profiles = self.profiles(limit=12)
        if profiles:
            out["named_appliances"] = profiles
        load = await self.house_load(self.event_times(ids))
        if load:
            out["house_load"] = load
        return out

    def profiles(self, limit: int = 12, only: str | None = None) -> list[dict]:
        """The usual power, length, phases and hours of the appliances the learning knows by their own signature."""
        rows: dict[str, dict] = {}
        for r in self.rt.store.personal_rows():
            n = r["name"]
            row = rows.setdefault(n, {"power_kw": set(), "minutes": [], "on": set(), "changes": False})
            row["on"] |= active_lines([r["s1"] or 0, r["s2"] or 0, r["s3"] or 0])
            row["power_kw"].add(_kw(r["power_w"]))
            row["minutes"] += [max(1, round((r["dur_min"] or 0) / 60)), max(1, round((r["dur_max"] or 0) / 60))]
        for s in self.rt.store.changing_signatures():       # appliances that change level while they run (a hob)
            row = rows.setdefault(s.name, {"power_kw": set(), "minutes": [], "on": set(), "changes": False})
            row["power_kw"].add(_kw(s.power_w))
            row["minutes"] += [max(1, round(s.longest_example_s / 60))]
            row["on"] |= active_lines(s.split or [])
            row["changes"] = True
        out = []
        since = dt_util.utcnow().timestamp() - 60 * 86400
        for n, row in sorted(rows.items()):
            if only and n.lower() != only.lower():
                continue
            item = {"name": n, "usual_power_kw": sorted(row["power_kw"]), "minutes": [min(row["minutes"]), max(row["minutes"])],
                    "phase": self.rt.lines_of([1.0 if i in row["on"] else 0.0 for i in range(3)]) or None}
            if row["changes"]:
                item["changes_power_while_on"] = True
            hist = self.rt.store.hours_of(n, since, dt_util.DEFAULT_TIME_ZONE)
            if sum(hist) >= 3:
                top = sorted(range(24), key=lambda h: -hist[h])[:3]
                item["usually_starts_around"] = sorted(f"{h:02d}:00" for h in top if hist[h])
            out.append(item)
        return out[:limit]

    async def house_load(self, times: list[float]) -> dict | None:
        """How much the whole house drew in the five minutes before and after the events (kW, typical)."""
        ids = self.rt._power_ids()
        if not ids or not times:
            return None
        before, after = [], []
        for t in times[:6]:
            got = await self._states(t - 300, t + 300, ids)
            if got is None:
                return None
            for lo, hi, bucket in ((t - 300, t - 20, before), (t + 60, t + 300, after)):
                total = self._power_sum(got, lo, hi, ids)
                if total is not None:
                    bucket.append(total)
        if not before and not after:
            return None
        out: dict = {"events_checked": min(len(times), 6)}
        if before:
            out["typical_kw_before"] = _kw(statistics.median(before))
        if after:
            out["typical_kw_after"] = _kw(statistics.median(after))
        return out

    def _power_sum(self, got: dict, lo: float, hi: float, ids: list[str]) -> float | None:
        total = 0.0
        for eid in ids:
            vals = []
            for st in got.get(eid, []):
                t, state = _row(st)
                if t is not None and lo <= t <= hi:
                    try:
                        vals.append(float(state))
                    except (TypeError, ValueError):
                        continue
            if not vals:
                return None
            unit = str((self.hass.states.get(eid).attributes.get("unit_of_measurement") if self.hass.states.get(eid) else "W") or "W").lower()
            total += statistics.fmean(vals) * (1000.0 if unit == "kw" else 1.0)
        return total

    async def _states(self, start: float, end: float, entity_ids: list[str]):
        """The recorded states of some entities in a window ({} when there are none); None when it cannot be read."""
        if not entity_ids:
            return {}
        try:
            return await self.rt._async_states(_local(start), _local(end), list(entity_ids))
        except Exception as err:        # noqa: BLE001  (no recorder, a slow database: the chat goes on without)
            _LOGGER.debug("Could not read the history for the chat: %s", err)
            return None

    # --- the home itself (only when the owner allows it) -----------------------------------------------
    async def home(self, ids: list[int]) -> dict:
        times = self.event_times(ids)
        out: dict = {}
        name = getattr(self.hass.config, "location_name", "") or ""
        if name:
            out["home_name"] = name
        areas = sorted(a.name for a in ar.async_get(self.hass).async_list_areas())[:MAX_AREAS]
        if areas:
            out["areas"] = areas
        meters = await self.meters()
        if meters:
            out["meters"] = meters
        presence = await self.presence_at(times)
        if presence:
            out["someone_home_at_the_events"] = presence
        near = await self.devices_near(times)
        if near is not None:
            out["devices_that_changed_near_the_events"] = near
        return out

    def _supply_ids(self) -> dict[str, str]:
        """For each reader of this installation the entity of its total power: entry id -> entity id."""
        out = {}
        for entry in self.hass.config_entries.async_entries(self.rt.entry.domain):
            meter = getattr(getattr(entry, "runtime_data", None), "meter", None)
            eid = getattr(meter, "total", None) or next(iter(getattr(meter, "power", None) or []), None)
            if eid:
                out[entry.entry_id] = eid
        return out

    async def same_supply(self, ids: dict[str, str]) -> dict[str, str]:
        """Which readers show the same power, minute by minute, for the last half hour: two readers can read one
        supply. entry id -> the entry id of another reader with the same readings."""
        if len(ids) < 2:
            return {}
        now = dt_util.utcnow().timestamp()
        got = await self._states(now - 3600, now, list(ids.values()))
        if not got:
            return {}
        series: dict[str, list[tuple[float, float]]] = {}
        for entry_id, eid in ids.items():
            state = self.hass.states.get(eid)
            scale = 1000.0 if str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower() == "kw" else 1.0
            pts = []
            for st in got.get(eid, []):
                t, value = _row(st)
                try:
                    if t is not None:
                        pts.append((t, float(value) * scale))
                except ValueError:
                    continue
            series[entry_id] = sorted(pts)

        def at(pts, t):
            last = None
            for ts, v in pts:
                if ts > t:
                    break
                last = v
            return last

        out: dict[str, str] = {}
        keys = list(series)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                same = total = 0
                for k in range(30):
                    t = now - 60 * k
                    va, vb = at(series[a], t), at(series[b], t)
                    if va is None or vb is None:
                        continue
                    total += 1
                    same += abs(va - vb) <= max(50.0, 0.05 * max(abs(va), abs(vb)))
                if total >= 10 and same >= 0.9 * total:
                    out.setdefault(a, b)
                    out.setdefault(b, a)
        return out

    async def meters(self) -> list[dict]:
        """The meters of this installation (their names and serial numbers), which one these events come from, and
        whether it reads the same supply as another reader."""
        rt = self.rt
        reg = dr.async_get(self.hass)
        rows = []
        first: dict[str, str] = {}              # the name of each reader (its first device)
        owner: dict[str, list[dict]] = {}
        for entry in self.hass.config_entries.async_entries(rt.entry.domain):
            for dev in dr.async_entries_for_config_entry(reg, entry.entry_id):
                name = dev.name_by_user or dev.name
                if not name:
                    continue
                row = {"name": name[:60]}
                if dev.model:
                    row["model"] = str(dev.model)[:60]
                if dev.serial_number:
                    row["serial"] = str(dev.serial_number)[:40]
                row["these_events_come_from_it"] = entry.entry_id == rt.entry.entry_id
                if row not in rows:
                    rows.append(row)
                    owner.setdefault(entry.entry_id, []).append(row)
                    first.setdefault(entry.entry_id, row["name"])
        for entry_id, other in (await self.same_supply(self._supply_ids())).items():
            if other in first:
                for row in owner.get(entry_id, [])[:1]:
                    row["reads_the_same_supply_as"] = first[other]
        return rows[:8]

    def _person_ids(self) -> list[str]:
        return [s.entity_id for s in self.hass.states.async_all() if s.entity_id.split(".")[0] in PEOPLE]

    async def presence_at(self, times: list[float]) -> dict | None:
        """Whether anyone was home when each event started: only counted, never named."""
        people = self._person_ids()
        if not people or not times:
            return None
        got = await self._states(min(times) - 3600, max(times) + 60, people)
        if got is None:
            return None
        home = away = unknown = 0
        for t in times:
            seen = False
            anyone = False
            for eid in people:
                last = None
                for st in got.get(eid, []):
                    when, state = _row(st)
                    if when is not None and when <= t:
                        last = state
                if last is not None:
                    seen = True
                    anyone = anyone or last == "home"
            if not seen:
                unknown += 1
            elif anyone:
                home += 1
            else:
                away += 1
        out = {"events_checked": len(times), "someone_home": home, "nobody_home": away}
        if unknown:
            out["not_known"] = unknown
        return out

    def _watch(self) -> dict[str, str]:
        """Entity id -> the name shown for it, of the other devices of the home that can say something about an event:
        not people or trackers, not this integration's own entities."""
        ereg = er.async_get(self.hass)
        own = {e.entity_id for e in er.async_entries_for_config_entry(ereg, self.rt.entry.entry_id)}
        for entry in self.hass.config_entries.async_entries(self.rt.entry.domain):
            own |= {e.entity_id for e in er.async_entries_for_config_entry(ereg, entry.entry_id)}
        out = {}
        for st in self.hass.states.async_all():
            domain = st.entity_id.split(".")[0]
            if domain not in LOOK_DOMAINS or st.entity_id in own:
                continue
            if domain == "sensor" and st.attributes.get("device_class") != "power":
                continue
            out[st.entity_id] = str(st.attributes.get("friendly_name") or st.entity_id)[:60]
        return out

    @staticmethod
    def _changes(rows: list, power: bool) -> int:
        """How many times a series changed (a power sensor: moved by WATCH_W or more)."""
        n, prev = 0, None
        for st in rows:
            state = _row(st)[1]
            if prev is not None:
                if power:
                    try:
                        n += abs(float(state) - float(prev)) >= WATCH_W
                    except (TypeError, ValueError):
                        pass
                elif state != prev:
                    n += 1
            prev = state
        return n

    async def devices_near(self, times: list[float], window: int = NEAR_S) -> list[dict] | None:
        """The other devices that changed within `window` seconds of the events, named only when it repeats."""
        watch = self._watch()
        if not watch or not times:
            return [] if watch == {} else None
        hits: dict[str, int] = {}
        for t in times:
            got = await self._states(t - window, t + window, list(watch))
            if got is None:
                return None
            for eid, rows in got.items():
                if eid in watch and self._changes(rows, eid.startswith("sensor.")) > 0:
                    hits[eid] = hits.get(eid, 0) + 1
        need = max(MIN_REPEAT, (len(times) + 1) // 2)
        rows = sorted(((n, eid) for eid, n in hits.items() if n >= need), reverse=True)[:MAX_DEVICES]
        return [{"device": watch[eid], "changed_near": f"{n} of {len(times)} events"} for n, eid in rows]

    # --- the look-ups the AI may ask for ----------------------------------------------------------------
    async def lookup(self, kind: str, arg: str, ids: list[int], allow_home: bool) -> dict:
        """One look-up; the answer is a small dict of what was found, or why nothing was."""
        try:
            if kind == "profile":
                found = self.profiles(only=arg)
                return {"profile": found[0]} if found else {"note": f"no appliance named {arg} has been learned yet"}
            if kind == "events":
                return self.events_between(arg)
            if not allow_home:
                return {"note": "not available: the owner has not allowed sharing more about the home"}
            if kind == "presence":
                return await self.presence_between(arg)
            if kind == "device_history":
                return await self.device_history(arg, self.event_times(ids))
        except Exception as err:        # noqa: BLE001
            _LOGGER.debug("A chat look-up failed: %s", err)
        return {"note": "could not be looked up"}

    @staticmethod
    def _period(arg: str) -> tuple[float, float] | None:
        a, _sep, b = arg.partition("/")
        now = dt_util.now()

        def one(text: str):
            text = text.strip()
            if text.lower() == "now":
                return now
            if not _TIME.match(text):
                return None
            return datetime.fromisoformat(text).replace(tzinfo=now.tzinfo)

        lo, hi = one(a), one(b)
        if lo is None or hi is None:
            return None
        lo, hi = sorted((lo, hi))
        hi = min(hi, now)
        return (max(lo, hi - timedelta(days=30)).timestamp(), hi.timestamp())

    def events_between(self, arg: str) -> dict:
        span = self._period(arg)
        if span is None:
            return {"note": "the period was not understood"}
        rows = self.rt.store.cycles_between(*span)
        out = {"events_in_period": len(rows)}
        shown = [{"when": _when(r["start"]), "power_kw": _kw(r["power_w"]), "minutes": max(1, round(r["minutes"])),
                  "phase": (r["lines"] if self.rt.lines_of([1.0]) else None),
                  "named": r["label"] or None} for r in rows[:MAX_LOOK_ROWS]]
        if shown:
            out["events"] = shown
        return out

    async def presence_between(self, arg: str) -> dict:
        span = self._period(arg)
        people = self._person_ids()
        if span is None:
            return {"note": "the period was not understood"}
        if not people:
            return {"note": "the home has no people set up, so presence is not known"}
        got = await self._states(span[0] - 86400, span[1], people)
        if got is None:
            return {"note": "the history could not be read"}
        marks = sorted({t for rows in got.values() for t in (_row(st)[0] for st in rows)
                        if t is not None and span[0] <= t <= span[1]} | {span[0], span[1]})
        home_s = 0.0
        for lo, hi in zip(marks, marks[1:]):
            mid = (lo + hi) / 2
            anyone = False
            for rows in got.values():
                last = None
                for st in rows:
                    when, state = _row(st)
                    if when is not None and when <= mid:
                        last = state
                anyone = anyone or last == "home"
            home_s += (hi - lo) if anyone else 0
        total = span[1] - span[0]
        return {"period_hours": round(total / 3600, 1), "hours_someone_was_home": round(home_s / 3600, 1),
                "hours_nobody_was_home": round((total - home_s) / 3600, 1)}

    async def device_history(self, arg: str, times: list[float]) -> dict:
        watch = self._watch()
        want = arg.strip().lower()
        eid = next((e for e, n in watch.items() if n.lower() == want), None) or \
            next((e for e, n in watch.items() if want in n.lower()), None)
        if eid is None:
            return {"note": f"no device called {arg} was found"}
        if not times:
            return {"note": "there are no events to compare with"}
        near, rows_out = 0, []
        for t in times:
            got = await self._states(t - LOOK_S, t + LOOK_S, [eid])
            if got is None:
                return {"note": "the history could not be read"}
            rows = got.get(eid, [])
            if self._changes(rows, eid.startswith("sensor.")) > 0:
                near += 1
                if len(rows_out) < 5:
                    rows_out.append({"event": _when(t), "states_around_it": [_row(st)[1] for st in rows][:6]})
        return {"device": watch[eid], "changed_within_5_minutes_of": f"{near} of {len(times)} events", "examples": rows_out}
