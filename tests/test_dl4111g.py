"""DL-4111G-01 protocol tests against physical Flipper Zero captures."""
from itertools import product
from pathlib import Path
import unittest

from custom_components.minka_ceiling_fan.decoder import (
    PressTracker, RELEASE, decode_command,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import DL4111G


class TestDL4111G(unittest.TestCase):
    def test_captured_frames(self):
        fixture = Path(__file__).parent / "fixtures/dl4111g_flipper_frames.txt"
        for line in fixture.read_text().splitlines():
            if line.startswith("#"):
                continue
            dips, command, expected, raw = line.split("|")
            with self.subTest(dips=dips, command=command):
                code = (DL4111G.build_release_code(dips) if command == RELEASE
                        else DL4111G.build_code(dips, command))
                self.assertEqual(code, expected)
                timings = [int(value) for value in raw.split(",")]
                self.assertEqual(decode_command(DL4111G, dips, timings), command)

    def test_all_addresses_and_commands(self):
        for bits in product("01", repeat=8):
            dips = "".join(bits)
            for command in [*DL4111G.command_bits, RELEASE]:
                with self.subTest(dips=dips, command=command):
                    code = (DL4111G.build_release_code(dips) if command == RELEASE
                            else DL4111G.build_code(dips, command))
                    waveform = encode_frame(code, DL4111G.frame_gap_us)
                    other = format(int(dips, 2) ^ 1, "08b")
                    self.assertEqual(waveform[-1], -11_700)
                    self.assertEqual(decode_command(DL4111G, dips, waveform), command)
                    self.assertIsNone(decode_command(DL4111G, other, waveform))

    def test_remote_press_and_release(self):
        tracker = PressTracker(DL4111G.confirm_frames)
        self.assertIsNone(tracker.feed("high", 0))
        self.assertEqual(tracker.feed("high", .025), "high")
        self.assertIsNone(tracker.feed("high", .05))
        self.assertIsNone(tracker.feed(RELEASE, .075))
        for command, start in (("light", 1.0), ("light_upper", 2.0)):
            for i in range(8):
                self.assertIsNone(tracker.feed(command, start + i * .025))
            self.assertEqual(tracker.feed(RELEASE, start + .2), command)
            self.assertIsNone(tracker.feed(RELEASE, start + .225))
        for i in range(40):
            self.assertIsNone(tracker.feed("light", 3 + i * .025))
        self.assertIsNone(tracker.feed(RELEASE, 4.0))
