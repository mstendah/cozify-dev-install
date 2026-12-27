"""Buttons for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .naming import NamingEntity, runtime_of

# Actions change the shared appliance learning state: one at a time
PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    rt = runtime_of(entry)
    if rt is None:
        return
    async_add_entities([
        LabelButton(entry, rt, "nilm_label", "mdi:tag-check"),
        IgnoreButton(entry, rt, "nilm_ignore", "mdi:eye-off"),
        SkipButton(entry, rt, "nilm_skip", "mdi:skip-next"),
        WatchButton(entry, rt, "nilm_watch", "mdi:eye-outline"),
        UndoButton(entry, rt, "nilm_undo", "mdi:undo"),
        TogetherButton(entry, rt, "nilm_together", "mdi:layers-plus"),
        EditButton(entry, rt, "nilm_rename", "mdi:rename", "rename"),
        EditButton(entry, rt, "nilm_confirm", "mdi:check-decagram", "confirm"),
        EditButton(entry, rt, "nilm_forget", "mdi:delete-outline", "forget"),
        AskAiButton(entry, rt, "nilm_ask_ai", "mdi:creation"),
        ExplainAiButton(entry, rt, "nilm_explain_ai", "mdi:help-circle-outline"),
        AskButton(entry, rt, "nilm_ask_go", "mdi:send", "go"),
        AskButton(entry, rt, "nilm_ask_confirm", "mdi:check", "confirm"),
        AskButton(entry, rt, "nilm_ask_new", "mdi:message-plus-outline", "new"),
        *(ChoiceButton(entry, rt, f"nilm_choice_{i + 1}", "mdi:tag", i) for i in range(3)),
    ])


class LabelButton(NamingEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self._rt.async_label_picked()


class IgnoreButton(NamingEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self._rt.async_ignore_picked()


class UndoButton(NamingEntity, ButtonEntity):
    """Take back the last naming or ignoring of an event."""

    async def async_press(self) -> None:
        await self._rt.async_undo_last()


class SkipButton(NamingEntity, ButtonEntity):
    """Not now: ask about the next event instead."""

    async def async_press(self) -> None:
        await self._rt.async_skip_picked()


class WatchButton(NamingEntity, ButtonEntity):
    """The user does not know what it was: keep it in the learning and ask again when there is more to go on."""

    async def async_press(self) -> None:
        await self._rt.async_watch_picked()


class TogetherButton(NamingEntity, ButtonEntity):
    """The event is more than one appliance: pick several of the offered names instead of one."""

    async def async_press(self) -> None:
        self._rt.async_toggle_together()


class ChoiceButton(NamingEntity, ButtonEntity):
    """One of the names offered for the picked event; pressing it names the event."""

    def __init__(self, entry, runtime, key, icon, index: int) -> None:
        super().__init__(entry, runtime, key, icon)
        self._index = index

    async def async_press(self) -> None:
        await self._rt.async_choose(self._index)


class EditButton(NamingEntity, ButtonEntity):
    """Rename (or merge), confirm or remove the appliance picked for a change."""

    def __init__(self, entry, runtime, key, icon, action: str) -> None:
        super().__init__(entry, runtime, key, icon)
        self._action = action

    async def async_press(self) -> None:
        await self._rt.async_edit_apply(self._action)


class AskAiButton(NamingEntity, ButtonEntity):
    """Ask the user's own AI Task what the picked event was (opt-in; unavailable while it is off)."""

    @property
    def available(self) -> bool:
        return super().available and self._rt.ai_ask_on

    async def async_press(self) -> None:
        await self._rt.async_ask_ai()


class ExplainAiButton(NamingEntity, ButtonEntity):
    """Ask the user's own AI Task to explain, in plain words, why learning offers these names (read only)."""

    @property
    def available(self) -> bool:
        return super().available and self._rt.ai_ask_on

    async def async_press(self) -> None:
        await self._rt.async_explain_ai()


class AskButton(NamingEntity, ButtonEntity):
    """Send the sentence from the one box (go), accept the proposal (confirm), or start a new question (new). Unavailable while the AI help is off."""

    def __init__(self, entry, runtime, key, icon, action: str) -> None:
        super().__init__(entry, runtime, key, icon)
        self._action = action

    @property
    def available(self) -> bool:
        if not (super().available and self._rt.ai_ask_on):
            return False
        # a confirm button exists only while there is something to confirm
        return self._rt.ask_view()["state"] == "proposal" if self._action == "confirm" else True

    async def async_press(self) -> None:
        await {"go": self._rt.async_ask_send, "new": self._rt.async_ask_new,
               "confirm": self._rt.async_ask_confirm}[self._action]()
