"""RC400 integration behavior using Home Assistant's test harness."""

from unittest.mock import patch

import pytest

from pytest_homeassistant.common import MockConfigEntry, mock_restore_cache
from homeassistant.components.radio_frequency import RadioFrequencyReceivedSignal
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import State
from homeassistant.data_entry_flow import FlowResultType

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS, CONF_DIMMER, CONF_MODEL, CONF_RECEIVER,
    CONF_TRANSMITTER, CONF_UPPER_LIGHT, DOMAIN,
    CONF_LIMIT_TO_THREE_SPEEDS, ATTR_PHYSICAL_SPEED,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import RC400
from .const import TRANSMITTER


@pytest.mark.parametrize("limited", [False, True])
async def test_rc400_config_flow(hass, radio_frequency_loaded, limited):
    with patch(
        "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters",
        return_value=[TRANSMITTER],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: RC400.model_id}
        )
        assert result["step_id"] == "device"
        assert CONF_LIMIT_TO_THREE_SPEEDS in result["data_schema"].schema
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_NAME: "Test fan", CONF_TRANSMITTER: TRANSMITTER,
             CONF_DIPS: "11100", CONF_DIMMER: False, CONF_UPPER_LIGHT: True,
             CONF_LIMIT_TO_THREE_SPEEDS: limited},
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_DIMMER] is False
    assert result["data"][CONF_UPPER_LIGHT] is True
    assert result["data"][CONF_LIMIT_TO_THREE_SPEEDS] is limited
    assert result["result"].runtime_data.model.frame_mid == "0"


async def test_rc400_entities_and_remote(hass, rf_receiver, sent_commands):
    entry = MockConfigEntry(
        domain=DOMAIN, version=1, title="Test fan",
        data={CONF_NAME: "Test fan", CONF_MODEL: RC400.model_id,
              CONF_TRANSMITTER: TRANSMITTER, CONF_RECEIVER: rf_receiver.entity_id,
              CONF_DIPS: "11100", CONF_DIMMER: True, CONF_UPPER_LIGHT: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fan = "fan.test_fan"
    lower = "light.test_fan_lower_light"
    upper = "light.test_fan_upper_light"
    assert hass.states.get(fan).attributes["percentage_step"] == pytest.approx(100 / 6)

    def emit(command, dips="11100"):
        code = (RC400.build_release_code(dips) if command == "release"
                else RC400.build_code(dips, command))
        rf_receiver._handle_received_signal(
            RadioFrequencyReceivedSignal(timings=encode_frame(code, 12_000))
        )

    for command in ("speed_5", "speed_5", "speed_6", "release"):
        emit(command)
    await hass.async_block_till_done()
    assert hass.states.get(fan).attributes["percentage"] == 83
    for command in ("light_upper", "light_upper", "release"):
        emit(command)
    await hass.async_block_till_done()
    assert hass.states.get(upper).state == "on"
    assert hass.states.get(lower).state == "off"
    for command in ("light", "light", "release"):
        emit(command, "01100")
    await hass.async_block_till_done()
    assert hass.states.get(lower).state == "off"
    for command in ("reverse", "reverse", "release"):
        emit(command)
    await hass.async_block_till_done()
    assert hass.states.get(fan).attributes["direction"] == "reverse"
    assert sent_commands == []
    await hass.services.async_call(
        "fan", "set_direction", {"entity_id": fan, "direction": "forward"},
        blocking=True,
    )
    button = encode_frame(RC400.build_code("11100", "reverse"), 12_000)
    release = encode_frame(RC400.build_release_code("11100"), 12_000)
    assert sent_commands[-1][1].get_raw_timings() == button * 8 + release * 3
    assert hass.states.get(fan).attributes["direction"] == "forward"
    count = len(sent_commands)
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.test_fan_correct_fan_direction"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get(fan).attributes["direction"] == "reverse"
    assert len(sent_commands) == count


def _limited_entry(receiver=None, limited=True):
    data = {
        CONF_NAME: "Test fan", CONF_MODEL: RC400.model_id,
        CONF_TRANSMITTER: TRANSMITTER, CONF_DIPS: "11100",
        CONF_LIMIT_TO_THREE_SPEEDS: limited,
    }
    if receiver is not None:
        data[CONF_RECEIVER] = receiver
    return MockConfigEntry(domain=DOMAIN, version=1, title="Test fan", data=data)


def _assert_rc400_command(sent_commands, command):
    button = encode_frame(RC400.build_code("11100", command), 12_000)
    release = encode_frame(RC400.build_release_code("11100"), 12_000)
    assert sent_commands[-1][1].get_raw_timings() == button * 8 + release * 3


async def test_limited_rc400_remote_and_commands(hass, rf_receiver, sent_commands):
    """Limit HA commands without discarding higher physical remote speeds."""
    entry = _limited_entry(rf_receiver.entity_id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fan = "fan.test_fan"
    assert hass.states.get(fan).attributes["percentage_step"] == pytest.approx(100 / 3)
    assert hass.states.get(fan).attributes[ATTR_PHYSICAL_SPEED] == 0

    async def emit_press(command):
        for bits in (
            RC400.build_code("11100", command),
            RC400.build_code("11100", command),
            RC400.build_release_code("11100"),
        ):
            rf_receiver._handle_received_signal(
                RadioFrequencyReceivedSignal(timings=encode_frame(bits, 12_000))
            )
        await hass.async_block_till_done()

    for speed, percentage in enumerate((33, 66, 100, 100, 100, 100), 1):
        await emit_press(f"speed_{speed}")
        state = hass.states.get(fan)
        assert state.state == "on"
        assert state.attributes["percentage"] == percentage
        assert state.attributes[ATTR_PHYSICAL_SPEED] == speed
    await emit_press("off")
    assert hass.states.get(fan).state == "off"
    assert hass.states.get(fan).attributes[ATTR_PHYSICAL_SPEED] == 0
    assert not sent_commands

    # Resuming after a physical speed-6 press sends only speed 3.
    await hass.services.async_call("fan", "turn_on", {"entity_id": fan}, blocking=True)
    _assert_rc400_command(sent_commands, "speed_3")

    for speed, percentage in enumerate((33, 66, 100), 1):
        await hass.services.async_call(
            "fan", "set_percentage",
            {"entity_id": fan, "percentage": percentage}, blocking=True,
        )
        _assert_rc400_command(sent_commands, f"speed_{speed}")
        assert hass.states.get(fan).attributes[ATTR_PHYSICAL_SPEED] == speed

    await hass.services.async_call("fan", "turn_off", {"entity_id": fan}, blocking=True)
    _assert_rc400_command(sent_commands, "off")
    assert hass.states.get(fan).attributes[ATTR_PHYSICAL_SPEED] == 0


@pytest.mark.parametrize(
    ("limited", "old_attrs", "expected_percentage"),
    [
        (True, {"percentage": 83}, 100),  # Upgrade from old six-speed state.
        (True, {"percentage": 100, ATTR_PHYSICAL_SPEED: 5}, 100),
        (False, {"percentage": 100, ATTR_PHYSICAL_SPEED: 5}, 83),
    ],
)
async def test_rc400_restore_speed_across_modes(
    hass, sent_commands, limited, old_attrs, expected_percentage
):
    """Restoring or changing the limit preserves the assumed physical speed."""
    fan = "fan.test_fan"
    mock_restore_cache(hass, [State(fan, "on", old_attrs)])
    entry = _limited_entry(limited=limited)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(fan)
    assert state.state == "on"
    assert state.attributes["percentage"] == expected_percentage
    assert state.attributes[ATTR_PHYSICAL_SPEED] == 5
    assert not sent_commands


async def test_reconfigure_rc400_speed_limit(hass, radio_frequency_loaded):
    """The speed limit can be enabled or disabled on an existing fan."""
    entry = _limited_entry(limited=False)
    entry.add_to_hass(hass)
    with patch(
        "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters",
        return_value=[TRANSMITTER],
    ):
        for limited in (True, False):
            result = await entry.start_reconfigure_flow(hass)
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_MODEL: RC400.model_id}
            )
            assert CONF_LIMIT_TO_THREE_SPEEDS in result["data_schema"].schema
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {
                    CONF_NAME: "Test fan", CONF_TRANSMITTER: TRANSMITTER,
                    CONF_DIPS: "11100", CONF_LIMIT_TO_THREE_SPEEDS: limited,
                },
            )
            await hass.async_block_till_done()
            assert result["type"] is FlowResultType.ABORT
            assert result["reason"] == "reconfigure_successful"
            assert entry.data[CONF_LIMIT_TO_THREE_SPEEDS] is limited
