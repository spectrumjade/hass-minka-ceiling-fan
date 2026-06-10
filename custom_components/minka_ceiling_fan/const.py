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

# Dispatcher signal (suffixed with the entry id) the light-sync button sends to
# tell the light its assumed state was toggled externally, with no RF involved.
SIGNAL_LIGHT_SYNC: Final = f"{DOMAIN}_light_sync"
