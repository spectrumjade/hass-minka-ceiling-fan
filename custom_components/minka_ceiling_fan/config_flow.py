"""Config flow for the Minka Ceiling Fan (RF) integration.

A user first picks their remote *model* (the reliable indicator of protocol and
capabilities), then the transmitter / DIP switches / name. The same two steps back
the reconfigure flow, so an existing fan's model, transmitter, and DIP switches can
all be changed after creation.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from rf_protocols import ModulationType

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.components.radio_frequency import (
    DATA_COMPONENT,
    RadioFrequencyReceiverEntity,
    async_get_receivers,
    async_get_transmitters,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import (
    CONF_DIPS, CONF_DIMMER, CONF_UPPER_LIGHT, CONF_MODEL, CONF_RECEIVER,
    CONF_LIMIT_TO_THREE_SPEEDS,
    CONF_TRANSMITTER, DOMAIN,
)
from .models import DEFAULT_MODEL_ID, MODELS, RemoteModel, get_model

_LOGGER = logging.getLogger(__name__)


def _discover_receivers(hass: HomeAssistant, model: RemoteModel) -> list[str]:
    """Return receivers that can hear ``model``; log why when there are none.

    The receiver field is hidden when this is empty, so the debug log is the only
    way to tell "no receiver entity exists" from "a receiver exists but doesn't
    cover this model's frequency".
    """
    try:
        receivers = async_get_receivers(
            hass, model.frequency_hz, ModulationType.OOK
        )
    except HomeAssistantError as err:
        _LOGGER.debug("Not offering an RF receiver: %s", err)
        return []
    if not receivers:
        component = hass.data.get(DATA_COMPONENT)
        others = {
            entity.entity_id: entity.supported_frequency_ranges
            for entity in (component.entities if component else [])
            if isinstance(entity, RadioFrequencyReceiverEntity)
        }
        _LOGGER.debug(
            "Not offering an RF receiver: none supports %s Hz OOK "
            "(receivers and their frequency ranges in Hz: %s)",
            model.frequency_hz,
            others,
        )
    return receivers


class MinkaCeilingFanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Minka Ceiling Fan."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._model_id: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """First step of adding a fan: pick the remote model."""
        return await self._async_pick_model("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """First step of reconfiguring a fan: pick the remote model."""
        return await self._async_pick_model("reconfigure", user_input)

    async def _async_pick_model(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Show the model picker, then advance to the device-details step."""
        if user_input is not None:
            self._model_id = user_input[CONF_MODEL]
            return await self.async_step_device()

        if step_id == "reconfigure":
            default_model = self._get_reconfigure_entry().data.get(
                CONF_MODEL, DEFAULT_MODEL_ID
            )
        else:
            default_model = DEFAULT_MODEL_ID

        schema = vol.Schema(
            {
                vol.Required(CONF_MODEL, default=default_model): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(
                                value=model.model_id, label=model.name
                            )
                            for model in MODELS.values()
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id=step_id, data_schema=schema)

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect the transmitter, optional receiver, DIP switches, and name."""
        assert self._model_id is not None
        model = get_model(self._model_id)

        # Discover transmitters that can send this model's frequency as OOK.
        try:
            transmitters = async_get_transmitters(
                self.hass, model.frequency_hz, ModulationType.OOK
            )
        except HomeAssistantError:
            return self.async_abort(reason="no_transmitters")
        if not transmitters:
            return self.async_abort(reason="no_compatible_transmitters")

        # Receivers are optional: with no compatible one, the field is simply
        # not offered (the reason is debug-logged).
        receivers = _discover_receivers(self.hass, model)

        reconfigure = self.source == SOURCE_RECONFIGURE
        entry = self._get_reconfigure_entry() if reconfigure else None

        errors: dict[str, str] = {}
        if user_input is not None:
            dips = user_input[CONF_DIPS].strip()
            if not model.is_valid_dips(dips):
                errors[CONF_DIPS] = "invalid_dips"
            else:
                transmitter = user_input[CONF_TRANSMITTER]
                unique_id = f"{transmitter}_{self._model_id}_{dips}"
                data = {
                    CONF_NAME: user_input[CONF_NAME],
                    CONF_MODEL: self._model_id,
                    CONF_TRANSMITTER: transmitter,
                    CONF_DIPS: dips,
                }
                if model.configurable_dimmer:
                    data[CONF_DIMMER] = user_input.get(CONF_DIMMER, True)
                if len(model.light_commands) > 1:
                    data[CONF_UPPER_LIGHT] = user_input.get(CONF_UPPER_LIGHT, False)
                if len(model.speeds) == 6:
                    data[CONF_LIMIT_TO_THREE_SPEEDS] = user_input.get(
                        CONF_LIMIT_TO_THREE_SPEEDS, False
                    )
                if receiver := user_input.get(CONF_RECEIVER):
                    data[CONF_RECEIVER] = receiver
                if reconfigure:
                    assert entry is not None
                    if any(
                        other.entry_id != entry.entry_id
                        and other.unique_id == unique_id
                        for other in self._async_current_entries()
                    ):
                        return self.async_abort(reason="already_configured")
                    return self.async_update_reload_and_abort(
                        entry,
                        title=user_input[CONF_NAME],
                        unique_id=unique_id,
                        data=data,
                    )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_NAME], data=data)

        # Defaults: the existing entry on reconfigure, otherwise the model's
        # defaults; on a re-shown form (errors) keep what the user just typed.
        source = user_input or (entry.data if entry is not None else {})
        transmitter_default = source.get(CONF_TRANSMITTER, transmitters[0])
        if transmitter_default not in transmitters:
            transmitter_default = transmitters[0]
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_NAME, default=source.get(CONF_NAME, "Ceiling Fan")
            ): str,
            vol.Required(
                CONF_TRANSMITTER, default=transmitter_default
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(include_entities=list(transmitters))
            ),
            vol.Required(
                CONF_DIPS, default=source.get(CONF_DIPS, model.default_dips)
            ): str,
        }
        if model.configurable_dimmer:
            fields[vol.Required(CONF_DIMMER, default=source.get(CONF_DIMMER, True))] = bool
        if len(model.light_commands) > 1:
            fields[vol.Required(CONF_UPPER_LIGHT, default=source.get(CONF_UPPER_LIGHT, False))] = bool
        if len(model.speeds) == 6:
            fields[vol.Required(
                CONF_LIMIT_TO_THREE_SPEEDS,
                default=source.get(CONF_LIMIT_TO_THREE_SPEEDS, False),
            )] = bool
        if receivers:
            # A suggested value (not a default) so the user can clear it to stop
            # listening; a default would be re-filled when the field is emptied.
            receiver_suggestion = source.get(CONF_RECEIVER)
            if receiver_suggestion not in receivers:
                receiver_suggestion = None
            fields[
                vol.Optional(
                    CONF_RECEIVER,
                    description={"suggested_value": receiver_suggestion},
                )
            ] = selector.EntitySelector(
                selector.EntitySelectorConfig(include_entities=list(receivers))
            )
        schema = vol.Schema(fields)
        return self.async_show_form(
            step_id="device",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"model": model.name},
        )

