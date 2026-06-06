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
    CONF_TRANSMITTER,
    DOMAIN,
    FREQUENCY_HZ,
)

from .const import TRANSMITTER

_DISCOVER = "custom_components.minka_ceiling_fan.config_flow.async_get_transmitters"


async def test_user_flow_creates_entry(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A successful flow stores the entered DIP switches verbatim."""
    with patch(_DISCOVER, return_value=[TRANSMITTER]) as discover:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "1010",
            },
        )
        await hass.async_block_till_done()

    # Discovery is queried with this fan's frequency and OOK.
    discover.assert_called_with(hass, FREQUENCY_HZ, ModulationType.OOK)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ceiling Fan"
    assert result["data"] == {
        CONF_NAME: "Ceiling Fan",
        CONF_TRANSMITTER: TRANSMITTER,
        CONF_DIPS: "1010",
    }
    assert result["result"].unique_id == f"{TRANSMITTER}_1010"


async def test_invalid_dips_shows_error(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """A malformed DIP string re-shows the form with an error."""
    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_NAME: "Ceiling Fan",
                CONF_TRANSMITTER: TRANSMITTER,
                CONF_DIPS: "102",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_DIPS: "invalid_dips"}


async def test_no_compatible_transmitters_aborts(hass: HomeAssistant) -> None:
    """No matching transmitter aborts the flow."""
    with patch(_DISCOVER, return_value=[]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_compatible_transmitters"


async def test_discovery_error_aborts(hass: HomeAssistant) -> None:
    """A discovery error aborts cleanly rather than raising."""
    with patch(_DISCOVER, side_effect=HomeAssistantError):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_transmitters"


async def test_duplicate_aborts(
    hass: HomeAssistant, radio_frequency_loaded: None
) -> None:
    """The same transmitter + DIP combination cannot be added twice."""
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{TRANSMITTER}_0000",
        data={CONF_TRANSMITTER: TRANSMITTER, CONF_DIPS: "0000"},
    ).add_to_hass(hass)

    with patch(_DISCOVER, return_value=[TRANSMITTER]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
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
