"""Select entities for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory

from .entity import EnergyEntity
from .nilm_runtime import MIXED_HINT_W
from .questions import ASK_PHONE, phone_service
from .naming import CATEGORIES, NONE, TYPE_KEYS, NamingEntity, event_option, group_option, runtime_of

# Actions change the shared appliance learning state: one at a time
PARALLEL_UPDATES = 1

PERIODS = ["today", "week", "month"]


async def async_setup_entry(hass, entry, async_add_entities):
    rt = runtime_of(entry)
    if rt is None:
        return
    async_add_entities([
        EventSelect(entry, rt, "nilm_pick", "mdi:help-circle-outline"),
        CategorySelect(entry, rt, "nilm_category", "mdi:shape-outline"),
        TypeSelect(entry, rt, "nilm_type", "mdi:shape-outline"),
        EditSelect(entry, rt, "nilm_edit", "mdi:pencil"),
        EditTypeSelect(entry, rt, "nilm_edit_type", "mdi:shape-outline"),
        PeriodSelect(entry, rt, "nilm_period", "mdi:calendar-range"),
        PhoneSelect(rt.entry, rt),
    ])


class EventSelect(NamingEntity, SelectEntity):
    """The latest unknown events; picking one starts naming it."""

    def _events(self) -> list[dict]:
        return list(self._rt.stats.get("unknown_events") or [])

    def _reps(self) -> list[dict]:
        """The newest event of each group of two or more (picking it picks the whole group)."""
        return [ev for ev in self._events() if ev.get("group", ev["id"]) == ev["id"] and ev.get("similar", 1) > 1]

    @property
    def options(self) -> list[str]:
        return [NONE, *(event_option(ev) for ev in self._events()), *(group_option(ev) for ev in self._reps())]

    @property
    def current_option(self) -> str:
        ev = self._rt.unknown_event(self._rt.naming.get("cycle_id"))
        if not ev:
            return NONE
        return group_option(ev) if self._rt.naming.get("group") else event_option(ev)

    @property
    def extra_state_attributes(self):
        ev = self._rt.unknown_event(self._rt.naming.get("cycle_id"))
        ev = ev or {}
        group = self._rt.group_view()
        reps = [e for e in self._events() if e.get("group", e["id"]) == e["id"]]    # a group counts as all its events
        listed = sum(e.get("similar", 1) for e in reps if not e.get("watching"))      # to ask about
        questions = self._rt.stats.get("questions_total")                             # ... as questions: one for each group worth asking
        if questions is None:
            questions = sum(1 for e in reps if not e.get("watching"))
        watching = sum(e.get("similar", 1) for e in reps) - listed
        return {"cycle_id": ev.get("id"), "subject": self._rt.subject_key(), "group": group,
                "result": self._rt.last_result,
                "events_total": listed,         # every event of the groups shown: the number in the title of the list
                "suggestion_for_group": bool(group),
                "guessed": bool(ev.get("suggestion") or ev.get("guesses")),      # is there a guess to explain
                "cycle_id_": None, "suggestion": ev.get("suggestion"), "choices": ev.get("choices") or [], "choice_why": ev.get("choice_why") or {}, "candidates": ev.get("candidates") or [],
                "similar": ev.get("similar"), "start": ev.get("start"), "end": ev.get("end"),
                "power_w": ev.get("power_w"), "per": ev.get("per"), "phases": ev.get("phases"), "lines": ev.get("lines") or "",
                "waiting": max(0, questions - (0 if ev.get("watching") else 1)) if ev else 0,      # other questions, not events
                "questions": questions,
                "watching_total": watching, "news": ev.get("news"), "watching": bool(ev.get("watching")),
                "undo": self._rt.undo_kind,         # what the last naming or ignoring was, while it can be taken back
                "ai_on": self._rt.ai_ask_on, "ai_name": self._rt.ai_name, "ai_notice": self._rt.ai_notice, "ai_home": self._rt.ai_home_state, "ai_state": self._rt.ai_state,
                "ai_note": (self._rt.ai_answers.get(ev.get("id")) or {}).get("note") or "",
                "ask": self._rt.ask_view(), "ask_state": self._rt.ask_view()["state"],
                "ai_explain": (self._rt.ai_answers.get(ev.get("id")) or {}).get("explain") or "",
                "mixing": bool(self._rt.naming.get("mixing")), "together": list(self._rt.naming.get("together") or []),
                "mixed_hint_w": MIXED_HINT_W}

    async def async_select_option(self, option: str) -> None:
        if option == NONE:
            self._rt.async_pick(None)
            return
        for ev in self._reps():
            if group_option(ev) == option:
                self._rt.async_pick(ev["id"], group=True)
                return
        for ev in self._events():
            if event_option(ev) == option:
                self._rt.async_pick(ev["id"])
                return


class EditSelect(NamingEntity, SelectEntity):
    """The appliance picked on the dashboard: its details are shown, and it can be renamed,
    merged, confirmed or removed."""

    @property
    def options(self) -> list[str]:
        return [NONE, *sorted(self._rt.appliances())]

    @property
    def current_option(self) -> str:
        name = self._rt.editing.get("name")
        return name if name in self._rt.appliances() else NONE

    @property
    def extra_state_attributes(self):
        rt, name = self._rt, self._rt.editing.get("name")
        if name not in rt.appliances():
            return {"source": None}
        run = rt.run_of(name)
        last = rt.seen.get(name) or {}
        period = lambda key: (rt.period_rows.get(key) or {}).get(name) or {}  # noqa: E731
        return {
            "source": rt.source(name), "category": rt.category_of(name), "running": rt.running(name), "standby_w": rt.standby_w(name),
            "power_w": rt.power_now(name) if rt.power_now(name) is not None else last.get("power_w"),
            "measured": name in rt.metered_appliances() or name in rt.thermal,
            "pattern": rt.pattern_of(name),
            "today_kwh": rt.energy_kwh(name), "today_cost": rt.cost_of(name),
            "runs_today": run.get("count", 0), "last_run_start": run.get("start") or last.get("start"),
            "last_run_end": run.get("end") or last.get("end"),
            "last_run_kwh": round(run.get("wh", 0.0) / 1000.0, 2) if run else None,
            "week_kwh": period("week").get("kwh"), "week_cost": period("week").get("cost"),
            "month_kwh": period("month").get("kwh"), "month_cost": period("month").get("cost"),
            "currency": rt.currency() if rt.currency else None,
            "named_how": rt.editing.get("named_how"),
            "evidence": rt.evidence_of(name),
        }

    async def async_select_option(self, option: str) -> None:
        # picking the same appliance again closes its details
        same = option == self._rt.editing.get("name")
        await self._rt.async_pick_edit_how(None if option == NONE or same else option)


class CategorySelect(NamingEntity, SelectEntity):
    """The group of the appliance; it decides the icon."""

    _attr_options = CATEGORIES

    @property
    def current_option(self) -> str:
        cat = self._rt.naming.get("category") or "other"
        return cat if cat in CATEGORIES else "other"

    async def async_select_option(self, option: str) -> None:
        self._rt.async_set_naming(category=option)


class TypeSelect(NamingEntity, SelectEntity):
    """The type of the event being named (washing machine, oven ...), optional. A type that is not in the list
    is typed in the field below it. The type, when given, decides the group of the appliance (its icon)."""

    _attr_options = TYPE_KEYS

    @property
    def current_option(self) -> str:
        kind = self._rt.naming.get("type") or "other"
        return kind if kind in TYPE_KEYS else "other"

    async def async_select_option(self, option: str) -> None:
        self._rt.async_set_naming(type=option)


class EditTypeSelect(NamingEntity, SelectEntity):
    """The type of the appliance picked for a change. A type that is not in the list is typed in the field
    below it. Only an appliance you named yourself changes its icon."""

    _attr_options = TYPE_KEYS

    @property
    def available(self) -> bool:
        return super().available and bool(self._rt.editing.get("name"))

    @property
    def current_option(self) -> str:
        kind = self._rt.editing.get("type")
        return kind if kind in TYPE_KEYS else "other"

    async def async_select_option(self, option: str) -> None:
        self._rt.async_edit(type=option)


class PeriodSelect(NamingEntity, SelectEntity):
    """The period the dashboard shows where the electricity went for: today, 7 days or this month."""

    _attr_options = PERIODS

    @property
    def current_option(self) -> str:
        return self._rt.flow_period if self._rt.flow_period in PERIODS else "today"

    async def async_select_option(self, option: str) -> None:
        self._rt.flow_period = option if option in PERIODS else "today"
        self.async_write_ha_state()


class PhoneSelect(EnergyEntity, SelectEntity):
    """The phone that questions are sent to ("off" = none). Changed at once, the meter's entry is not started again."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:cellphone-message"

    def __init__(self, learning, rt) -> None:
        super().__init__(learning, rt, "nilm_phone")

    @property
    def current_option(self) -> str:
        return phone_service(self._entry.options) or "off"

    @property
    def options(self) -> list[str]:
        phones = {n for n in self.hass.services.async_services_for_domain("notify") if n.startswith("mobile_app_")}
        chosen = phone_service(self._entry.options)
        return ["off", *sorted(phones | ({chosen} if chosen else set()))]

    async def async_select_option(self, option: str) -> None:
        from .learning import async_save_quietly
        if option != "off" and option not in self.options:
            return
        async_save_quietly(self.hass, self._entry, {ASK_PHONE: "" if option == "off" else option})
        self.async_write_ha_state()
