# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Home Assistant **custom integration** (HACS) that controls a Minka RF ceiling fan
by reproducing its handheld remote's sub-GHz signals. It does not talk to the fan
directly — it transmits raw OOK waveforms at 304 MHz through Home Assistant's
`radio_frequency` transmitter building block (e.g. an ESPHome device with a CC1101
radio). The fan is one-way: there is no feedback, so every entity uses
**assumed/optimistic state**.

The integration code lives entirely in `custom_components/minka_ceiling_fan/`.

## Commands

```bash
pip install -r requirements_test.txt   # test deps (pins HA 2026.5+ via pytest-homeassistant-custom-component)
pytest                                  # run the whole suite
pytest tests/test_encoder.py           # one file
pytest tests/test_fan.py::test_name -k name   # one test
pytest --cov=custom_components.minka_ceiling_fan --cov-report=term-missing  # what CI runs
```

CI (`.github/workflows/ci.yml`) additionally runs **hassfest** and **HACS
validation** on every push — keep `manifest.json` and `hacs.json` valid.

## Architecture

The signal path is layered, lowest to highest:

1. **`const.py`** — protocol definition and frame assembly. Defines the 13-bit
   frame layout (`FRAME_HEAD` + 4 DIP bits + `FRAME_MID` + 6-bit one-hot command),
   the `COMMAND_BITS` map (off/low/medium/high/light), and `build_code()` /
   `build_release_code()` which assemble a binary string from DIP switches + a
   command name. This is the single source of truth for the protocol.
2. **`encoder.py`** — `encode_frame()` turns a 13-bit binary string into the
   mark-first signed-microsecond timing list HA's `radio_frequency` transmitter
   expects (`+` = carrier on, `-` = off). Mark width carries the bit value; the
   opening space is dropped because it's indistinguishable from idle.
3. **`transmit.py`** — `async_transmit()` is the shared send helper. It mirrors the
   real remote's burst: button frame × `REPEAT_COUNT` (4) followed by the key-release
   frame × `REPEAT_COUNT`, all in **one** `OOKCommand` (`repeat_count=1`) so the
   inter-frame gap applies uniformly. Both platforms call this.
4. **`fan.py` / `light.py`** — the two entity platforms. Both are assumed-state.
   `fan.py` maps percentages to the `SPEED_LIST` (low/medium/high) and remembers the
   last non-zero speed for plain turn-on. `light.py` is ONOFF and sends the same
   single toggle code for both on and off.

Supporting files: **`__init__.py`** sets up/unloads the FAN and LIGHT platforms and
stashes `transmitter` + `dips` in typed `entry.runtime_data`
(`MinkaCeilingFanData`). **`config_flow.py`** is UI-only (no YAML): it discovers
304 MHz OOK transmitters via `async_get_transmitters`, validates the 4-bit DIP
string, and uses `{transmitter}_{dips}` as the unique id.

### Key conventions

- **DIP switches** are a 4-char `"0"/"1"` string (e.g. `"0000"`), DIP1 → bit 2,
  ON = `1`. They are validated in both `const._frame()` and the config flow.
- The protocol constants (`SHORT_US`, `FREQUENCY_HZ`, command bits, repeat count)
  were reverse-engineered from `rtl_433` captures of a physical remote. **Do not
  change them speculatively** — they reproduce real captured waveforms byte for
  byte. The full reverse-engineering record is in `remotes/DL-4103T02.md`.
- Tests in `test_encoder.py` lock the waveform against real captures and need no HA
  runtime. The HA-level tests use `pytest-homeassistant-custom-component` fixtures
  in `conftest.py` (`init_integration`, `sent_commands` which patches
  `transmit.async_send_command` to capture sent commands). `tests/const.py`
  provides `expected_timings()` to build the exact burst a command should produce.

## Adding support for another remote

Other Minka DIP-switch remotes (RC210, RC400, etc.) use different bit layouts and
command encodings. Adding one means new entries/logic in `const.py` (frame layout
and command bits), validated against an `rtl_433` capture — see the protocol section
and open-questions in `remotes/DL-4103T02.md`. The hidden SW1/SW3/SW7 buttons there
are **not** one-hot and intentionally unsupported until bench-tested.
