"""Tests for setup, unload, and per-model capabilities."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.components.fan import (
    ATTR_DIRECTION,
    ATTR_PERCENTAGE,
    DIRECTION_REVERSE,
    DOMAIN as FAN_DOMAIN,
    SERVICE_SET_DIRECTION,
    FanEntityFeature,
)
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    CONF_NAME,
    STATE_ON,
)
from homeassistant.core import HomeAssistant, State

from custom_components.minka_ceiling_fan import models
from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_TRANSMITTER,
    DOMAIN,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import RemoteModel

from .const import TRANSMITTER

# A made-up model that exercises the capability plumbing: no light, reversible,
# and six speeds. The command bits are placeholders -- this validates the
# integration's per-model branching, not a real captured waveform.
LIGHTLESS_REVERSIBLE = RemoteModel(
    model_id="test_6speed_rev",
    name="Test 6-speed reversible",
    manufacturer="Test",
    frequency_hz=304_000_000,
    repeat_count=4,
    frame_head="01",
    frame_mid="1",
    dip_count=4,
    default_dips="0000",
    command_bits={
        "off": "000010",
        "s1": "001000",
        "s2": "010000",
        "s3": "100000",
        "s4": "001010",
        "s5": "011000",
        "s6": "100010",
        "forward": "000100",
        "reverse": "000101",
    },
    release_command="000000",
    speeds=("s1", "s2", "s3", "s4", "s5", "s6"),
    has_light=False,
    reversible=True,
)


@pytest.fixture
def register_test_model():
    """Register the synthetic model in the registry for the duration of a test."""
    models.MODELS[LIGHTLESS_REVERSIBLE.model_id] = LIGHTLESS_REVERSIBLE
    try:
        yield LIGHTLESS_REVERSIBLE
    finally:
        del models.MODELS[LIGHTLESS_REVERSIBLE.model_id]


async def test_setup_and_unload(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The entry loads its platforms and unloads cleanly."""
    entry = init_integration
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.async_entity_ids("fan")
    assert hass.states.async_entity_ids("light")
    # The light brings a companion remote-sync button.
    assert hass.states.async_entity_ids("button")

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_unsupported_model_fails_setup(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """An entry naming a model that is no longer supported fails to set up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Ceiling Fan",
        unique_id=f"{TRANSMITTER}_gone_0000",
        data={
            CONF_NAME: "Ceiling Fan",
            CONF_MODEL: "no_such_model",
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_lightless_model_has_no_light(
    hass: HomeAssistant,
    sent_commands: list,
    register_test_model: RemoteModel,
) -> None:
    """A model without a light sets up the fan but no light entity."""
    model = register_test_model
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Test Fan",
        unique_id=f"{TRANSMITTER}_{model.model_id}_0000",
        data={
            CONF_NAME: "Test Fan",
            CONF_MODEL: model.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    fan_ids = hass.states.async_entity_ids(FAN_DOMAIN)
    assert len(fan_ids) == 1
    assert not hass.states.async_entity_ids(LIGHT_DOMAIN)
    # No light means no light-sync button either.
    assert not hass.states.async_entity_ids(BUTTON_DOMAIN)

    state = hass.states.get(fan_ids[0])
    assert state.attributes["percentage_step"] == pytest.approx(100 / 6)
    assert state.attributes[ATTR_SUPPORTED_FEATURES] & FanEntityFeature.DIRECTION


async def test_reversible_model_sends_direction(
    hass: HomeAssistant,
    sent_commands: list,
    register_test_model: RemoteModel,
) -> None:
    """A reversible model transmits the model's direction command."""
    model = register_test_model
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Test Fan",
        unique_id=f"{TRANSMITTER}_{model.model_id}_0000",
        data={
            CONF_NAME: "Test Fan",
            CONF_MODEL: model.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    fan_id = hass.states.async_entity_ids(FAN_DOMAIN)[0]
    await hass.services.async_call(
        FAN_DOMAIN,
        SERVICE_SET_DIRECTION,
        {ATTR_ENTITY_ID: fan_id, "direction": DIRECTION_REVERSE},
        blocking=True,
    )

    button = encode_frame(model.build_code("0000", "reverse"))
    release = encode_frame(model.build_release_code("0000"))
    expected = button * model.repeat_count + release * model.repeat_count
    _, rf_command = sent_commands[-1]
    assert rf_command.get_raw_timings() == expected
    assert hass.states.get(fan_id).attributes["direction"] == DIRECTION_REVERSE


async def test_reversible_model_restores_direction(
    hass: HomeAssistant,
    sent_commands: list,
    register_test_model: RemoteModel,
) -> None:
    """A reversible model restores its spin direction across a restart."""
    model = register_test_model
    mock_restore_cache(
        hass,
        [
            State(
                "fan.test_fan",
                STATE_ON,
                {ATTR_PERCENTAGE: 50, ATTR_DIRECTION: DIRECTION_REVERSE},
            )
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Test Fan",
        unique_id=f"{TRANSMITTER}_{model.model_id}_0000",
        data={
            CONF_NAME: "Test Fan",
            CONF_MODEL: model.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("fan.test_fan")
    assert state.state == STATE_ON
    assert state.attributes[ATTR_DIRECTION] == DIRECTION_REVERSE
    assert sent_commands == []
