"""The Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry

from .const import CONF_DIPS, CONF_TRANSMITTER

PLATFORMS: list[Platform] = [Platform.FAN, Platform.LIGHT]


@dataclass
class MinkaCeilingFanData:
    """Runtime data for a configured Minka ceiling fan."""

    transmitter: str
    dips: str


type MinkaCeilingFanConfigEntry = ConfigEntry[MinkaCeilingFanData]


async def async_setup_entry(hass: HomeAssistant, entry: MinkaCeilingFanConfigEntry) -> bool:
    """Set up Minka Ceiling Fan from a config entry."""
    entry.runtime_data = MinkaCeilingFanData(
        transmitter=entry.data[CONF_TRANSMITTER],
        dips=entry.data[CONF_DIPS],
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MinkaCeilingFanConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
