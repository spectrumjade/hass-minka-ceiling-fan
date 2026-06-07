"""Tests for the Minka Ceiling Fan config flow."""

from __future__ import annotations

from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry
from rf_protocols import ModulationType

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_MODEL,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER

_DISCOVER = "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters"


async def _pick_model(hass: HomeAssistant, flow_id: str) -> dict:
    """Advance the model-picker step to the device-details form."""
    return await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODEL: MODEL.model_id}
    )


async def test_user_flow_creates_entry(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A successful flow picks a model and stores the entered DIP switches."""
    with patch(_DISCOVER, return_value=[TRANSMITTER]) as discover:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result = await _pick_model(hass, result["flow_id"])
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "device"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "1010",
            },
        )
        await hass.async_block_till_done()

    # Discovery is queried with the chosen model's frequency and OOK.
    discover.assert_called_with(hass, MODEL.frequency_hz, ModulationType.OOK)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ceiling Fan"
    assert result["data"] == {
        CONF_NAME: "Ceiling Fan",
        CONF_MODEL: MODEL.model_id,
        CONF_TRANSMITTER: TRANSMITTER,
        CONF_DIPS: "1010",
    }
    assert result["result"].unique_id == f"{TRANSMITTER}_{MODEL.model_id}_1010"


async def test_invalid_dips_shows_error(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A malformed DIP string re-shows the device form with an error."""
    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "102",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "device"
    assert result["errors"] == {CONF_DIPS: "invalid_dips"}


async def test_no_compatible_transmitters_aborts(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """No matching transmitter aborts the flow once a model is chosen."""
    with patch(_DISCOVER, return_value=[]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_compatible_transmitters"


async def test_discovery_error_aborts(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A discovery error aborts cleanly rather than raising."""
    with patch(_DISCOVER, side_effect=HomeAssistantError):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_transmitters"


async def test_duplicate_aborts(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """The same transmitter + model + DIP combination cannot be added twice."""
    MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_0000",
        data={
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    ).add_to_hass(hass)

    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "0000",
            },
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_changes_dips_and_unique_id(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """Reconfigure can change the DIP switches (and the unique id follows)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Ceiling Fan",
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_0000",
        data={
            CONF_NAME: "Ceiling Fan",
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)

    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await entry.start_reconfigure_flow(hass)
        assert result["step_id"] == "reconfigure"
        result = await _pick_model(hass, result["flow_id"])
        assert result["step_id"] == "device"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Living Room Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "1100",
            },
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_DIPS] == "1100"
    assert entry.title == "Living Room Fan"
    assert entry.unique_id == f"{TRANSMITTER}_{MODEL.model_id}_1100"


async def test_reconfigure_collision_aborts(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """Reconfiguring onto another entry's transmitter+model+DIPs is rejected."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_1111",
        data={
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "1111",
        },
    )
    existing.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Ceiling Fan",
        unique_id=f"{TRANSMITTER}_{MODEL.model_id}_0000",
        data={
            CONF_NAME: "Ceiling Fan",
            CONF_MODEL: MODEL.model_id,
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_DIPS: "0000",
        },
    )
    entry.add_to_hass(hass)

    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await entry.start_reconfigure_flow(hass)
        result = await _pick_model(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "1111",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    # The original entry is left untouched.
    assert entry.data[CONF_DIPS] == "0000"
