"""Light platform for the Minka Ceiling Fan (RF) integration.

The remote has a single light button that toggles the light on and off (its code
is bit 12 of the one-hot command field). The fan gives no feedback, so this is an
assumed-state on/off light: both turn_on and turn_off send the same toggle code
and we track state optimistically.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import MinkaCeilingFanConfigEntry
from .const import DOMAIN
from .transmit import async_transmit


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinkaCeilingFanConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the fan's light from a config entry."""
    async_add_entities([MinkaCeilingFanLight(entry)])


class MinkaCeilingFanLight(LightEntity):
    """The light on a Minka ceiling fan, toggled over RF."""

    _attr_has_entity_name = True
    _attr_name = "Light"
    _attr_should_poll = False
    _attr_assumed_state = True
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(self, entry: MinkaCeilingFanConfigEntry) -> None:
        """Initialize the light."""
        data = entry.runtime_data
        self._model = data.model
        self._transmitter = data.transmitter
        self._dips = data.dips
        self._attr_unique_id = f"{entry.entry_id}_light"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._attr_is_on = False

    async def _async_toggle(self) -> None:
        """Send the single light-toggle code."""
        await async_transmit(
            self.hass, self._model, self._transmitter, self._dips, "light"
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on."""
        await self._async_toggle()
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self._async_toggle()
        self._attr_is_on = False
        self.async_write_ha_state()
