"""Shared constants and helpers for the Minka Ceiling Fan tests."""

from __future__ import annotations

from custom_components.minka_ceiling_fan.const import (
    REPEAT_COUNT,
    build_code,
    build_release_code,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame

# A fake radio_frequency transmitter entity id.
TRANSMITTER = "radio_frequency.cc1101_transmitter"


def expected_timings(command: str, dips: str = "0000") -> list[int]:
    """Full burst the integration should produce for a command (and DIPs): the
    button frame repeated REPEAT_COUNT times, then the key-release frame repeated
    the same number of times."""
    button = encode_frame(build_code(dips, command))
    release = encode_frame(build_release_code(dips))
    return button * REPEAT_COUNT + release * REPEAT_COUNT
