"""Tests for the optional RF receiver: logging, decoding and remote presses."""

from __future__ import annotations

import logging

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyReceiverEntity,
)

from homeassistant.components.fan import DOMAIN as FAN_DOMAIN, SERVICE_TURN_ON
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.components.radio_frequency import (
    DATA_COMPONENT,
    RadioFrequencyReceivedSignal,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant

from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.transmit import ECHO_WINDOW

from .conftest import receiver_entry
from .const import MODEL, expected_timings

# Short, recognizable timings; the listener logs whatever it is handed.
TIMINGS = [690, -345, 345, -690, 690]
RECEIVE_LOGGER = "custom_components.minka_ceiling_fan.receive"
FAN_ENTITY_ID = "fan.ceiling_fan"
LIGHT_ENTITY_ID = "light.ceiling_fan_light"


@pytest.fixture(autouse=True)
def debug_logging(caplog: pytest.LogCaptureFixture) -> None:
    """Capture the integration's debug logs."""
    caplog.set_level(logging.DEBUG, logger="custom_components.minka_ceiling_fan")


def _signal_logs(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == RECEIVE_LOGGER and "raw RF signal" in r.getMessage()
    ]


def _emit(receiver: MockRadioFrequencyReceiverEntity) -> None:
    receiver._handle_received_signal(RadioFrequencyReceivedSignal(timings=TIMINGS))


async def _setup(hass: HomeAssistant, receiver_entity_id: str):
    entry = receiver_entry(receiver_entity_id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_logs_raw_signal(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """Every signal from the configured receiver is logged with its timings."""
    entry = await _setup(hass, rf_receiver.entity_id)
    assert entry.runtime_data.receiver == rf_receiver.entity_id

    _emit(rf_receiver)

    logs = _signal_logs(caplog)
    assert len(logs) == 1
    assert rf_receiver.entity_id in logs[0]
    assert "Ceiling Fan" in logs[0]
    assert f"{len(TIMINGS)} timings" in logs[0]
    assert str(TIMINGS) in logs[0]


async def test_subscribes_when_receiver_appears_later(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """A receiver that loads after the fan entry is picked up when it appears."""
    late = MockRadioFrequencyReceiverEntity(
        "late_receiver",
        frequency_ranges=rf_receiver.supported_frequency_ranges,
        name="Late receiver",
    )
    late_entity_id = "radio_frequency.late_receiver"
    entry = await _setup(hass, late_entity_id)
    assert entry.state is ConfigEntryState.LOADED

    await hass.data[DATA_COMPONENT].async_add_entities([late])
    await hass.async_block_till_done()
    assert late.entity_id == late_entity_id

    _emit(late)
    assert len(_signal_logs(caplog)) == 1


async def test_resubscribes_after_unavailable(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """Dropping and regaining availability resubscribes exactly once."""
    await _setup(hass, rf_receiver.entity_id)

    rf_receiver._attr_available = False
    rf_receiver.async_write_ha_state()
    await hass.async_block_till_done()
    _emit(rf_receiver)
    assert _signal_logs(caplog) == []

    rf_receiver._attr_available = True
    rf_receiver.async_write_ha_state()
    await hass.async_block_till_done()
    _emit(rf_receiver)
    assert len(_signal_logs(caplog)) == 1


async def test_unload_stops_listening(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """After unloading the entry, signals are no longer logged."""
    entry = await _setup(hass, rf_receiver.entity_id)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    _emit(rf_receiver)
    assert _signal_logs(caplog) == []


async def test_no_receiver_configured(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    init_integration,
) -> None:
    """Entries without a receiver don't listen to anything."""
    assert init_integration.runtime_data.receiver is None
    _emit(rf_receiver)
    assert _signal_logs(caplog) == []


async def test_transmit_is_logged(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    init_integration,
) -> None:
    """Sent bursts are logged so receiver captures can be matched to them."""
    await hass.services.async_call(
        FAN_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: "fan.ceiling_fan", "percentage": 100},
        blocking=True,
    )
    timings = expected_timings("high")
    assert any(
        "Transmitting 'high'" in r.getMessage()
        and str(timings) in r.getMessage()
        for r in caplog.records
    )


async def test_non_receiver_entity_warns(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """A configured entity that isn't an RF receiver logs a warning, no crash."""
    hass.states.async_set("radio_frequency.not_a_receiver", "idle")
    entry = await _setup(hass, "radio_frequency.not_a_receiver")

    assert entry.state is ConfigEntryState.LOADED
    assert any(
        r.levelno == logging.WARNING and "could not subscribe" in r.getMessage()
        for r in caplog.records
    )


def _press(
    receiver: MockRadioFrequencyReceiverEntity, command: str, dips: str = "0000"
) -> None:
    """Emit one press as the real remote sends it, one frame per signal: the
    command frame held for 12 repeats, then 3 key-release frames."""
    frames = [MODEL.build_code(dips, command)] * 12 + [
        MODEL.build_release_code(dips)
    ] * 3
    for frame in frames:
        receiver._handle_received_signal(
            RadioFrequencyReceivedSignal(timings=encode_frame(frame))
        )


async def test_remote_press_sets_fan_speed(
    hass: HomeAssistant,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """Speed and off buttons on the remote update the fan, without transmitting."""
    await _setup(hass, rf_receiver.entity_id)

    _press(rf_receiver, "medium")
    await hass.async_block_till_done()
    state = hass.states.get(FAN_ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes["percentage"] == 66

    _press(rf_receiver, "off")
    await hass.async_block_till_done()
    state = hass.states.get(FAN_ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes["percentage"] == 0
    assert sent_commands == []

    # Turning on from HA resumes the speed last chosen on the remote.
    await hass.services.async_call(
        FAN_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: FAN_ENTITY_ID}, blocking=True
    )
    assert sent_commands[-1][1].get_raw_timings() == expected_timings("medium")


async def test_remote_light_press_toggles_once(
    hass: HomeAssistant,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """Each light press toggles the light once, however many frames it repeats."""
    await _setup(hass, rf_receiver.entity_id)
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_OFF

    _press(rf_receiver, "light")
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_ON

    _press(rf_receiver, "light")
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_OFF
    assert sent_commands == []


async def test_other_remote_ignored(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """A remote with different DIP switches belongs to another fan."""
    await _setup(hass, rf_receiver.entity_id)

    _press(rf_receiver, "light", dips="1000")
    _press(rf_receiver, "high", dips="1000")
    await hass.async_block_till_done()

    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_OFF
    assert hass.states.get(FAN_ENTITY_ID).state == STATE_OFF
    assert not any("remote pressed" in r.getMessage() for r in caplog.records)


async def test_own_transmission_not_treated_as_press(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    rf_receiver: MockRadioFrequencyReceiverEntity,
    sent_commands: list,
) -> None:
    """Our own burst echoing back through the receiver doesn't toggle the light
    back; the remote is heard again once the echo window has passed."""
    await _setup(hass, rf_receiver.entity_id)

    await hass.services.async_call(
        LIGHT_DOMAIN, "turn_on", {ATTR_ENTITY_ID: LIGHT_ENTITY_ID}, blocking=True
    )
    _press(rf_receiver, "light")  # the echo of what we just sent
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_ON

    freezer.tick(ECHO_WINDOW + 1)
    _press(rf_receiver, "light")  # a real press, later
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT_ENTITY_ID).state == STATE_OFF
