"""Tests for the Minka ceiling fan light entity."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_NAME,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant, State

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER, expected_timings

# Predictable entity id: device name "Ceiling Fan" + entity name "Light".
LIGHT_ENTITY_ID = "light.ceiling_fan_light"


def _build_entry() -> MockConfigEntry:
    """An entry matching the init_integration fixture, for restore tests."""
    return MockConfigEntry(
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
    # The light starts off, so turn it on first to get into a state where
    # turning off actually transmits.
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    _assert_light_toggle(sent_commands)
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_redundant_turn_off_is_noop(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_off on an already-off light transmits nothing (it's a toggle).

    This is the case a HomeKit "all lights off" scene hits: re-sending off must
    not flip the light on.
    """
    entity_id = _light_entity_id(hass)
    assert hass.states.get(entity_id).state == STATE_OFF
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    assert sent_commands == []
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_redundant_turn_on_is_noop(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """turn_on on an already-on light transmits nothing (it's a toggle)."""
    entity_id = _light_entity_id(hass)
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    assert len(sent_commands) == 1
    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    assert len(sent_commands) == 1
    assert hass.states.get(entity_id).state == STATE_ON


def _sync_button_id(hass: HomeAssistant) -> str:
    ids = hass.states.async_entity_ids(BUTTON_DOMAIN)
    assert len(ids) == 1
    return ids[0]


async def test_sync_button_flips_state_without_rf(
    hass: HomeAssistant, init_integration: MockConfigEntry, sent_commands: list
) -> None:
    """The remote-sync button flips the light's assumed state and sends no RF.

    This is the recovery path for the toggle drift: after using the physical
    remote, one press re-aligns Home Assistant without touching the bulb.
    """
    light_id = _light_entity_id(hass)
    button_id = _sync_button_id(hass)
    assert hass.states.get(light_id).state == STATE_OFF

    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: button_id}, blocking=True
    )
    assert hass.states.get(light_id).state == STATE_ON
    assert sent_commands == []

    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: button_id}, blocking=True
    )
    assert hass.states.get(light_id).state == STATE_OFF
    assert sent_commands == []


async def test_light_restores_on_state(
    hass: HomeAssistant, sent_commands: list
) -> None:
    """The light restores its assumed on state across a restart."""
    mock_restore_cache(hass, [State(LIGHT_ENTITY_ID, STATE_ON)])
    entry = _build_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_ON
    # Restoring must not transmit anything.
    assert sent_commands == []


async def test_light_off_after_restored_on_transmits(
    hass: HomeAssistant, sent_commands: list
) -> None:
    """A restored-on light honors turn_off (the guard sees it as on)."""
    mock_restore_cache(hass, [State(LIGHT_ENTITY_ID, STATE_ON)])
    entry = _build_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        LIGHT_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: LIGHT_ENTITY_ID}, blocking=True
    )
    _assert_light_toggle(sent_commands)
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_OFF
