# Minka Ceiling Fan (RF)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.5%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Control a **Minka RF ceiling fan** from Home Assistant.

Minka makes a range of RF-controlled products under different product lines. This
integration is built to grow across them; its first supported product type is the
**3-speed ceiling fan** driven by the DIP-switch **RC120** remote.

The fan's handheld remote talks over sub-GHz RF (~304 MHz OOK). This integration
reproduces those signals through Home Assistant's `radio_frequency` transmitter
platform, so any compatible transmitter (for example an ESPHome device with a
CC1101) becomes your bridge to the fan.

## Features
- **Fan** entity with speed control.
- **Light** entity for the remote's light toggle.
- **UI configuration**

## Requirements
- Home Assistant **2026.5 or newer**
- A working `radio_frequency` **transmitter** entity tuned to **304 MHz, OOK** -
  e.g. an [ESPHome](https://esphome.io/) device with a
  [CC1101](https://esphome.io/components/cc1101/) radio. Make sure it is set up as
  a *transmitter*.

## Compatibility
This integration speaks the Minka **DIP-switch** remote protocol that operates
over 304 MHz. The following models of remote control are known to be compatible:

|       | Model | Buttons | DIP switches | Notes |
| ----- | ----- | ------- | ------------ | ----- |
| <img src="/images/remotes/rc120/rc120-sl.jpg" width="200" alt="Minka RC120-SL remote" /> | **RC120** / **DL-4103T02** | 5: low / medium / high / off, plus light toggle | 4-position | Also seems to be used in certain Hampton Bay models. See [reverse-engineering notes](remotes/DL-4103T02.md). |

**Learning remotes are not supported.** Certain Minka systems (often marketed
as "256-bit") have **no DIP switches** and pair with a *learn* button on the
receiver.

**Got a different DIP-switch remote?** Other 32-bit / DIP-switch Minka remotes (such
as the eight-switch **RC210** and **RC400**) use a different bit layout and command
encoding, so they won't work as-is. Please
[open an issue](https://github.com/spectrumjade/hass-minka-ceiling-fan/issues) or a pull
request; a capture of your remote with
[`rtl_433`](https://github.com/merbanan/rtl_433) is usually all it takes to add it.

## Installation
### HACS (recommended)
1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/spectrumjade/hass-minka-ceiling-fan` with category
   **Integration**.
3. Install **Minka Ceiling Fan (RF)** and restart Home Assistant.

### Manual
1. Copy `custom_components/minka_ceiling_fan/` into your `config/custom_components/`
   directory.
2. Restart Home Assistant.

## Configuration
1. Go to **Settings → Devices & Services → Add Integration** and search for
   **Minka Ceiling Fan (RF)**.
2. Choose your `radio_frequency` transmitter and give the fan a name.
3. Enter the **DIP switches**: four bits matching the switches in your remote's
   battery compartment, in order (off = `0`, on = `1`). If you've never touched
   them, leave the default `0000`.

This creates one device with a `fan` entity and a `light` entity.

Because the fan offers no feedback, both entities use **assumed state**: Home
Assistant shows its best guess of the current state, the same way the remote works.
If it ever drifts out of sync, just send the command again.

## Troubleshooting
- **"No transmitter supports 304 MHz OOK."** Your `radio_frequency` transmitter
  isn't set up or doesn't advertise that frequency. Confirm the entity exists, is a
  transmitter (not receiver-only), and is tuned to 304 MHz.
- **Nothing happens when I send a command.** Verify the transmitter works
  independently, and that it's within range of the fan. A tool like the inexpensive
  RTL-SDR and [`rtl_433`](https://github.com/merbanan/rtl_433) is handy to confirm
  signals are going out.
- **Different DIP switches or another Minka fan.** Make sure your dip switch
  settings match what is set on your remote.

## License

Released under the [MIT License](LICENSE).
