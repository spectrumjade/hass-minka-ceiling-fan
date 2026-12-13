"""Remote model definitions: protocol + capabilities, keyed by remote model.

The **remote model** is the reliable indicator of both the RF protocol and the
fan's capabilities. Branding follows the fan's design, not the electronics, so two
fans sold under different names can share one remote (and vice versa); the remote
is what actually determines the codes we send and the buttons that exist.

Each :class:`RemoteModel` bundles the wire protocol (frame layout, command
encoding, frequency, repeat count) with the user-visible capabilities (the ordered
speed list, whether there is a light, whether the fan is reversible). The entity
platforms and the transmit helper read everything from the selected model, so
adding support for another remote is a new :class:`RemoteModel` entry in
``MODELS`` -- validated against an ``rtl_433`` capture, see ``remotes/``. Do not
invent bit layouts speculatively; populate a model only from a real capture.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# Speed command names every fan model is expected to define (slowest to fastest is
# whatever order the model's ``speeds`` tuple lists). These names double as the
# keys into ``command_bits``.
#
# Direction command names are only required when ``reversible`` is True. They match
# Home Assistant's DIRECTION_FORWARD / DIRECTION_REVERSE constants so the fan
# platform can send ``command_bits[direction]`` directly.
DIRECTION_FORWARD = "forward"
DIRECTION_REVERSE = "reverse"


@dataclass(frozen=True)
class RemoteModel:
    """One supported remote: its wire protocol and the fan's capabilities.

    ``model_id`` is the stable key stored in the config entry; it must never
    change once released, since existing entries reference it. ``name`` is the
    human-facing label shown in the config flow's model picker and on the device.
    """

    model_id: str
    name: str
    manufacturer: str

    # --- Wire protocol -----------------------------------------------------
    frequency_hz: int
    # Times each frame is repeated in a single burst (button frame x N, then the
    # key-release frame x N), matching the remote's behavior.
    repeat_count: int
    frame_head: str  # fixed preamble bits, before the DIPs
    frame_mid: str  # fixed bits between the DIPs and the command field
    dip_count: int
    default_dips: str
    command_bits: Mapping[str, str]  # command name -> one-hot/command field
    release_command: str  # the empty command field of the key-release frame

    # --- Capabilities ------------------------------------------------------
    # Fan speeds, slowest to fastest, for percentage mapping. Each must be a key
    # of ``command_bits``.
    speeds: tuple[str, ...]
    has_light: bool
    reversible: bool

    # Optional model-specific behavior; RC120 defaults remain unchanged.
    frame_gap_us: int = 10_000
    release_repeat_count: int | None = None
    direction_toggle: bool = False
    light_commands: tuple[str, ...] = ("light",)
    configurable_dimmer: bool = False
    confirm_frames: int = 1

    def is_valid_dips(self, dips: str) -> bool:
        """Return whether ``dips`` is a valid DIP string for this model."""
        return len(dips) == self.dip_count and set(dips) <= {"0", "1"}

    def _frame(self, dips: str, command_field: str) -> str:
        """Assemble a frame from the DIP switches and a command field."""
        if not self.is_valid_dips(dips):
            raise ValueError(
                f"dips must be {self.dip_count} bits of 0/1, got {dips!r}"
            )
        return f"{self.frame_head}{dips}{self.frame_mid}{command_field}"

    def build_code(self, dips: str, command: str) -> str:
        """Assemble the frame for ``command`` with the given DIP switches."""
        return self._frame(dips, self.command_bits[command])

    def build_release_code(self, dips: str) -> str:
        """Assemble the all-zero-command "key release" frame the remote sends
        after every button press."""
        return self._frame(dips, self.release_command)


# --- RC120-SL (Minka RC120 / OEM DL-4103T02) ------------------------------
# Reverse-engineered from rtl_433 captures of a physical 3-speed RC120-SL unit.
# The full record (frame layout, every DIP combination, raw captures) is in
# remotes/DL-4103T02.md. Do not change these constants speculatively.
RC120_SL = RemoteModel(
    model_id="rc120_sl",
    name="Minka RC120-SL (3-speed)",
    manufacturer="Minka",
    # The remote's measured carrier (the FCC grant lists 303.914 MHz). The
    # nominal "304 MHz" is too far off for a narrow-band receiver to hear it.
    frequency_hz=303_875_000,
    repeat_count=4,
    frame_head="01",  # fixed preamble, bits 0-1
    frame_mid="1",  # fixed bit 6, between the DIPs and the command
    dip_count=4,
    default_dips="0000",  # this remote's DIPs are all OFF
    command_bits={
        "off": "000010",
        "low": "001000",
        "medium": "010000",
        "high": "100000",
        "light": "000001",  # bit 12, confirmed against the real remote
    },
    release_command="000000",
    speeds=("low", "medium", "high"),
    has_light=True,
    reversible=False,
)


# CR400T / RC400. Flipper CAME keys omit the leading short mark and use
# the opposite bit convention to this integration (1 = long mark).
# Inverting the captured 12 bits therefore gives the physical DIP order,
# dimmer enabled = 1, and the inverted command bits. Prefix the start mark.
RC400 = RemoteModel(
    model_id="rc400",
    name="Minka RC400 / CR400T (6-speed)",
    manufacturer="Minka",
    frequency_hz=303_875_000,
    repeat_count=8,
    frame_head="0",
    frame_mid="1",
    dip_count=5,
    default_dips="00000",
    command_bits={
        "off": "000010",
        "speed_1": "001000",
        "speed_2": "001010",
        "speed_3": "010000",
        "speed_4": "011000",
        "speed_5": "100010",
        "speed_6": "100000",
        "reverse": "000100",
        "light": "000001",  # lower light
        "light_upper": "001001",
    },
    release_command="000000",
    speeds=("speed_1", "speed_2", "speed_3", "speed_4", "speed_5", "speed_6"),
    has_light=True,
    reversible=True,
    frame_gap_us=12_000,
    release_repeat_count=3,
    direction_toggle=True,
    light_commands=("light", "light_upper"),
    configurable_dimmer=True,
    confirm_frames=2,
)


# DL-4111G-01 (FCC ID Y7ZDL4111T). Confirmed from Flipper RAW
# captures of all six buttons and four distinct eight-switch addresses.
DL4111G = RemoteModel(
    model_id="dl4111g",
    name="Minka DL-4111G-01 (3-speed, dual light)",
    manufacturer="Minka",
    frequency_hz=303_875_000,
    repeat_count=8,
    frame_head="0",
    frame_mid="",
    dip_count=8,
    default_dips="00000000",
    command_bits={
        "off": "1010",
        "low": "0010",
        "medium": "0100",
        "high": "1000",
        "light": "1001",
        "light_upper": "0101",
    },
    release_command="0000",
    speeds=("low", "medium", "high"),
    has_light=True,
    reversible=False,
    frame_gap_us=11_700,
    release_repeat_count=3,
    light_commands=("light", "light_upper"),
    confirm_frames=2,
)


# Every supported remote, keyed by ``model_id``. Add new models here.
MODELS: Mapping[str, RemoteModel] = {
    RC120_SL.model_id: RC120_SL,
    RC400.model_id: RC400,
    DL4111G.model_id: DL4111G,
}

# Model the config flow's picker defaults to.
DEFAULT_MODEL_ID = RC120_SL.model_id


def get_model(model_id: str) -> RemoteModel:
    """Return the :class:`RemoteModel` for ``model_id``.

    Raises ``KeyError`` if unknown; callers that load from a config entry should
    handle a model that is no longer supported.
    """
    return MODELS[model_id]

