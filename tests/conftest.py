"""Fixtures for the Minka Ceiling Fan (RF) tests."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyReceiverEntity,
    init_radio_frequency_fixture_helper,
)

from homeassistant.components.radio_frequency import DATA_COMPONENT
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_RECEIVER,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER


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


@pytest.fixture
async def rf_receiver(hass: HomeAssistant) -> MockRadioFrequencyReceiverEntity:
    """Set up the real radio_frequency component with a mock receiver at the
    model's frequency."""
    await init_radio_frequency_fixture_helper(hass)
    receiver = MockRadioFrequencyReceiverEntity(
        "minka_test_receiver",
        frequency_ranges=[
            (MODEL.frequency_hz - 1_000_000, MODEL.frequency_hz + 1_000_000)
        ],
    )
    await hass.data[DATA_COMPONENT].async_add_entities([receiver])
    await hass.async_block_till_done()
    return receiver


def receiver_entry(receiver_entity_id: str) -> MockConfigEntry:
    """A config entry for the default fan that listens to ``receiver_entity_id``."""
    return MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Ceiling Fan",
        data={
            CONF_NAME: "Ceiling Fan",
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
            CONF_RECEIVER: receiver_entity_id,
        },
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_0000",
    )
