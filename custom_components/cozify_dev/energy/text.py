"""Text entities for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.text import TextEntity

from .naming import TYPES, NamingEntity, runtime_of

# Actions change the shared appliance learning state: one at a time
PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    rt = runtime_of(entry)
    if rt is None:
        return
    async_add_entities([
        ApplianceNameText(entry, rt, "nilm_name", "mdi:tag-text"),
        AskText(entry, rt, "nilm_ask", "mdi:message-text-outline"),
        NewNameText(entry, rt, "nilm_edit_name", "mdi:rename"),
        NameDetailText(entry, rt, "nilm_make", "mdi:factory", "make"),
        NameDetailText(entry, rt, "nilm_model", "mdi:tag-outline", "model"),
        NameDetailText(entry, rt, "nilm_type_custom", "mdi:shape-plus-outline", "type"),
        EditDetailText(entry, rt, "nilm_edit_make", "mdi:factory", "make"),
        EditDetailText(entry, rt, "nilm_edit_model", "mdi:tag-outline", "model"),
        EditDetailText(entry, rt, "nilm_edit_type_custom", "mdi:shape-plus-outline", "type"),
    ])


def _fit(value) -> str:
    """The text of a box: never longer than the box allows (a name the integration made can be long), so writing the state never raises."""
    return str(value or "")[:MAX_TEXT]


MAX_TEXT = 255


class ApplianceNameText(NamingEntity, TextEntity):
    """The name to give the picked event. Use the same name for the same appliance."""

    _attr_native_max = 255

    @property
    def native_value(self) -> str:
        return _fit(self._rt.naming.get("name"))

    async def async_set_value(self, value: str) -> None:
        self._rt.async_set_naming(name=value.strip())


class NewNameText(NamingEntity, TextEntity):
    """The new name of the appliance picked for a change; an existing name merges the two."""

    _attr_native_max = 255

    @property
    def native_value(self) -> str:
        return _fit(self._rt.editing.get("new"))

    async def async_set_value(self, value: str) -> None:
        self._rt.async_edit(new=value.strip())


class NameDetailText(NamingEntity, TextEntity):
    """Make, model or own type typed while naming an event (all optional)."""

    _attr_native_max = 255

    def __init__(self, entry, runtime, key: str, icon: str, field: str) -> None:
        super().__init__(entry, runtime, key, icon)
        self._field = field

    def _values(self) -> dict:
        return self._rt.naming

    def _set(self, **changes) -> None:
        self._rt.async_set_naming(**changes)

    @property
    def native_value(self) -> str:
        value = self._values().get(self._field) or ""
        return "" if self._field == "type" and value in TYPES else _fit(value)

    async def async_set_value(self, value: str) -> None:
        value = value.strip()
        self._set(**{self._field: (value or "other") if self._field == "type" else value})


class EditDetailText(NameDetailText):
    """Make, model or own type of the appliance picked for a change; filled in with what is known."""

    @property
    def available(self) -> bool:
        return super().available and bool(self._rt.editing.get("name"))

    def _values(self) -> dict:
        return self._rt.editing

    def _set(self, **changes) -> None:
        self._rt.async_edit(**changes)


class AskText(NamingEntity, TextEntity):
    """The one box: a correction, a name, what happened or a question, in the user's own words (opt-in, see ask.py);
    unavailable while the AI help is off."""

    _attr_native_max = 255

    @property
    def available(self) -> bool:
        return super().available and self._rt.ai_ask_on

    @property
    def native_value(self) -> str:
        return self._rt.ask_text

    async def async_set_value(self, value: str) -> None:
        self._rt.ask_text = value.strip()
        self._rt._write_naming()
