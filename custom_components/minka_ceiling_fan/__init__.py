"""The Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

from dataclasses import dataclass, replace

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryError

from .const import (
    CONF_DIPS,
    CONF_DIMMER,
    CONF_UPPER_LIGHT,
    CONF_MODEL,
    CONF_RECEIVER,
    CONF_TRANSMITTER,
    SIGNAL_REMOTE_PRESS,
)
from .models import MODELS, RemoteModel, get_model
from .receive import async_start_receiver_listener


@dataclass
class MinkaCeilingFanData:
    """Runtime data for a configured Minka ceiling fan."""

    model: RemoteModel
    transmitter: str
    dips: str
    # Optional RF receiver that hears the physical remote; None if not set up.
    receiver: str | None = None


type MinkaCeilingFanConfigEntry = ConfigEntry[MinkaCeilingFanData]


def _platforms(model: RemoteModel) -> list[Platform]:
    """Platforms to set up for ``model``.

    The light (and its companion remote-sync button) only exist when the model
    has a light.
    """
    platforms = [Platform.FAN]
    if model.has_light:
        platforms.append(Platform.LIGHT)
    if model.has_light or model.direction_toggle:
        platforms.append(Platform.BUTTON)
    return platforms


async def async_setup_entry(
    hass: HomeAssistant, entry: MinkaCeilingFanConfigEntry
) -> bool:
    """Set up Minka Ceiling Fan from a config entry."""
    model_id = entry.data[CONF_MODEL]
    if model_id not in MODELS:
        raise ConfigEntryError(f"Unsupported remote model {model_id!r}")
    model = get_model(model_id)
    if model.configurable_dimmer:
        model = replace(
            model,
            frame_mid="1" if entry.data.get(CONF_DIMMER, True) else "0",
        )
    if len(model.light_commands) > 1 and not entry.data.get(CONF_UPPER_LIGHT, False):
        model = replace(model, light_commands=("light",))
    entry.runtime_data = MinkaCeilingFanData(
        model=model,
        transmitter=entry.data[CONF_TRANSMITTER],
        dips=entry.data[CONF_DIPS],
        receiver=entry.data.get(CONF_RECEIVER),
    )
    if receiver := entry.runtime_data.receiver:
        entry.async_on_unload(
            async_start_receiver_listener(
                hass,
                receiver,
                entry.title,
                model,
                entry.runtime_data.dips,
                f"{SIGNAL_REMOTE_PRESS}_{entry.entry_id}",
            )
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

