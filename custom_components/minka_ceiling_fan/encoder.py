"""Encode a 13-bit Minka command frame into raw OOK timings.

The fan listens for an on-off-keyed frame at ~303.9 MHz. Each bit is one symbol
-- a space (carrier off) followed by a mark (carrier on) -- built from a short or
long pulse:

    bit 1 = short space + long mark
    bit 0 = long space + short mark

Repeated frames are separated by a long idle gap.

Home Assistant's radio_frequency transmitter takes the waveform as signed
microseconds that start on a mark (positive = carrier on, negative = off). The
frame's opening space is indistinguishable from the idle line before it, so it is
dropped to satisfy that mark-first requirement.
"""

from __future__ import annotations

SHORT_US = 345  # one short pulse (the symbol time base, measured from the remote)
LONG_US = 2 * SHORT_US  # one long pulse
FRAME_GAP_US = 10_000  # idle gap between repeated frames


def encode_frame(code: str, gap_us: int = FRAME_GAP_US) -> list[int]:
    """Return mark-first signed timings for a 13-bit binary ``code``."""
    timings: list[int] = []
    for index, bit in enumerate(code):
        space = SHORT_US if bit == "1" else LONG_US
        mark = LONG_US if bit == "1" else SHORT_US
        if index:  # drop the opening space; it is just the idle line
            timings.append(-space)
        timings.append(mark)
    timings.append(-gap_us)
    return timings

