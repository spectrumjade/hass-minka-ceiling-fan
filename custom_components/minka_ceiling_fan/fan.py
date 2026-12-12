"""Fan platform for the Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import (
    ATTR_DIRECTION,
    ATTR_PERCENTAGE,
    DIRECTION_FORWARD,
    DIRECTION_REVERSE,
    FanEntity,
    FanEntityFeature,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from . import MinkaCeilingFanConfigEntry
from .const import DOMAIN, SIGNAL_DIRECTION_SYNC, SIGNAL_REMOTE_PRESS
from .transmit import async_transmit


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinkaCeilingFanConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Minka ceiling fan from a config entry."""
    async_add_entities([MinkaCeilingFan(entry)])


class MinkaCeilingFan(FanEntity, RestoreEntity):
    """A Minka ceiling fan controlled over RF."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_assumed_state = True

    def __init__(self, entry: MinkaCeilingFanConfigEntry) -> None:
        """Initialize the fan."""
        data = entry.runtime_data
        self._model = data.model
        self._transmitter = data.transmitter
        self._dips = data.dips
        self._speeds = list(self._model.speeds)
        self._press_signal = f"{SIGNAL_REMOTE_PRESS}_{entry.entry_id}"
        self._direction_sync_signal = f"{SIGNAL_DIRECTION_SYNC}_{entry.entry_id}"
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=self._model.manufacturer,
            model=self._model.name,
        )

        features = (
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
        )
        if self._model.reversible:
            features |= FanEntityFeature.DIRECTION
            self._attr_current_direction = DIRECTION_FORWARD
        self._attr_supported_features = features

        # Optimistic state (the fan provides no feedback).
        self._attr_is_on = False
        self._attr_percentage = 0
        # Last non-zero speed, restored when turning on without a percentage.
        # Defaults to the fastest speed (the last entry, slowest to fastest).
        self._last_on_percentage = ordered_list_item_to_percentage(
            self._speeds, self._speeds[-1]
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last assumed state across restarts (the fan gives none)."""
        await super().async_added_to_hass()
        # Presses of the physical remote heard by the optional RF receiver.
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._press_signal, self._handle_remote_press
            )
        )
        if self._model.direction_toggle:
            self.async_on_remove(
                async_dispatcher_connect(
                    self.hass, self._direction_sync_signal, self._handle_direction_sync
                )
            )
        if (last_state := await self.async_get_last_state()) is None:
            return
        self._attr_is_on = last_state.state == STATE_ON
        if (percentage := last_state.attributes.get(ATTR_PERCENTAGE)) is not None:
            self._attr_percentage = percentage
            if percentage > 0:
                self._last_on_percentage = percentage
        if self._model.reversible:
            if (direction := last_state.attributes.get(ATTR_DIRECTION)) is not None:
                self._attr_current_direction = direction

    @callback
    def _handle_direction_sync(self) -> None:
        """Correct the assumed direction without emitting RF."""
        self._handle_remote_press(DIRECTION_REVERSE)

    @callback
    def _handle_remote_press(self, command: str) -> None:
        """Follow a button pressed on the physical remote (nothing is sent)."""
        if command == "off":
            self._attr_is_on = False
            self._attr_percentage = 0
        elif command in self._speeds:
            self._attr_is_on = True
            self._attr_percentage = ordered_list_item_to_percentage(
                self._speeds, command
            )
            self._last_on_percentage = self._attr_percentage
        elif self._model.direction_toggle and command == DIRECTION_REVERSE:
            self._attr_current_direction = (
                DIRECTION_REVERSE if self._attr_current_direction == DIRECTION_FORWARD
                else DIRECTION_FORWARD
            )
        elif self._model.reversible and command in (
            DIRECTION_FORWARD,
            DIRECTION_REVERSE,
        ):
            self._attr_current_direction = command
        else:
            return
        self.async_write_ha_state()

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return len(self._speeds)

    async def _async_send(self, command: str) -> None:
        """Encode a command and transmit it through the radio_frequency entity."""
        await async_transmit(
            self.hass, self._model, self._transmitter, self._dips, command
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the fan speed as a percentage."""
        if percentage == 0:
            await self.async_turn_off()
            return
        speed = percentage_to_ordered_list_item(self._speeds, percentage)
        await self._async_send(speed)
        self._attr_is_on = True
        self._attr_percentage = ordered_list_item_to_percentage(self._speeds, speed)
        self._last_on_percentage = self._attr_percentage
        self.async_write_ha_state()

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn the fan on."""
        if percentage is not None and percentage > 0:
            await self.async_set_percentage(percentage)
            return
        # No speed requested: resume the last speed used.
        await self.async_set_percentage(self._last_on_percentage)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the fan off."""
        await self._async_send("off")
        self._attr_is_on = False
        self._attr_percentage = 0
        self.async_write_ha_state()

    async def async_set_direction(self, direction: str) -> None:
        """Set the spin direction (only offered by reversible models).

        ``direction`` is Home Assistant's forward/reverse constant, which the
        reversible model uses verbatim as a ``command_bits`` key.
        """
        if self._model.direction_toggle:
            if direction == self._attr_current_direction:
                return
            await self._async_send(DIRECTION_REVERSE)
        else:
            await self._async_send(direction)
        self._attr_current_direction = direction
        self.async_write_ha_state()

