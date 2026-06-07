"""The Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryError

from .const import CONF_DIPS, CONF_MODEL, CONF_TRANSMITTER
from .models import MODELS, RemoteModel, get_model


@dataclass
class MinkaCeilingFanData:
    """Runtime data for a configured Minka ceiling fan."""

    model: RemoteModel
    transmitter: str
    dips: str


type MinkaCeilingFanConfigEntry = ConfigEntry[MinkaCeilingFanData]


def _platforms(model: RemoteModel) -> list[Platform]:
    """Platforms to set up for ``model`` -- the light only exists if it has one."""
    platforms = [Platform.FAN]
    if model.has_light:
        platforms.append(Platform.LIGHT)
    return platforms


async def async_setup_entry(
    hass: HomeAssistant, entry: MinkaCeilingFanConfigEntry
) -> bool:
    """Set up Minka Ceiling Fan from a config entry."""
    model_id = entry.data[CONF_MODEL]
    if model_id not in MODELS:
        raise ConfigEntryError(f"Unsupported remote model {model_id!r}")
    model = get_model(model_id)
    entry.runtime_data = MinkaCeilingFanData(
        model=model,
        transmitter=entry.data[CONF_TRANSMITTER],
        dips=entry.data[CONF_DIPS],
    )
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(model))
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: MinkaCeilingFanConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(
        entry, _platforms(entry.runtime_data.model)
    )
