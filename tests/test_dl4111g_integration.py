"""DL4111G model selection and independent light entities."""
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from homeassistant.components.radio_frequency import RadioFrequencyReceivedSignal
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.data_entry_flow import FlowResultType

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS, CONF_DIMMER, CONF_MODEL, CONF_RECEIVER,
    CONF_TRANSMITTER, CONF_UPPER_LIGHT, DOMAIN,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import DL4111G
from .const import TRANSMITTER


@pytest.mark.parametrize("upper", [False, True])
async def test_dl4111g_config_flow(hass, radio_frequency_loaded, upper):
    with patch(
        "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters",
        return_value=[TRANSMITTER],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_MODEL: DL4111G.model_id}
        )
        keys = {str(key) for key in result["data_schema"].schema}
        assert CONF_DIMMER not in keys
        assert CONF_UPPER_LIGHT in keys
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_NAME: "Bedroom fan", CONF_TRANSMITTER: TRANSMITTER,
             CONF_DIPS: "11001100", CONF_UPPER_LIGHT: upper},
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_UPPER_LIGHT] is upper
    assert CONF_DIMMER not in result["data"]
    assert result["result"].runtime_data.model.light_commands == (
        ("light", "light_upper") if upper else ("light",)
    )


async def test_dl4111g_entities_and_remote(hass, rf_receiver, sent_commands):
    dips = "11001100"
    entry = MockConfigEntry(
        domain=DOMAIN, version=1, title="Bedroom fan",
        data={CONF_NAME: "Bedroom fan", CONF_MODEL: DL4111G.model_id,
              CONF_TRANSMITTER: TRANSMITTER, CONF_RECEIVER: rf_receiver.entity_id,
              CONF_DIPS: dips, CONF_UPPER_LIGHT: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fan = "fan.bedroom_fan"
    lower = "light.bedroom_fan_lower_light"
    upper = "light.bedroom_fan_upper_light"
    assert hass.states.get(fan).attributes["percentage_step"] == pytest.approx(100 / 3)

    def emit(command, address=dips):
        code = (DL4111G.build_release_code(address) if command == "release"
                else DL4111G.build_code(address, command))
        rf_receiver._handle_received_signal(
            RadioFrequencyReceivedSignal(timings=encode_frame(code, 11_700))
        )

    for command in ("medium", "medium", "release", "light_upper", "light_upper", "release"):
        emit(command)
    await hass.async_block_till_done()
    assert hass.states.get(fan).attributes["percentage"] == 66
    assert hass.states.get(upper).state == "on"
    assert hass.states.get(lower).state == "off"
    for command in ("light", "light", "release"):
        emit(command, "10101010")
    await hass.async_block_till_done()
    assert hass.states.get(lower).state == "off"
    assert sent_commands == []
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": lower}, blocking=True,
    )
    button = encode_frame(DL4111G.build_code(dips, "light"), 11_700)
    release = encode_frame(DL4111G.build_release_code(dips), 11_700)
    assert sent_commands[-1][1].get_raw_timings() == button * 8 + release * 3
    assert hass.states.get(lower).state == "on"
