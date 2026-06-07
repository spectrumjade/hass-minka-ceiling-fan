"""Fixtures for the Minka Ceiling Fan (RF) tests."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading of the custom integration for every test."""


@pytest.fixture
def radio_frequency_loaded(hass: HomeAssistant) -> None:
    """Mark the radio_frequency building block as already set up.

    Our manifest depends on it, but it has no config of its own here and we patch
    the transmit/discovery helpers, so we just satisfy the dependency check.
    """
    hass.config.components.add("radio_frequency")


@pytest.fixture
def sent_commands(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> Iterator[list[tuple[str, object]]]:
    """Capture (transmitter, RadioFrequencyCommand) tuples sent by the integration."""
    commands: list[tuple[str, object]] = []

    async def _capture(_hass: HomeAssistant, transmitter: str, command: object) -> None:
        commands.append((transmitter, command))

    with patch(
        "custom_components.minka_ceiling_fan.transmit.async_send_command",
        side_effect=_capture,
    ):
        yield commands


@pytest.fixture
async def init_integration(
    hass: HomeAssistant, sent_commands: list
) -> MockConfigEntry:
    """Set up a configured Minka ceiling fan (all DIP switches off)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Ceiling Fan",
        data={
            CONF_NAME: "Ceiling Fan",
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_0000",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
