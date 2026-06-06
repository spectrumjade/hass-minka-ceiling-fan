"""Tests for the Minka ceiling fan entity."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from rf_protocols import ModulationType

from homeassistant.components.fan import (
    ATTR_PERCENTAGE,
    DOMAIN as FAN_DOMAIN,
    SERVICE_SET_PERCENTAGE,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.util.percentage import ordered_list_item_to_percentage

from custom_components.minka_ceiling_fan.const import FREQUENCY_HZ, SPEED_LIST

from .const import TRANSMITTER, expected_timings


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
    # command itself is sent once.
    assert rf_command.repeat_count == 1
    assert rf_command.get_raw_timings() == expected_timings(command)


async def test_entity_registered(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The fan exposes speed control and starts off at 0%."""
    state = hass.states.get(_fan_entity_id(hass))
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes[ATTR_PERCENTAGE] == 0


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
