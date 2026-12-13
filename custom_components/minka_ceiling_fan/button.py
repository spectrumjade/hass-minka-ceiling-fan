"""Button platform for the Minka Ceiling Fan (RF) integration.

The light is a single-button toggle with no feedback, so Home Assistant only
ever holds an assumed state (see ``light.py``). That belief can drift from
reality for several reasons -- the physical remote was used, the fan didn't
receive a weak transmission, the fixture was power-cycled -- and no normal
control can correct it: every RF transmit flips both the bulb and our belief
together, preserving the mismatch.

This button is the missing move. Pressing it flips the light's assumed on/off
state *without* transmitting any RF, re-aligning Home Assistant with reality. It
only exists for models that have a light.
"""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import MinkaCeilingFanConfigEntry
from .const import DOMAIN, SIGNAL_DIRECTION_SYNC, SIGNAL_LIGHT_SYNC


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinkaCeilingFanConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the light-sync button (only models with a light get one)."""
    model = entry.runtime_data.model
    buttons: list[ButtonEntity] = [
        MinkaCeilingFanLightSyncButton(entry, command)
        for command in model.light_commands
        if model.has_light
    ]
    if model.direction_toggle:
        buttons.append(MinkaDirectionSyncButton(entry))
    async_add_entities(buttons)


class MinkaCeilingFanLightSyncButton(ButtonEntity):
    """Flip the light's assumed state to match reality, sending no RF."""

    _attr_has_entity_name = True
    _attr_name = "Correct light state"
    _attr_icon = "mdi:sync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, entry: MinkaCeilingFanConfigEntry, command: str = "light"
    ) -> None:
        """Initialize the sync button."""
        suffix = "" if command == "light" else "_upper"
        if command == "light_upper":
            self._attr_name = "Correct upper light state"
        elif len(entry.runtime_data.model.light_commands) > 1:
            self._attr_name = "Correct lower light state"
        self._sync_signal = f"{SIGNAL_LIGHT_SYNC}_{entry.entry_id}{suffix}"
        self._attr_unique_id = f"{entry.entry_id}_light_sync{suffix}"
        # Name the shared device here too (platforms set up concurrently) so the
        # entity id is deterministic regardless of which platform names it first.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title
        )

    async def async_press(self) -> None:
        """Tell the light its state was toggled externally; transmit nothing."""
        async_dispatcher_send(self.hass, self._sync_signal)



class MinkaDirectionSyncButton(ButtonEntity):
    """Correct a toggle-only fan's assumed direction without RF."""

    _attr_has_entity_name = True
    _attr_name = "Correct fan direction"
    _attr_icon = "mdi:sync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: MinkaCeilingFanConfigEntry) -> None:
        self._signal = f"{SIGNAL_DIRECTION_SYNC}_{entry.entry_id}"
        self._attr_unique_id = f"{entry.entry_id}_direction_sync"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title
        )

    async def async_press(self) -> None:
        async_dispatcher_send(self.hass, self._signal)
