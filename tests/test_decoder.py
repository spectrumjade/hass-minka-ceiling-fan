"""Tests for decoding the physical remote's frames (no HA runtime needed)."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import pytest

from custom_components.minka_ceiling_fan.decoder import (
    RELEASE,
    PressTracker,
    decode_command,
    frame_bits,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame

from .const import MODEL

FIXTURES = Path(__file__).parent / "fixtures"


def _lines(name: str) -> list[str]:
    text = (FIXTURES / name).read_text()
    return [line for line in text.splitlines() if line and not line.startswith("#")]


def _timings(text: str) -> list[int]:
    return [int(value) for value in text.split(",")]


def _labelled_frames() -> list[tuple[str, list[int]]]:
    """(expected, timings) for each frame in the button capture."""
    frames = []
    for line in _lines("rc120_sl_buttons_cc1101.txt"):
        label, timings = line.split("|")
        frames.append((label, _timings(timings)))
    return frames


@pytest.mark.parametrize(
    ("expected", "timings"),
    _labelled_frames(),
    ids=[f"{n}-{label}" for n, (label, _) in enumerate(_labelled_frames())],
)
def test_real_button_capture(expected: str, timings: list[int]) -> None:
    """Every captured button decodes; corrupt and ambiguous frames are dropped."""
    want = None if expected in ("reject", "ambiguous") else expected
    assert decode_command(MODEL, "0000", timings) == want


def test_real_off_capture() -> None:
    """A held "off" press: 13 off frames, then 3 key-release frames."""
    decoded = [
        decode_command(MODEL, "0000", _timings(line))
        for line in _lines("rc120_sl_off_cc1101.txt")
    ]
    assert decoded == ["off"] * 13 + [RELEASE] * 3


@pytest.mark.parametrize("dips", ["".join(bits) for bits in product("01", repeat=4)])
def test_round_trips_encoder(dips: str) -> None:
    """Every frame we transmit (incl. trailing gap) decodes back to its command."""
    for command in MODEL.command_bits:
        timings = encode_frame(MODEL.build_code(dips, command))
        assert decode_command(MODEL, dips, timings) == command
    assert decode_command(MODEL, dips, encode_frame(MODEL.build_release_code(dips))) == (
        RELEASE
    )


def test_other_dips_ignored() -> None:
    """A remote set to other DIP switches controls another fan: ignore it."""
    timings = encode_frame(MODEL.build_code("1010", "high"))
    assert decode_command(MODEL, "1010", timings) == "high"
    assert decode_command(MODEL, "0000", timings) is None


def test_unknown_command_field_ignored() -> None:
    """A frame with a command field the model doesn't define is dropped."""
    timings = encode_frame(f"{MODEL.frame_head}0000{MODEL.frame_mid}110000")
    assert frame_bits(timings, 13) == "0100001110000"
    assert decode_command(MODEL, "0000", timings) is None


@pytest.mark.parametrize(
    "timings",
    [
        [],
        [-6000],
        [300, -6000],
        # A gap first: the line was "on" before the signal started.
        [-344, *encode_frame(MODEL.build_code("0000", "low"))],
        # Right length, but two marks in a row (a dropped space).
        [345, 690, *([-345, 690] * 11), 690],
        # Every pulse the same width: no short/long split to read.
        [345, *([-345, 345] * 12)],
        # A frame carrying pulses far longer than the remote's.
        [345, -690, 690, -345, 4000, *([-345, 690] * 10)],
    ],
)
def test_malformed_signals_rejected(timings: list[int]) -> None:
    """Signals that aren't a clean frame decode to nothing."""
    assert decode_command(MODEL, "0000", timings) is None


def test_press_tracker_one_press_per_hold() -> None:
    """A held button is one press; release then the same button is another."""
    tracker = PressTracker()
    presses = [tracker.feed("light", t * 0.025) for t in range(12)]
    assert presses == ["light"] + [None] * 11
    assert tracker.feed(RELEASE, 0.3) is None
    assert tracker.feed("light", 1.0) == "light"


def test_press_tracker_new_press_without_release() -> None:
    """Silence or a different button also starts a new press."""
    tracker = PressTracker()
    assert tracker.feed("low", 0.0) == "low"
    assert tracker.feed("low", 0.4) is None  # a few frames lost, still held
    assert tracker.feed("high", 0.45) == "high"
    assert tracker.feed("high", 0.45 + PressTracker.PRESS_GAP + 0.01) == "high"
