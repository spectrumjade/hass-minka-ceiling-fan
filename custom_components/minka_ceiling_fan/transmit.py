"""Shared RF transmit helper for the Minka Ceiling Fan integration."""

from __future__ import annotations

from rf_protocols.commands.ook import OOKCommand

from homeassistant.components.radio_frequency import async_send_command
from homeassistant.core import HomeAssistant

from .const import FREQUENCY_HZ, REPEAT_COUNT, build_code, build_release_code
from .encoder import encode_frame


async def async_transmit(
    hass: HomeAssistant, transmitter: str, dips: str, command: str
) -> None:
    """Encode ``command`` for ``dips`` and send it through ``transmitter``.

    Mirrors the remote's burst: the button frame is sent ``REPEAT_COUNT`` times,
    immediately followed by the same number of "key release" frames (an all-zero
    command field) that the remote emits when the button is let go. Both groups
    are sent as one transmission so the encoder's inter-frame gap applies between
    every frame, including between the last button frame and the first release.
    """
    button = encode_frame(build_code(dips, command))
    release = encode_frame(build_release_code(dips))
    rf_command = OOKCommand(
        frequency=FREQUENCY_HZ,
        timings=button * REPEAT_COUNT + release * REPEAT_COUNT,
        repeat_count=1,
    )
    await async_send_command(hass, transmitter, rf_command)
