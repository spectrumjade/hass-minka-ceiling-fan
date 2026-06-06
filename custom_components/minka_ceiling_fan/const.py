"""Constants for the Minka Ceiling Fan integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "minka_ceiling_fan"

# Config entry keys.
CONF_TRANSMITTER: Final = "transmitter"
CONF_DIPS: Final = "dips"

# Carrier the CC1101 is tuned to. Used both as transmit metadata and to find a
# compatible radio_frequency transmitter; must match the transmitter's tuning.
# 304 MHz, matching the remote's FCC-rated frequency.
FREQUENCY_HZ: Final = 304_000_000

# Number of times to send each frame, matching the remote's repeated bursts: the
# remote sends the pressed button's frame four times, then the key-release frame
# four times.
REPEAT_COUNT: Final = 4

# --- Frame structure ------------------------------------------------------
# A 13-bit frame, confirmed by capturing every DIP-switch combination:
#
#   bit:  0 1 | 2 3 4 5 | 6 | 7 8 9 10 11 12
#         0 1 | d1 d2 d3 d4 | 1 |   command
#         preamble  DIPs    fixed   one-hot
#
# bits 0-1 and bit 6 are fixed; bits 2-5 are the four DIP switches (ON = 1);
# bits 7-12 are a one-hot command.
FRAME_HEAD: Final = "01"  # fixed preamble, bits 0-1
FRAME_MID: Final = "1"  # fixed bit 6, between the DIPs and the command
DIP_COUNT: Final = 4
DEFAULT_DIPS: Final = "0000"  # this remote's DIPs are all OFF

# One-hot command suffixes (bits 7-12), decoded from captured codes:
#   high 100000  medium 010000  low 001000  off 000010  light 000001
# bit 10 (000100) has no button on this remote.
COMMAND_BITS: Final = {
    "off": "000010",
    "low": "001000",
    "medium": "010000",
    "high": "100000",
    "light": "000001",  # bit 12, confirmed against the real remote
}

# After any button is released, the remote sends one more frame with an empty
# (all-zero) command field -- a "key release" marker that is identical for every
# button. Confirmed against a capture of the real remote (code 0100001000000).
RELEASE_COMMAND: Final = "000000"

# Ordered fan speeds, slowest to fastest, for percentage mapping.
SPEED_LIST: Final = ["low", "medium", "high"]


def _frame(dips: str, command_bits: str) -> str:
    """Assemble a 13-bit frame from the DIP switches and a 6-bit command field."""
    if len(dips) != DIP_COUNT or set(dips) - {"0", "1"}:
        raise ValueError(f"dips must be {DIP_COUNT} bits of 0/1, got {dips!r}")
    return f"{FRAME_HEAD}{dips}{FRAME_MID}{command_bits}"


def build_code(dips: str, command: str) -> str:
    """Assemble the 13-bit frame from the DIP switches and a command name."""
    return _frame(dips, COMMAND_BITS[command])


def build_release_code(dips: str) -> str:
    """Assemble the all-zero-command "key release" frame the remote sends after
    every button press."""
    return _frame(dips, RELEASE_COMMAND)
