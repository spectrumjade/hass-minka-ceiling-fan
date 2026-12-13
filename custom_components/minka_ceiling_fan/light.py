"""Light platform for the Minka Ceiling Fan (RF) integration.

The remote has a single light button that toggles the light on and off (its code
is bit 12 of the one-hot command field). The fan gives no feedback, so this is an
assumed-state on/off light: both turn_on and turn_off send the same toggle code
and we track state optimistically.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import MinkaCeilingFanConfigEntry
from .const import DOMAIN, SIGNAL_LIGHT_SYNC, SIGNAL_REMOTE_PRESS
from .transmit import async_transmit


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinkaCeilingFanConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the fan's light from a config entry."""
    async_add_entities(
        [MinkaCeilingFanLight(entry, command)
         for command in entry.runtime_data.model.light_commands]
    )


class MinkaCeilingFanLight(LightEntity, RestoreEntity):
    """The light on a Minka ceiling fan, toggled over RF."""

    _attr_has_entity_name = True
    _attr_name = "Light"
    _attr_should_poll = False
    _attr_assumed_state = True
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(
        self, entry: MinkaCeilingFanConfigEntry, command: str = "light"
    ) -> None:
        """Initialize the light."""
        data = entry.runtime_data
        self._model = data.model
        self._transmitter = data.transmitter
        self._dips = data.dips
        self._command = command
        suffix = "" if command == "light" else "_upper"
        if command == "light_upper":
            self._attr_name = "Upper light"
        elif len(self._model.light_commands) > 1:
            self._attr_name = "Lower light"
        self._sync_signal = f"{SIGNAL_LIGHT_SYNC}_{entry.entry_id}{suffix}"
        self._press_signal = f"{SIGNAL_REMOTE_PRESS}_{entry.entry_id}"
        self._attr_unique_id = f"{entry.entry_id}_light{suffix}"
        # Name the shared device here too: platforms set up concurrently, so the
        # entity id must not depend on the fan winning the race to name it.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title
        )
        self._attr_is_on = False

    async def async_added_to_hass(self) -> None:
        """Restore the last assumed state and listen for remote-sync presses."""
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None:
            self._attr_is_on = last_state.state == STATE_ON
        # The light-sync button (see button.py) lets the user re-align our
        # assumed state after toggling the light with the physical remote --
        # the only way to flip our belief without also transmitting RF.
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._sync_signal, self._handle_remote_sync
            )
        )
        # The light button pressed on the physical remote, heard by the
        # optional RF receiver: the bulb toggled, so toggle our belief too.
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._press_signal, self._handle_remote_press
            )
        )

    @callback
    def _handle_remote_press(self, command: str) -> None:
        """Toggle the assumed state when the remote's light button is pressed."""
        if command == self._command:
            self._handle_remote_sync()

    @callback
    def _handle_remote_sync(self) -> None:
        """Flip the assumed state to match a toggle done on the physical remote."""
        self._attr_is_on = not self._attr_is_on
        self.async_write_ha_state()

    async def _async_toggle(self) -> None:
        """Send the single light-toggle code."""
        await async_transmit(
            self.hass, self._model, self._transmitter, self._dips, self._command
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on.

        The remote only has a toggle, so we transmit only when we believe the
        light is off. Re-asserting a state we're already in can't correct
        anything on a toggle device — it would flip the light the wrong way —
        so a redundant on (e.g. a scene re-sending on to an already-on light)
        is a no-op.
        """
        if self._attr_is_on:
            return
        await self._async_toggle()
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off.

        Mirror of ``async_turn_on``: only transmit when we believe the light is
        on. This is what stops a redundant off — such as a HomeKit "all lights
        off" scene sending off to an already-off light — from toggling it on.
        """
        if not self._attr_is_on:
            return
        await self._async_toggle()
        self._attr_is_on = False
        self.async_write_ha_state()

