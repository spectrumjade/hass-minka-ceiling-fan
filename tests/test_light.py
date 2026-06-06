"""Tests for the Minka ceiling fan light entity."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant

from .const import TRANSMITTER, expected_timings


def _light_entity_id(hass: HomeAssistant) -> str:
    ids = hass.states.async_entity_ids(LIGHT_DOMAIN)
    assert len(ids) == 1
    return ids[0]


def _assert_light_toggle(sent_commands: list) -> None:
    transmitter, rf_command = sent_commands[-1]
    assert transmitter == TRANSMITTER
    assert rf_command.get_raw_timings() == expected_timings("light")


async def test_light_starts_off(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The light entity exists and starts off."""
    state = hass.states.get(_light_entity_id(hass))
    assert state is not None
    assert state.state == STATE_OFF


async def test_turn_on_sends_toggle(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_on sends the single light-toggle code and marks the light on."""
    entity_id = _light_entity_id(hass)
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_light_toggle(sent_commands)
    assert hass.states.get(entity_id).state == STATE_ON


async def test_turn_off_sends_same_toggle(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_off sends the same toggle code (one physical button) and marks off."""
    entity_id = _light_entity_id(hass)
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_light_toggle(sent_commands)
    assert hass.states.get(entity_id).state == STATE_OFF
