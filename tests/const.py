"""Shared constants and helpers for the Minka Ceiling Fan tests."""

from __future__ import annotations

from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import DEFAULT_MODEL_ID, get_model

# A fake radio_frequency transmitter entity id.
TRANSMITTER = "radio_frequency.cc1101_transmitter"

# The model every fixture/test uses unless it says otherwise.
MODEL = get_model(DEFAULT_MODEL_ID)


def expected_timings(command: str, dips: str = "0000") -> list[int]:
    """Full burst the integration should produce for a command (and DIPs): the
    button frame repeated repeat_count times, then the key-release frame repeated
    the same number of times."""
    button = encode_frame(MODEL.build_code(dips, command))
    release = encode_frame(MODEL.build_release_code(dips))
    return button * MODEL.repeat_count + release * MODEL.repeat_count
