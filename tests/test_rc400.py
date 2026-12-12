"""RC400T protocol tests against physical Flipper Zero captures."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import unittest

from custom_components.minka_ceiling_fan.decoder import (
    PressTracker, RELEASE, decode_command,
)
from custom_components.minka_ceiling_fan.encoder import encode_frame
from custom_components.minka_ceiling_fan.models import RC400

COMMANDS = {
    0x37: "speed_1", 0x35: "speed_2", 0x2F: "speed_3",
    0x27: "speed_4", 0x1D: "speed_5", 0x1F: "speed_6",
    0x3D: "off", 0x3B: "reverse", 0x36: "light_upper",
    0x3E: "light", 0x3F: RELEASE,
}


class TestRC400(unittest.TestCase):
    def test_captures(self):
        fixture = Path(__file__).parent / "fixtures/cr400t_flipper_frames.txt"
        for line in fixture.read_text().splitlines():
            if line.startswith("#"):
                continue
            name, key_hex, raw = line.split("|")
            with self.subTest(name=name, key=key_hex):
                dips = name[:5]
                model = replace(RC400, frame_mid="0") if "dim_off" in name else RC400
                key = int(key_hex, 16)
                command = COMMANDS[key & 0x3F]
                code = (model.build_release_code(dips) if command == RELEASE
                        else model.build_code(dips, command))
                # Wire convention is opposite to Flipper's 12-bit key.
                self.assertEqual(code, "0" + format(key ^ 0xFFF, "012b"))
                self.assertEqual(decode_command(model, dips, [int(v) for v in raw.split(",")]), command)

    def test_every_address_command_and_dimmer_mode(self):
        for bits, dim in product(product("01", repeat=5), ("0", "1")):
            dips = "".join(bits)
            model = replace(RC400, frame_mid=dim)
            for command in [*model.command_bits, RELEASE]:
                with self.subTest(dips=dips, dim=dim, command=command):
                    code = (model.build_release_code(dips) if command == RELEASE
                            else model.build_code(dips, command))
                    waveform = encode_frame(code, model.frame_gap_us)
                    self.assertEqual(waveform[0], 345)
                    self.assertEqual(waveform[-1], -12_000)
                    self.assertEqual(decode_command(model, dips, waveform), command)
                    other = format(int(dips, 2) ^ 1, "05b")
                    self.assertIsNone(decode_command(model, other, waveform))
                    self.assertIsNone(decode_command(replace(model, frame_mid=str(1-int(dim))), dips, waveform))

    def test_press_latches_until_release(self):
        tracker = PressTracker(RC400.confirm_frames)
        self.assertEqual([tracker.feed("speed_5", i * .025) for i in range(8)],
                         [None, "speed_5"] + [None] * 6)
        self.assertIsNone(tracker.feed("speed_6", .2))
        self.assertIsNone(tracker.feed(RELEASE, .225))
        self.assertIsNone(tracker.feed("reverse", .35))
        self.assertEqual(tracker.feed("reverse", .375), "reverse")

    def test_light_tap_and_hold(self):
        tracker = PressTracker(RC400.confirm_frames)
        for i in range(8):
            self.assertIsNone(tracker.feed("light", i * .025))
        self.assertEqual(tracker.feed(RELEASE, .2), "light")
        self.assertIsNone(tracker.feed(RELEASE, .225))
        for i in range(171):
            self.assertIsNone(tracker.feed("light", 1 + i * .025))
        self.assertIsNone(tracker.feed(RELEASE, 5.3))
        self.assertIsNone(tracker.feed("light_upper", 6.0))
        self.assertIsNone(tracker.feed("light_upper", 6.025))
        self.assertEqual(tracker.feed(RELEASE, 6.05), "light_upper")
