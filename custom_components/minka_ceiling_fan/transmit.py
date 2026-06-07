"""Shared RF transmit helper for the Minka Ceiling Fan integration."""

from __future__ import annotations

from rf_protocols.commands.ook import OOKCommand

from homeassistant.components.radio_frequency import async_send_command
from homeassistant.core import HomeAssistant

from .encoder import encode_frame
from .models import RemoteModel


async def async_transmit(
    hass: HomeAssistant,
    model: RemoteModel,
    transmitter: str,
    dips: str,
    command: str,
) -> None:
    """Encode ``command`` for ``model``/``dips`` and send it through ``transmitter``.

    Mirrors the remote's burst: the button frame is sent ``model.repeat_count``
    times, immediately followed by the same number of "key release" frames (an
    all-zero command field) that the remote emits when the button is let go. Both
    groups are sent as one transmission so the encoder's inter-frame gap applies
    between every frame, including between the last button frame and the first
    release.
    """
    button = encode_frame(model.build_code(dips, command))
    release = encode_frame(model.build_release_code(dips))
    rf_command = OOKCommand(
        frequency=model.frequency_hz,
        timings=button * model.repeat_count + release * model.repeat_count,
        repeat_count=1,
    )
    await async_send_command(hass, transmitter, rf_command)
