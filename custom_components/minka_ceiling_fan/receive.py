"""Listen to an optional radio_frequency receiver for the physical remote.

Home Assistant 2026.11 added RF *receive* support: a receiver entity hands out
:class:`RadioFrequencyReceivedSignal` objects carrying signed-microsecond timings
in the same mark/space convention we transmit with.

Each signal is decoded (see :mod:`.decoder`) against this fan's model and DIP
switches; frames from other remotes, noise and our own transmissions (see
:func:`.transmit.is_echo_window`) are ignored. Each new button press is sent to
the fan and light entities over the ``SIGNAL_REMOTE_PRESS`` dispatcher signal
(suffixed with the entry id) so their assumed state follows the remote. Raw
signals and decoded presses are logged at debug level::

    logger:
      logs:
        custom_components.minka_ceiling_fan: debug

The subscription follows the receiver's availability the same way HA's
``RadioFrequencyReceiverConsumerEntity`` does: it subscribes while the receiver
entity is available and re-subscribes when it comes back (e.g. after an ESPHome
reconnect or reload), so it survives the receiver loading after this entry.
"""

from __future__ import annotations

import logging
import time

from homeassistant.components.radio_frequency import (
    RadioFrequencyReceivedSignal,
    async_subscribe_receiver,
)
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event

from .decoder import PressTracker, decode_command
from .models import RemoteModel
from .transmit import is_echo_window

_LOGGER = logging.getLogger(__name__)


def _is_available(state: State | None) -> bool:
    return state is not None and state.state != STATE_UNAVAILABLE


@callback
def async_start_receiver_listener(
    hass: HomeAssistant,
    receiver: str,
    name: str,
    model: RemoteModel,
    dips: str,
    press_signal: str,
) -> CALLBACK_TYPE:
    """Decode the remote's presses heard by ``receiver`` while it is available.

    Each new press of a button of ``model`` with these ``dips`` is sent as the
    command name on the ``press_signal`` dispatcher signal. ``name`` identifies
    the fan in log lines. Returns a callback that stops listening.
    """
    unsubscribe_signal: CALLBACK_TYPE | None = None
    tracker = PressTracker(model.confirm_frames)

    @callback
    def handle_signal(signal: RadioFrequencyReceivedSignal) -> None:
        _LOGGER.debug(
            "%s: raw RF signal from %s (frequency=%s, modulation=%s, %d timings): %s",
            name,
            receiver,
            signal.frequency,
            signal.modulation,
            len(signal.timings),
            signal.timings,
        )
        if (command := decode_command(model, dips, signal.timings)) is None:
            return
        if is_echo_window(hass, model, dips):
            _LOGGER.debug("%s: ignoring %r frame (our own transmission)", name, command)
            return
        if (press := tracker.feed(command, time.monotonic())) is None:
            return
        _LOGGER.debug("%s: remote pressed %r", name, press)
        async_dispatcher_send(hass, press_signal, press)

    @callback
    def unsubscribe() -> None:
        nonlocal unsubscribe_signal
        if unsubscribe_signal is not None:
            unsubscribe_signal()
            unsubscribe_signal = None

    @callback
    def update_subscription(state: State | None) -> None:
        nonlocal unsubscribe_signal
        if not _is_available(state):
            if unsubscribe_signal is not None:
                _LOGGER.debug("%s: receiver %s unavailable", name, receiver)
            unsubscribe()
            return
        if unsubscribe_signal is not None:
            return
        try:
            unsubscribe_signal = async_subscribe_receiver(
                hass, receiver, handle_signal
            )
        except HomeAssistantError as err:
            _LOGGER.warning(
                "%s: could not subscribe to RF receiver %s: %s", name, receiver, err
            )
            return
        _LOGGER.debug("%s: listening to RF receiver %s", name, receiver)

    @callback
    def state_changed(event: Event[EventStateChangedData]) -> None:
        # A removed entity (new_state None, e.g. an ESPHome reload replacing the
        # entity object) counts as unavailable: drop the stale subscription and
        # resubscribe to the new object when it comes back.
        update_subscription(event.data["new_state"])

    remove_state_listener = async_track_state_change_event(
        hass, [receiver], state_changed
    )
    update_subscription(hass.states.get(receiver))

    @callback
    def stop() -> None:
        remove_state_listener()
        unsubscribe()

    return stop

