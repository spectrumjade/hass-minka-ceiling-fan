"""Fan platform for the Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from . import MinkaCeilingFanConfigEntry
from .const import DOMAIN, SPEED_LIST
from .transmit import async_transmit

# Speed picked when turning on without an explicit percentage.
_DEFAULT_ON_SPEED = "high"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinkaCeilingFanConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Minka ceiling fan from a config entry."""
    async_add_entities([MinkaCeilingFan(entry)])


class MinkaCeilingFan(FanEntity):
    """A Minka ceiling fan controlled over RF."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_assumed_state = True
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )

    def __init__(self, entry: MinkaCeilingFanConfigEntry) -> None:
        """Initialize the fan."""
        self._transmitter = entry.runtime_data.transmitter
        self._dips = entry.runtime_data.dips
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Minka",
            model="RF Ceiling Fan",
        )
        # Optimistic state (the fan provides no feedback).
        self._attr_is_on = False
        self._attr_percentage = 0
        # Last non-zero speed, restored when turning on without a percentage.
        self._last_on_percentage = ordered_list_item_to_percentage(
            SPEED_LIST, _DEFAULT_ON_SPEED
        )

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return len(SPEED_LIST)

    async def _async_send(self, command: str) -> None:
        """Encode a command and transmit it through the radio_frequency entity."""
        await async_transmit(self.hass, self._transmitter, self._dips, command)

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the fan speed as a percentage."""
        if percentage == 0:
            await self.async_turn_off()
            return
        speed = percentage_to_ordered_list_item(SPEED_LIST, percentage)
        await self._async_send(speed)
        self._attr_is_on = True
        self._attr_percentage = ordered_list_item_to_percentage(SPEED_LIST, speed)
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
