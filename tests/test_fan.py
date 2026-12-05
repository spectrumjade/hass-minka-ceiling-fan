"""Tests for the Minka ceiling fan entity."""

from __future__ import annotations

import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache,
)
from rf_protocols import ModulationType

from homeassistant.components.fan import (
    ATTR_PERCENTAGE,
    DOMAIN as FAN_DOMAIN,
    SERVICE_SET_PERCENTAGE,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_NAME,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.util.percentage import ordered_list_item_to_percentage

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER, expected_timings

# Predictable entity id: device name "Ceiling Fan", nameless primary fan entity.
FAN_ENTITY_ID = "fan.ceiling_fan"

# The RC120-SL's measured carrier, locked so a change to it is deliberate.
FREQUENCY_HZ = 303_875_000
SPEED_LIST = list(MODEL.speeds)


def _fan_entity_id(hass: HomeAssistant) -> str:
    ids = hass.states.async_entity_ids(FAN_DOMAIN)
    assert len(ids) == 1
    return ids[0]


def _assert_sent(sent_commands: list, command: str) -> None:
    """The most recent transmission encodes `command` with the right metadata."""
    assert sent_commands, "nothing was transmitted"
    transmitter, rf_command = sent_commands[-1]
    assert transmitter == TRANSMITTER
    assert rf_command.frequency == FREQUENCY_HZ
    assert rf_command.modulation is ModulationType.OOK
    # Repeats are baked into the timings (button x N then release x N), so the
    # command is sent once: rf_protocols' repeat_count counts *additional* sends.
    assert rf_command.repeat_count == 0
    assert rf_command.get_raw_timings() == expected_timings(command)


async def test_entity_registered(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The fan exposes speed control and starts off at 0%."""
    state = hass.states.get(_fan_entity_id(hass))
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes[ATTR_PERCENTAGE] == 0


async def test_fan_restores_state(hass: HomeAssistant, sent_commands: list) -> None:
    """The fan restores its assumed on state and speed across a restart."""
    percentage = ordered_list_item_to_percentage(SPEED_LIST, SPEED_LIST[1])
    mock_restore_cache(
        hass, [State(FAN_ENTITY_ID, STATE_ON, {ATTR_PERCENTAGE: percentage})]
    )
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

    state = hass.states.get(FAN_ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_PERCENTAGE] == percentage
    # Restoring must not transmit anything.
    assert sent_commands == []


@pytest.mark.parametrize("speed", SPEED_LIST)
async def test_set_percentage_sends_speed(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    sent_commands: list,
    speed: str,
) -> None:
    """Each speed percentage transmits the matching one-hot command."""
    entity_id = _fan_entity_id(hass)
    percentage = ordered_list_item_to_percentage(SPEED_LIST, speed)

    await hass.services.async_call(
        FAN_DOMAIN,
        SERVICE_SET_PERCENTAGE,
        {ATTR_ENTITY_ID: entity_id, ATTR_PERCENTAGE: percentage},
        blocking=True,
    )

    _assert_sent(sent_commands, speed)
    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_PERCENTAGE] == percentage


async def test_set_percentage_zero_turns_off(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """Setting 0% sends the OFF command."""
    entity_id = _fan_entity_id(hass)
    await hass.services.async_call(
        FAN_DOMAIN,
        SERVICE_SET_PERCENTAGE,
        {ATTR_ENTITY_ID: entity_id, ATTR_PERCENTAGE: 0},
        blocking=True,
    )
    _assert_sent(sent_commands, "off")
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_turn_off_sends_off(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_off transmits the OFF command."""
    entity_id = _fan_entity_id(hass)
    await hass.services.async_call(
        FAN_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_sent(sent_commands, "off")
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_turn_on_resumes_last_speed(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_on with no percentage restores the previous speed (default high)."""
    entity_id = _fan_entity_id(hass)

    # Default on -> high.
    await hass.services.async_call(
        FAN_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_sent(sent_commands, "high")

    # Drop to low, turn off, then plain turn_on should resume low.
    await hass.services.async_call(
        FAN_DOMAIN,
        SERVICE_SET_PERCENTAGE,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_PERCENTAGE: ordered_list_item_to_percentage(SPEED_LIST, "low"),
        },
        blocking=True,
    )
    await hass.services.async_call(
        FAN_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    await hass.services.async_call(
        FAN_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_sent(sent_commands, "low")
