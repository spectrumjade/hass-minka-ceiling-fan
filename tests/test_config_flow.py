"""Tests for the Minka Ceiling Fan config flow."""

from __future__ import annotations

import logging
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.radio_frequency.common import (
    init_radio_frequency_fixture_helper,
    mock_rf_receiver_entity_fixture_helper,
)
from rf_protocols import ModulationType

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError

from custom_components.minka_ceiling_fan.const import (
    CONF_DIPS,
    CONF_LIMIT_TO_THREE_SPEEDS,
    CONF_MODEL,
    CONF_RECEIVER,
    CONF_TRANSMITTER,
    DOMAIN,
)

from .const import MODEL, TRANSMITTER

_DISCOVER = "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters"
_DISCOVER_RX = "custom_components.minka_ceiling_fan.config_flow.async_get_receivers"
RECEIVER = "radio_frequency.cc1101_receiver"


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
        assert CONF_LIMIT_TO_THREE_SPEEDS not in _schema_keys(result)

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


def _schema_keys(result: dict) -> set[str]:
    return {str(key) for key in result["data_schema"].schema}


async def test_receiver_not_offered_without_receivers(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """With no compatible receivers the optional field isn't shown at all."""
    with (
        patch(_DISCOVER, return_value=[TRANSMITTER]),
        patch(_DISCOVER_RX, side_effect=HomeAssistantError),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
    assert CONF_RECEIVER not in _schema_keys(result)


async def test_user_flow_with_receiver(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A chosen receiver is offered, discovered for the model, and stored."""
    with (
        patch(_DISCOVER, return_value=[TRANSMITTER]),
        patch(_DISCOVER_RX, return_value=[RECEIVER]) as discover_rx,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
        assert CONF_RECEIVER in _schema_keys(result)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_RECEIVER: RECEIVER,
                CONF_DIPS: "0000",
            },
        )
        await hass.async_block_till_done()

    discover_rx.assert_called_with(hass, MODEL.frequency_hz, ModulationType.OOK)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_RECEIVER] == RECEIVER
    # The receiver doesn't identify the fan, so it stays out of the unique id.
    assert result["result"].unique_id == f"{TRANSMITTER}_{MODEL.model_id}_0000"


async def test_user_flow_receiver_left_empty(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """Leaving the optional receiver empty stores no receiver."""
    with (
        patch(_DISCOVER, return_value=[TRANSMITTER]),
        patch(_DISCOVER_RX, return_value=[RECEIVER]),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_NAME: "Ceiling Fan", CONF_TRANSMITTER: TRANSMITTER, CONF_DIPS: "0000"},
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_RECEIVER not in result["data"]


async def test_reconfigure_suggests_and_clears_receiver(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """Reconfigure pre-fills the current receiver and can remove it."""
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
            CONF_RECEIVER: RECEIVER,
        },
    )
    entry.add_to_hass(hass)

    with (
        patch(_DISCOVER, return_value=[TRANSMITTER]),
        patch(_DISCOVER_RX, return_value=[RECEIVER]),
    ):
        result = await entry.start_reconfigure_flow(hass)
        result = await _pick_model(hass, result["flow_id"])
        (receiver_key,) = [
            key for key in result["data_schema"].schema if key == CONF_RECEIVER
        ]
        assert receiver_key.description == {"suggested_value": RECEIVER}

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_NAME: "Ceiling Fan", CONF_TRANSMITTER: TRANSMITTER, CONF_DIPS: "0000"},
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert CONF_RECEIVER not in entry.data


async def test_hidden_receiver_logs_no_receivers(
    hass: HomeAssistant,
    radio_frequency_loaded: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """With no receiver entity at all, the reason for hiding is debug-logged."""
    caplog.set_level(logging.DEBUG, logger="custom_components.minka_ceiling_fan")
    with (
        patch(_DISCOVER, return_value=[TRANSMITTER]),
        patch(_DISCOVER_RX, side_effect=HomeAssistantError("No receivers")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
    assert CONF_RECEIVER not in _schema_keys(result)
    assert "Not offering an RF receiver: No receivers" in caplog.text


async def test_hidden_receiver_logs_incompatible_ranges(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A receiver on the wrong band is hidden and logged with its ranges."""
    caplog.set_level(logging.DEBUG, logger="custom_components.minka_ceiling_fan")
    await init_radio_frequency_fixture_helper(hass)
    receiver = await mock_rf_receiver_entity_fixture_helper(hass)  # 433 MHz
    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await _pick_model(hass, result["flow_id"])
    assert CONF_RECEIVER not in _schema_keys(result)
    assert f"none supports {MODEL.frequency_hz} Hz OOK" in caplog.text
    assert f"'{receiver.entity_id}': [(433000000, 434000000)]" in caplog.text
