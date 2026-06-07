"""Tests for the OOK timing encoder and the frame decode.

These need no Home Assistant runtime; they lock down the waveform itself.
"""

from __future__ import annotations

import pytest

from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import DEFAULT_MODEL_ID, get_model

MODEL = get_model(DEFAULT_MODEL_ID)
COMMAND_BITS = MODEL.command_bits
DEFAULT_DIPS = MODEL.default_dips
build_code = MODEL.build_code
build_release_code = MODEL.build_release_code

# The OFF frame's exact mark/space sequence. The mark widths (345 us = bit 0,
# 690 us = bit 1) and short/long spaces were confirmed against an rtl_433 capture
# of the real remote; the trailing 10 ms is the idle gap between repeats.
OFF_TIMINGS = [
    345, -345, 690, -690, 345, -690, 345, -690, 345, -690, 345, -345, 690,
    -690, 345, -690, 345, -690, 345, -690, 345, -345, 690, -690, 345, -10000,
]

# Frames decoded from rtl_433 captures of every DIP-switch combination (OFF cmd).
DIP_CAPTURES = {
    "0000": "0100001000010",  # all off (original)
    "1111": "0111111000010",  # all on
    "0101": "0101011000010",  # off-on-off-on
    "1010": "0110101000010",  # on-off-on-off
}


def test_off_waveform_matches_real_remote() -> None:
    """The OFF expansion reproduces the captured waveform exactly."""
    assert build_code("0000", "off") == "0100001000010"
    assert encode_frame("0100001000010") == OFF_TIMINGS


def test_release_frame_is_all_zero_command() -> None:
    """The key-release frame shares the head but carries an empty command field."""
    assert build_release_code("0000") == "0100001000000"
    # DIP bits still ride along; only the command field is empty.
    assert build_release_code("1010") == "0110101000000"


@pytest.mark.parametrize(("dips", "expected"), DIP_CAPTURES.items())
def test_build_code_reproduces_dip_captures(dips: str, expected: str) -> None:
    """build_code() reconstructs each real DIP capture (OFF command)."""
    assert build_code(dips, "off") == expected


@pytest.mark.parametrize("command", COMMAND_BITS)
def test_timings_are_mark_first_and_alternating(command: str) -> None:
    """Every command expands to a mark-first, strictly alternating stream whose
    mark durations spell the 13-bit code."""
    code = build_code(DEFAULT_DIPS, command)
    timings = encode_frame(code)

    assert timings[0] > 0, "must start with a mark"
    for prev, cur in zip(timings, timings[1:]):
        assert (prev > 0) != (cur > 0), "marks and spaces must alternate"

    marks = "".join("1" if t > 500 else "0" for t in timings if t > 0)
    assert marks == code


@pytest.mark.parametrize("dips", ["", "010", "00000", "0x00", "002"])
def test_build_code_rejects_bad_dips(dips: str) -> None:
    """build_code() validates the DIP string length and alphabet."""
    with pytest.raises(ValueError):
        build_code(dips, "off")
