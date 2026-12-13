"""Decode the physical remote's frames from received RF timings.

This is the inverse of :mod:`.encoder`. A received signal is one frame in the
same mark-first signed-microsecond convention we transmit with (``+`` = carrier
on, ``-`` = off), usually followed by the receiver's trailing idle space. Each bit
is a space followed by a mark:

    bit 1 = short space + long mark
    bit 0 = long space + short mark

(the opening space of bit 0 is the idle line, so bit 0 is a mark alone).

Receivers distort the widths: a CC1101 behind ESPHome shortens marks and
lengthens spaces by up to ~100 us, more on weak signals. So pulses are not
compared with a fixed threshold. Instead, within each frame, marks are split into
short/long at the midpoint of the shortest and longest mark, and spaces likewise.
A bit is accepted only when its mark and the space before it **agree** (long mark
after a short space, or short mark after a long space). Weak or clipped frames
where they disagree are dropped rather than guessed, as are frames with the wrong
length, wrong fixed bits, or other DIP switches: missing a frame is harmless (the
remote repeats each one many times), misreading one is not.

:class:`PressTracker` then turns the stream of decoded frames into button
presses. The remote repeats the command frame for as long as the button is held
(about every 25 ms), then sends a few "key release" frames. One press is one run
of the same command, ended by a release frame or by silence.
"""

from __future__ import annotations

from collections.abc import Sequence

from .encoder import LONG_US, SHORT_US
from .models import RemoteModel

# Name returned for the all-zero "key release" frame.
RELEASE = "release"

# Widths outside this range are not the remote's pulses (noise, or merged pulses).
_MIN_PULSE_US = SHORT_US * 3 // 10
_MAX_PULSE_US = LONG_US * 2
# The longest mark (or space) must be at least this much longer than the shortest
# for the frame to contain both a clear short and a clear long width.
_MIN_LONG_SHORT_RATIO = 1.6


def frame_bits(timings: Sequence[int], bit_count: int) -> str | None:
    """Return the ``bit_count``-bit string in ``timings``, or ``None``.

    ``timings`` is one received frame, mark first; trailing idle spaces are
    ignored. ``None`` means the signal is not a clean frame of that length.
    """
    end = len(timings)
    while end and timings[end - 1] < 0:
        end -= 1
    values = list(timings[:end])
    if len(values) != 2 * bit_count - 1:
        return None
    # Strictly alternating, mark first: marks at even indexes, spaces at odd.
    if any((value > 0) != (index % 2 == 0) for index, value in enumerate(values)):
        return None
    marks = values[0::2]
    spaces = [-value for value in values[1::2]]
    widths = marks + spaces
    if min(widths) < _MIN_PULSE_US or max(widths) > _MAX_PULSE_US:
        return None
    if max(marks) < _MIN_LONG_SHORT_RATIO * min(marks) or max(
        spaces
    ) < _MIN_LONG_SHORT_RATIO * min(spaces):
        return None
    mark_split = (min(marks) + max(marks)) / 2
    space_split = (min(spaces) + max(spaces)) / 2

    bits = ["1" if marks[0] > mark_split else "0"]
    for mark, space in zip(marks[1:], spaces, strict=True):
        long_mark = mark > mark_split
        short_space = space < space_split
        if long_mark != short_space:
            return None
        bits.append("1" if long_mark else "0")
    return "".join(bits)


def decode_command(model: RemoteModel, dips: str, timings: Sequence[int]) -> str | None:
    """Return the command a received frame carries for this remote, or ``None``.

    The result is a key of ``model.command_bits`` or :data:`RELEASE`. Frames
    from a remote with other DIP switches, unknown command fields and anything
    that is not a clean frame all give ``None``.
    """
    head, mid = model.frame_head, model.frame_mid
    command_length = len(model.release_command)
    bits = frame_bits(
        timings, len(head) + model.dip_count + len(mid) + command_length
    )
    if bits is None and head == "0" and len(head) + model.dip_count + len(mid) + command_length == 13:
        # RC400 and DL4111G can have uniform payloads (e.g. all DIPs off,
        # release). The generic adaptive decoder needs two pulse classes.
        # Accept a uniform payload only when every pair agrees by ratio.
        values = list(timings)
        while values and values[-1] < 0:
            values.pop()
        if len(values) == 25 and 180 <= values[0] <= 500:
            pairs = list(zip(values[1::2], values[2::2], strict=True))
            if all(180 <= -space <= 850 and 180 <= mark <= 850
                   and 780 <= mark - space <= 1250
                   and abs(mark + space) >= 120 for space, mark in pairs):
                payload = "".join("1" if mark > -space else "0"
                                  for space, mark in pairs)
                if len(set(payload)) == 1:
                    bits = "0" + payload
    if bits is None:
        return None
    dips_start = len(head)
    mid_start = dips_start + model.dip_count
    command_start = mid_start + len(mid)
    if (
        bits[:dips_start] != head
        or bits[dips_start:mid_start] != dips
        or bits[mid_start:command_start] != mid
    ):
        return None
    field = bits[command_start:]
    if field == model.release_command:
        return RELEASE
    for command, command_bits in model.command_bits.items():
        if command_bits == field:
            return command
    return None


class PressTracker:
    """Collapse a stream of decoded frames into individual button presses."""

    # Silence (seconds) after which the next command frame is a new press even
    # without a release frame in between (e.g. the release frames were lost).
    # Frames of one held press arrive ~25 ms apart; a few may be dropped.
    PRESS_GAP = 0.5

    def __init__(self, confirm_frames: int = 1) -> None:
        """Start with no press in progress."""
        self._command: str | None = None
        self._last_frame = 0.0
        self._confirm_frames = confirm_frames
        self._candidate: str | None = None
        self._count = 0
        self._press_started: float = 0.0

    def feed(self, command: str, now: float) -> str | None:
        """Record a decoded frame received at ``now`` (monotonic seconds).

        Returns the command when the frame starts a new press, else ``None``.
        """
        if self._confirm_frames > 1:
            # CR400 may emit a different command for a single frame during
            # release. Require consecutive matches and latch until release
            # or silence rather than interpreting that as a new press.
            if now - self._last_frame > self.PRESS_GAP:
                self._candidate = self._command = None
                self._count = 0
            self._last_frame = now
            if command == RELEASE:
                pressed = self._command
                duration = now - self._press_started
                self._candidate = self._command = None
                self._count = 0
                # A light tap toggles on release; a hold dims instead.
                # The brightness and resulting on/off state are not observable.
                if pressed in ("light", "light_upper") and duration < 0.65:
                    return pressed
                return None
            if self._command is not None:
                return None
            if command != self._candidate:
                self._candidate = command
                self._count = 0
                self._press_started = now
            self._count += 1
            if self._count >= self._confirm_frames:
                self._command = command
                if command in ("light", "light_upper"):
                    return None  # defer until release to distinguish a hold
                return command
            return None
        previous, last_frame = self._command, self._last_frame
        self._last_frame = now
        if command == RELEASE:
            self._command = None
            return None
        self._command = command
        if command == previous and now - last_frame <= self.PRESS_GAP:
            return None  # the same button, still held
        return command

