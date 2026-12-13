"""Constants for the Minka Ceiling Fan integration.

The RF protocol and per-fan capabilities live in :mod:`.models`, keyed by remote
model. This module holds only the integration-wide identifiers and config entry
keys that are independent of which remote a user picked.
"""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "minka_ceiling_fan"

# Config entry keys.
CONF_TRANSMITTER: Final = "transmitter"
CONF_DIPS: Final = "dips"
CONF_MODEL: Final = "model"
CONF_DIMMER: Final = "dimmer"
CONF_UPPER_LIGHT: Final = "upper_light"
CONF_LIMIT_TO_THREE_SPEEDS: Final = "limit_to_three_speeds"
ATTR_PHYSICAL_SPEED: Final = "physical_speed"
# Optional radio_frequency receiver used to hear the physical remote.
CONF_RECEIVER: Final = "receiver"

# Dispatcher signal (suffixed with the entry id) the light-sync button sends to
# tell the light its assumed state was toggled externally, with no RF involved.
SIGNAL_DIRECTION_SYNC: Final = f"{DOMAIN}_direction_sync"
SIGNAL_LIGHT_SYNC: Final = f"{DOMAIN}_light_sync"

# Dispatcher signal (suffixed with the entry id) carrying the command name of each
# button press decoded from the physical remote by the RF receiver.
SIGNAL_REMOTE_PRESS: Final = f"{DOMAIN}_remote_press"

