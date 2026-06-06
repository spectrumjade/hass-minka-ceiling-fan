"""Config flow for the Minka Ceiling Fan (RF) integration."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from rf_protocols import ModulationType

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.components.radio_frequency import async_get_transmitters
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import (
    CONF_DIPS,
    CONF_TRANSMITTER,
    DEFAULT_DIPS,
    DIP_COUNT,
    DOMAIN,
    FREQUENCY_HZ,
)

_DIPS_RE = re.compile(rf"^[01]{{{DIP_COUNT}}}$")


class MinkaCeilingFanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Minka Ceiling Fan."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        # Discover transmitters that can send 304 MHz OOK.
        try:
            transmitters = async_get_transmitters(
                self.hass, FREQUENCY_HZ, ModulationType.OOK
            )
        except HomeAssistantError:
            return self.async_abort(reason="no_transmitters")
        if not transmitters:
            return self.async_abort(reason="no_compatible_transmitters")

        errors: dict[str, str] = {}
        if user_input is not None:
            dips = user_input[CONF_DIPS].strip()
            if not _DIPS_RE.match(dips):
                errors[CONF_DIPS] = "invalid_dips"
            else:
                await self.async_set_unique_id(
                    f"{user_input[CONF_TRANSMITTER]}_{dips}"
                )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_TRANSMITTER: user_input[CONF_TRANSMITTER],
                        CONF_DIPS: dips,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="Ceiling Fan"): str,
                vol.Required(
                    CONF_TRANSMITTER, default=transmitters[0]
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(include_entities=list(transmitters))
                ),
                vol.Required(CONF_DIPS, default=DEFAULT_DIPS): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )
