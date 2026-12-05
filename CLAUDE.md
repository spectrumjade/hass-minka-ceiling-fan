# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Home Assistant **custom integration** (Marketplace custom repository; the Marketplace is HACS built into HA since 2026.11) that controls a Minka RF ceiling fan
by reproducing its handheld remote's sub-GHz signals. It does not talk to the fan
directly — it transmits raw OOK waveforms through Home Assistant's
`radio_frequency` transmitter building block (e.g. an ESPHome device with a CC1101
radio). The fan is one-way: there is no feedback, so every entity uses
**assumed/optimistic state**.

The user picks their **remote model** when adding the integration; the model is the
single source of truth for both the RF protocol and the fan's capabilities (speeds,
whether there's a light, whether it's reversible). Today the only supported model is
the **RC120-SL** (3-speed, 303.875 MHz), but the design is built to grow.

The integration code lives entirely in `custom_components/minka_ceiling_fan/`.

## Commands

```bash
pip install -r requirements_test.txt   # test deps (HA's official pytest-homeassistant, pins HA 2026.11+)
pytest                                  # run the whole suite
pytest tests/test_encoder.py           # one file
pytest tests/test_fan.py::test_name -k name   # one test
pytest --cov=custom_components.minka_ceiling_fan --cov-report=term-missing  # what CI runs
```

CI is split into two workflows: `.github/workflows/test.yml` runs the pytest
suite, and `.github/workflows/validate.yml` runs **hassfest** and **HACS**
validation (on every push/PR and on a daily schedule) — keep `manifest.json` and
`hacs.json` valid.

## Architecture

The signal path is layered, lowest to highest:

1. **`models.py`** — the per-remote-model registry. A frozen `RemoteModel` dataclass
   bundles the **wire protocol** (frequency, repeat count, frame layout
   `frame_head`/`frame_mid`/`dip_count`, the `command_bits` map, `release_command`)
   with the fan's **capabilities** (`speeds` ordered slow→fast, `has_light`,
   `reversible`), plus `build_code()` / `build_release_code()` / `is_valid_dips()`.
   `MODELS` maps `model_id` → `RemoteModel`; `RC120_SL` is the one real entry and
   `DEFAULT_MODEL_ID`. This is the single source of truth for both protocol and
   capabilities — everything downstream reads from the selected model.
2. **`encoder.py`** — `encode_frame()` turns a binary frame string into the
   mark-first signed-microsecond timing list HA's `radio_frequency` transmitter
   expects (`+` = carrier on, `-` = off). Mark width carries the bit value; the
   opening space is dropped because it's indistinguishable from idle. (The OOK
   symbol timing here is shared across the Minka remotes captured so far.)
3. **`transmit.py`** — `async_transmit(hass, model, transmitter, dips, command)` is
   the shared send helper. It mirrors the real remote's burst: button frame ×
   `model.repeat_count` followed by the key-release frame × `model.repeat_count`,
   all in **one** `OOKCommand` sent once (`repeat_count=0` — in `rf_protocols` it
   counts *additional* sends; ESPHome is told `repeat_count + 1`) at `model.frequency_hz` so the
   inter-frame gap applies uniformly. Both platforms call this.
4. **`fan.py` / `light.py` / `button.py`** — the entity platforms. All are
   assumed-state, resolve their model from `entry.runtime_data`, and use
   `RestoreEntity` so the optimistic state survives a restart (matching HA's own
   `honeywell_string_lights` / `novy_cooker_hood` reference integrations). `fan.py`
   maps percentages to `model.speeds`, remembers the last non-zero speed (defaulting
   to the fastest) for plain turn-on, and adds `FanEntityFeature.DIRECTION` +
   `async_set_direction` only when `model.reversible` (the reversible model must
   define `forward`/`reverse` command bits). `light.py` is ONOFF and sends the same
   single toggle code for on and off, but **only transmits when the requested state
   differs from the assumed state** — a redundant on/off is a no-op, so a HomeKit
   "all lights off" scene can't toggle an already-off light on. It's only set up
   when `model.has_light`. `button.py` is the companion **"Correct light state"
   button** (`EntityCategory.CONFIG`, also gated on `model.has_light`): pressing it
   flips the light's assumed state *without* transmitting, the only way to re-align
   HA whenever its belief drifts from reality (remote used, a weak transmission the
   fan missed, fixture power-cycled). Every RF transmit moves bulb and belief
   together, preserving any drift, so a no-RF flip is the only correction. It reaches
   the light via the `SIGNAL_LIGHT_SYNC` dispatcher signal (suffixed with the entry
   id).
5. **`receive.py`** — optional RF *receive* (HA 2026.11+). When the entry has a
   `CONF_RECEIVER`, `async_start_receiver_listener()` subscribes to that
   `radio_frequency` receiver via `async_subscribe_receiver`, tracking its
   availability so it (re)subscribes when the receiver loads late or after an
   ESPHome reconnect/reload. Each signal is debug-logged raw, then decoded by
   **`decoder.py`**: `decode_command()` (the inverse of the encoder) splits marks
   and spaces into short/long *per frame*, because receivers shorten marks and
   stretch spaces, and accepts a bit only when its mark and preceding space agree.
   It returns a `command_bits` key or `RELEASE`, or `None` for anything else (wrong
   length/fixed bits/DIPs, noise). `PressTracker` collapses the repeated frames of
   a held button into one press (a run ends at a release frame or 0.5 s silence).
   Frames heard while/just after we transmit the same model+DIPs are dropped as our
   own echo (`transmit.is_echo_window`, `ECHO_WINDOW` = 1 s). Each press goes out on
   the `SIGNAL_REMOTE_PRESS` dispatcher signal (suffixed with the entry id): the fan
   sets speed/off/direction and the light toggles its assumed state, with no RF
   sent. ESPHome's received signals carry no frequency, so filtering is by frame
   structure and DIPs. The decoder is locked against real CC1101 captures in
   `tests/fixtures/` (`test_decoder.py`).

Supporting files: **`const.py`** holds `DOMAIN`, the config keys
(`CONF_TRANSMITTER`, `CONF_DIPS`, `CONF_MODEL`, `CONF_RECEIVER`), and the `SIGNAL_LIGHT_SYNC` and `SIGNAL_REMOTE_PRESS`
dispatcher signals. **`__init__.py`** resolves the
model from `CONF_MODEL`, stashes `model` + `transmitter` + `dips` (+ optional `receiver`) in typed
`entry.runtime_data` (`MinkaCeilingFanData`), and forwards the LIGHT and BUTTON
platforms only when `model.has_light`. **`config_flow.py`** is
UI-only (no YAML): a model-picker step (`user`/`reconfigure`) then a device-details
step (`device`) that discovers `model.frequency_hz` OOK transmitters via
`async_get_transmitters` (plus an optional receiver picker from
`async_get_receivers`, shown only when compatible receivers exist; stored only when
chosen, and kept out of the unique id), validates DIPs against the model, and uses
`{transmitter}_{model_id}_{dips}` as the unique id. **Reconfigure** is supported and
can change the model, transmitter, and DIP switches after creation.

### Key conventions

- **DIP switches** are a `"0"/"1"` string whose length is the model's `dip_count`
  (4 for the RC120-SL, e.g. `"0000"`), DIP1 → bit 2, ON = `1`. Validated by
  `RemoteModel.is_valid_dips()` in both the model's frame assembly and the config
  flow.
- The protocol values in a `RemoteModel` (frequency, command bits, repeat count) and
  the encoder's symbol timing (`SHORT_US`) were reverse-engineered from `rtl_433`
  captures of a physical remote. **Do not change them speculatively** — they
  reproduce real captured waveforms byte for byte. The full record is in
  `remotes/DL-4103T02.md`.
- Tests in `test_encoder.py` lock the waveform against real captures and need no HA
  runtime. The HA-level tests use HA's official `pytest-homeassistant` package
  (the old `pytest-homeassistant-custom-component` is retired) with fixtures
  in `conftest.py` (`init_integration`, `sent_commands` which patches
  `transmit.async_send_command` to capture sent commands; `rf_receiver`, which sets up the real `radio_frequency`
  component with a mock receiver at the model's frequency, plus the
  `receiver_entry()` helper). `tests/const.py` exposes
  the default `MODEL` and an `expected_timings()` helper that builds the exact burst
  a command should produce. `test_init.py` registers a synthetic no-light/reversible
  model to exercise the capability branching without a second real capture.

## Adding support for another remote

Other Minka DIP-switch remotes (RC210, RC400, 6-speed variants, etc.) use different
command encodings and capabilities. Adding one is a **new `RemoteModel` entry in
`models.py`'s `MODELS`** plus a label in the config-flow picker (strings already use
a generic model select) — no entity-code changes needed for speeds/light/reverse,
since those are driven by the model. Populate the model only from a real `rtl_433`
capture; do not invent bit layouts. See the protocol section and open questions in
`remotes/DL-4103T02.md` — e.g. the hidden SW1/SW3/SW7 buttons (suspected speeds 4-6
on 6-speed units) are **not** one-hot and intentionally unsupported until
bench-tested, and `SW10` may be the reverse-direction button on reversible models.
