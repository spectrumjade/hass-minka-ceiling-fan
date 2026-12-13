# Minka Ceiling Fan (RF)
[![Home Assistant Marketplace: custom repository](https://img.shields.io/badge/Marketplace-custom%20repository-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Control a **Minka RF ceiling fan** from Home Assistant.

Minka makes a range of RF-controlled products under different product lines. This
integration supports the **3-speed RC120**, **6-speed RC400 / CR400T**, and
**3-speed DL-4111G-01** DIP-switch remotes.

The fan's handheld remote talks over sub-GHz RF (303.875 MHz OOK). This integration
reproduces those signals through Home Assistant's `radio_frequency` transmitter
platform, so any compatible transmitter (for example an ESPHome device with a
CC1101) becomes your bridge to the fan.

## Features
- **Fan** entity with speed control.
- **Light** entity for the remote's light toggle.
- *Optional:* follows the physical remote, so the fan and light stay in sync when
  someone uses it.
- **UI configuration**

## Requirements
- Home Assistant **2026.11 or newer**
- A working `radio_frequency` **transmitter** entity covering **303.875 MHz, OOK** -
  e.g. an [ESPHome](https://esphome.io/) device with a
  [CC1101](https://esphome.io/components/cc1101/) radio. Make sure it is set up as
  a *transmitter*.
- *Optional:* a `radio_frequency` **receiver** entity tuned to the same
  frequency, to hear the physical remote (see
  [Listening to the remote](#listening-to-the-remote-experimental)).

## Compatibility
This integration speaks the Minka **DIP-switch** remote protocol that operates
over 303.875 MHz. The following models of remote control are known to be compatible:

|       | Model | Buttons | DIP switches | Notes |
| ----- | ----- | ------- | ------------ | ----- |
| <img src="/images/remotes/rc120/rc120-sl.jpg" width="200" alt="Minka RC120-SL remote" /> | **RC120** / **DL-4103T02** | 5: low / medium / high / off, plus light toggle | 4-position | Also seems to be used in certain Hampton Bay models. See [reverse-engineering notes](remotes/DL-4103T02.md). |
| | **RC400 / CR400T** | 6 speeds, off, reverse, upper/lower light | 5-position + separate dimmer switch | Experimental; decoded from real Flipper Zero captures. See [protocol notes](remotes/CR400T.md). |
| | **DL-4111G-01** | 3 speeds, off, upper/lower light | 8-position (two banks of four) | Experimental; decoded from real Flipper Zero captures. See [protocol notes](remotes/DL-4111G-01.md). |

**Address-less learning remotes are not supported.** Certain Minka systems (often marketed
as "256-bit") have **no DIP switches** and pair with a *learn* button on the
receiver.

**Got a different DIP-switch remote?** Other 32-bit / DIP-switch Minka remotes (such
as the **RC210**) use a different bit layout and command
encoding, so they won't work as-is. Please
[open an issue](https://github.com/spectrumjade/hass-minka-ceiling-fan/issues) or a pull
request; a capture of your remote with
[`rtl_433`](https://github.com/merbanan/rtl_433) is usually all it takes to add it.

## Installation
### Marketplace (recommended)
This integration is a custom repository in the Home Assistant Marketplace
(formerly HACS):

1. Go to **Settings → Marketplace** and select **Add from link** (upper-right).
2. Enter `spectrumjade/hass-minka-ceiling-fan` and select **Add**. The
   Marketplace asks you to connect GitHub first if you haven't.
3. Open **Minka Ceiling Fan (RF)** in the list and select **Install**.

### Manual
1. Copy `custom_components/minka_ceiling_fan/` into your `config/custom_components/`
   directory.
2. Restart Home Assistant.

## Configuration
1. Go to **Settings → Devices & Services → Add Integration** and search for
   **Minka Ceiling Fan (RF)**.
2. Choose your `radio_frequency` transmitter and give the fan a name. If you
   have a compatible `radio_frequency` receiver, you can optionally pick it too.
3. Enter the **DIP switches** matching the switches in your remote's battery
   compartment, in order (off = `0`, on = `1`): four bits for RC120, five for RC400, and eight for DL-4111G-01
   (left bank switches 1–4 followed by right bank switches 1–4).
   For RC400 also match the separate DIMMER / ON/OFF switch. For RC400 and
   DL-4111G-01, enable the upper light only if the fan has a separate uplight.
4. For RC400/CR400T, optionally enable **Limit fan to first 3 speeds**. This
   exposes three selectable speeds (33%, 66%, 100% → physical speeds 1, 2, 3)
   instead of six, so Home Assistant can present discrete speed buttons.
   The setting defaults to off and is available when reconfiguring an existing fan.
   The physical remote still works at all six speeds; with a receiver, speeds
   4–6 show as High (100%) in limited mode. The fan's `physical_speed` attribute
   records the last assumed physical speed (0 when off), even when limited.
   Turning on or setting a speed from HA never sends speeds 4–6 in limited mode.

This creates a device with a fan entity and a light entity (two lights if enabled
for RC400 or DL-4111G-01). RC400 direction is a toggle with assumed state; use the direction correction
button to align it without RF. Brightness cannot
be measured over RF and no brightness slider is exposed.

Because the fan offers no feedback, both entities use **assumed state**: Home
Assistant shows its best guess of the current state, the same way the remote works.
If it ever drifts out of sync, just send the command again.

## Listening to the remote (experimental)
Home Assistant 2026.11 added RF *receive* support. If you pick a receiver when
setting up (or reconfiguring) the fan, the integration listens for the physical
remote and updates the fan and light whenever someone uses it: the speed and off
buttons set the fan's state, and the light button toggles the light's assumed
state. Nothing is transmitted in response.

- Only frames from a remote with **your fan's DIP switches** count, so other
  fans' remotes are ignored.
- Each button press counts once. RC400 and DL-4111G-01 wait for a confirmed short light press
  and release before toggling; long holds change brightness on the fan and are
  not interpreted as on/off toggles. Timing is heuristic and missed release
  frames may prevent a state update. Use the light correction button if needed.
- For a second after Home Assistant transmits, frames for this fan are ignored,
  so a receiver hearing Home Assistant's own transmission doesn't count it as a
  press.

**Tune the receiver to the remote's real frequency.** The RC120-SL's carrier is
about **303.875 MHz**, not the nominal 304 MHz, and at 304.000 MHz a CC1101
receiver missed the presses. With ESPHome, set the CC1101's
`frequency: 303.875MHz` and otherwise leave the CC1101 defaults alone; extra gain
mostly adds noise. Each `ir_rf_proxy` must also report `frequency: 303.875MHz` so
Home Assistant offers it for this fan.

To see what the receiver hears, enable debug logging:

```yaml
logger:
  logs:
    custom_components.minka_ceiling_fan: debug
```

Each received signal is logged as `raw RF signal from <receiver> ... timings`,
each decoded press as `remote pressed '<button>'`, and every command Home
Assistant sends as `Transmitting ...`.

## Troubleshooting
- **"No transmitter supports 303.875 MHz OOK"** (or the receiver field is
  missing). Your `radio_frequency` transmitter or receiver isn't set up, or doesn't
  report a frequency range covering 303.875 MHz. Confirm the entity exists and is a
  transmitter (not receiver-only). With ESPHome, set each `ir_rf_proxy`'s
  `frequency: 303.875MHz`.
- **Nothing happens when I send a command.** Verify the transmitter works
  independently, and that it's within range of the fan. A tool like the inexpensive
  RTL-SDR and [`rtl_433`](https://github.com/merbanan/rtl_433) is handy to confirm
  signals are going out.
- **Different DIP switches or another Minka fan.** Make sure your dip switch
  settings match what is set on your remote.

## License

Released under the [MIT License](LICENSE).

