"""Shared RF transmit helper for the Minka Ceiling Fan integration."""

from __future__ import annotations

import logging
import time

from rf_protocols.commands.ook import OOKCommand

from homeassistant.components.radio_frequency import async_send_command
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .encoder import encode_frame
from .models import RemoteModel

_LOGGER = logging.getLogger(__name__)

# A receiver near the transmitter can hear our own bursts. Frames for a code
# family (model + DIPs) received while we transmit it, or within this many
# seconds afterwards, are treated as our echo rather than the physical remote.
ECHO_WINDOW = 1.0
# Upper bound on how long a send may keep the receiver muted if it never returns.
_MAX_SEND_TIME = 5.0

# (model_id, dips) -> monotonic time until which received frames are ignored.
DATA_QUIET_UNTIL: HassKey[dict[tuple[str, str], float]] = HassKey(
    "minka_ceiling_fan_quiet_until"
)


def is_echo_window(hass: HomeAssistant, model: RemoteModel, dips: str) -> bool:
    """Return whether we are transmitting, or just transmitted, this code family."""
    quiet_until = hass.data.get(DATA_QUIET_UNTIL, {}).get((model.model_id, dips), 0.0)
    return time.monotonic() < quiet_until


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
    button = encode_frame(model.build_code(dips, command), model.frame_gap_us)
    release = encode_frame(model.build_release_code(dips), model.frame_gap_us)
    timings = button * model.repeat_count + release * (model.release_repeat_count or model.repeat_count)
    # Logged so a receiver capture can be matched against what we sent (to spot
    # our own transmissions echoing back through the receiver).
    _LOGGER.debug(
        "Transmitting %r (dips=%s) via %s (%d timings): %s",
        command,
        dips,
        transmitter,
        len(timings),
        timings,
    )
    # rf_protocols' repeat_count counts *additional* sends (ESPHome receives
    # repeat_count + 1), so 0 sends the burst exactly once, like the remote.
    rf_command = OOKCommand(
        frequency=model.frequency_hz, timings=timings, repeat_count=0
    )
    quiet = hass.data.setdefault(DATA_QUIET_UNTIL, {})
    key = (model.model_id, dips)
    quiet[key] = time.monotonic() + _MAX_SEND_TIME
    try:
        await async_send_command(hass, transmitter, rf_command)
    finally:
        quiet[key] = time.monotonic() + ECHO_WINDOW

