"""One path for every PetKit command, with a receipt for each (ADR-0008).

Before this, the MQTT-or-heartbeat decision was written out in the HA command
router, the panel, the timezone push and the K3 link, each a little different.
`deliver` is now the only place it is made.

What a receipt can say is limited by what the transports report:

* MQTT: the broker accepts a publish whether or not the device is subscribed,
  so a publish is `sent`, never more (AGENTS.md, `mqtt_connected`).
* HTTP heartbeat: a command waits in `Device.command_queue` as `queued`, and
  becomes `sent` when a heartbeat reply carries it. Delivery stays at-most-once
  and the pop stays synchronous (`http/handlers/heartbeat.py`).
* Actuator commands (`ACTUATOR_METHODS`) waiting in the queue expire after
  `ACTUATOR_TTL_SECONDS`: a feed asked for while the feeder was unreachable must
  not dispense hours later when it next polls (spec A06). Settings writes do
  not expire. Nothing is ever retried.
"""
from __future__ import annotations

import json
import logging
import time
from collections import OrderedDict, deque
from typing import Any

from petkit_local.core.commands import (
    CommandReceipt, CommandRequest, CommandState,
)
# Private keys a queued envelope carries for us; stripped by the pop.
from petkit_local.devices.base import EXPIRES_AT_KEY, REQUEST_ID_KEY
from petkit_local.manufacturers.petkit.readings import identity_for

log = logging.getLogger(__name__)

#: Methods that make the device DO something once. Expiring a queued one is
#: always safe: the alternative is doing it at a time nobody chose.
ACTUATOR_METHODS = frozenset({
    "thing.service.start",                  # clean, dump, deodorize, W7H jobs
    "thing.service.feed_realtime",          # dispense
    "thing.service.feed_realtime_cancel",   # names one feed; late is meaningless
})

#: How long a queued actuator command may wait for the device to poll. The
#: device itself drops heartbeat entries older than 60 s
#: (`http/handlers/heartbeat.py`), so a longer wait would only move the
#: surprise from the device to us.
ACTUATOR_TTL_SECONDS = 60.0


#: Neutral capability per method, where one fits; anything else is PetKit's own.
_CAPABILITY = {
    "thing.service.feed_realtime": "food.dispense",
    "thing.service.feed_realtime_cancel": "food.dispense.cancel",
    "thing.service.property.set": "x-petkit.property_set",
}


def method_of(envelope: Any) -> str:
    return envelope.get("method", "") if isinstance(envelope, dict) else ""


def is_actuator(envelope: Any) -> bool:
    return method_of(envelope) in ACTUATOR_METHODS


_FEED_AMOUNT_KEYS = ("real_amount", "real_amount1", "real_amount2",
                     "realAmount", "realAmount1", "realAmount2")


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is not a number here


def _same_value(written: Any, reported: Any) -> bool:
    """Equal, or numerically equal within the device's own `%.1f` rounding.

    A timezone is written as the string "5.75" and read back as 5.8; both are
    the same write landing.
    """
    if written == reported:
        return True
    a, b = _number(written), _number(reported)
    return a is not None and b is not None and abs(a - b) <= 0.051


class CommandLog:
    """The last receipts, per device and by request id. In memory, bounded.

    Not persisted: a queue does not survive a restart either (`Device.to_dict`),
    so a receipt that did would describe a command that no longer exists.
    """

    def __init__(self, per_device: int = 50, total: int = 2000) -> None:
        self._per_device = per_device
        self._total = total
        self._by_id: OrderedDict[str, CommandReceipt] = OrderedDict()
        self._by_device: dict[str, deque[str]] = {}
        self._replies: OrderedDict[tuple, list[str]] = OrderedDict()
        self._feeds: OrderedDict[tuple, list[str]] = OrderedDict()
        self._properties: OrderedDict[tuple, list[tuple[str, Any]]] = OrderedDict()

    def record(self, receipt: CommandReceipt) -> None:
        self._by_id[receipt.request_id] = receipt
        self._by_id.move_to_end(receipt.request_id)
        ids = self._by_device.setdefault(receipt.device.key, deque(maxlen=self._per_device))
        if len(ids) == ids.maxlen:
            self._by_id.pop(ids[0], None)
        ids.append(receipt.request_id)
        while len(self._by_id) > self._total:
            self._by_id.popitem(last=False)

    def get(self, request_id: str) -> CommandReceipt | None:
        return self._by_id.get(request_id)

    def for_device(self, device_key: str) -> list[CommandReceipt]:
        ids = self._by_device.get(device_key, ())
        return [r for i in reversed(ids) if (r := self._by_id.get(i)) is not None]

    def recent(self, limit: int = 100) -> list[CommandReceipt]:
        return list(reversed(self._by_id.values()))[:limit]

    def mark(self, request_ids: list[str], state: CommandState, *,
             at: float | None = None, detail: str = "",
             transport: str | None = None) -> None:
        """Advance receipts; an id we no longer hold, or a refused move, is skipped.

        Synchronous on purpose: the heartbeat calls it between the destructive
        pop and the reply, where an await could lose the command.
        """
        for request_id in request_ids:
            receipt = self._by_id.get(request_id)
            if receipt is None:
                continue
            try:
                receipt.advance(state, at=at, detail=detail, transport=transport)
            except ValueError:
                log.debug("receipt %s: %s -> %s refused", request_id, receipt.state, state)

    # --- evidence ---------------------------------------------------------
    #
    # Each index maps something the device will echo back to the receipts it
    # could belong to. Bounded like the log; an entry outlives nothing it
    # cannot find a receipt for.

    def _expect(self, index: OrderedDict, key: Any, value: Any) -> None:
        index.setdefault(key, []).append(value)
        index.move_to_end(key)
        while len(index) > self._total:
            index.popitem(last=False)

    def expect(self, envelope: Any, suffix: str, receipt: CommandReceipt) -> None:
        """Remember what this command's evidence will look like when it comes."""
        if not isinstance(envelope, dict):
            return
        device = receipt.device.key
        msg_id = envelope.get("id")
        if msg_id is not None:
            self._expect(self._replies, (device, suffix, str(msg_id)), receipt.request_id)
        params = envelope.get("params")
        if not isinstance(params, dict):
            return
        method = method_of(envelope)
        if method == "thing.service.feed_realtime" and isinstance(params.get("id"), str):
            self._expect(self._feeds, (device, params["id"]), receipt.request_id)
        elif method == "thing.service.property.set":
            for key, value in params.items():
                self._expect(self._properties, (device, key), (receipt.request_id, value))

    def note_reply(self, device_key: str, service: str, msg_id: Any, code: Any = None,
                   at: float | None = None) -> bool:
        """A `thing/service/{service}_reply` arrived: the device received it.

        Acknowledged, never confirmed: a reply says the frame was parsed, not
        what the device then did. `code` is recorded, not interpreted. An id
        that matches more than one receipt (ids are epoch seconds) upgrades
        none of them.
        """
        ids = self._replies.get((device_key, service, str(msg_id)), [])
        open_ids = [i for i in ids if (r := self._by_id.get(i)) and not r.is_terminal]
        if len(open_ids) != 1:
            return False
        detail = "device replied" + (f" (code {code})" if code is not None else "")
        self.mark(open_ids, CommandState.ACKNOWLEDGED, at=at, detail=detail)
        return True

    def note_feed_report(self, device_key: str, content: Any,
                         at: float | None = None) -> bool:
        """A feed report echoing one of our feed ids.

        A completion with a dispensed amount is the effect itself: confirmed.
        One without amounts (a start) or with nothing dispensed proves only
        receipt, so it acknowledges and says why.
        """
        if not isinstance(content, dict) or not isinstance(content.get("id"), str):
            return False
        ids = self._feeds.get((device_key, content["id"]), [])
        if len(ids) != 1:
            return False
        amounts = [v for k in _FEED_AMOUNT_KEYS
                   if (v := _number(content.get(k))) is not None]
        if amounts and any(a > 0 for a in amounts):
            self.mark(ids, CommandState.CONFIRMED, at=at,
                      detail=f"feed report: dispensed {sum(amounts):g}")
        else:
            reason = ("completion reported nothing dispensed (result "
                      f"{content.get('result')})" if amounts else "feed started")
            self.mark(ids, CommandState.ACKNOWLEDGED, at=at, detail=reason)
        return True

    def note_properties(self, device_key: str, params: Any,
                        at: float | None = None) -> int:
        """A `property/post` carrying a value we wrote: that write is visible.

        Only a matching value counts; a different one says nothing (the echo can
        lag the write), so it leaves the receipt where it is.
        """
        if not isinstance(params, dict):
            return 0
        confirmed = 0
        for key, reported in params.items():
            pending = self._properties.get((device_key, key))
            if not pending:
                continue
            for request_id, written in list(pending):
                receipt = self._by_id.get(request_id)
                if receipt is None or receipt.is_terminal:
                    pending.remove((request_id, written))
                    continue
                if _same_value(written, reported):
                    self.mark([request_id], CommandState.CONFIRMED, at=at,
                              detail=f"device reports {key}={reported!r}")
                    pending.remove((request_id, written))
                    confirmed += 1
        return confirmed

    def clear(self) -> None:
        self._by_id.clear()
        self._by_device.clear()
        self._replies.clear()
        self._feeds.clear()
        self._properties.clear()


#: The process-wide log. One per process, like the device registry.
COMMAND_LOG = CommandLog()


def _queue(device: Any, suffix: str, envelope: Any, request: CommandRequest) -> None:
    if isinstance(envelope, dict):
        envelope["_service_suffix"] = suffix
        envelope[REQUEST_ID_KEY] = request.request_id
        if request.expires_at is not None:
            envelope[EXPIRES_AT_KEY] = request.expires_at
    device.command_queue.append(envelope)


async def deliver(device: Any, suffix: str, envelope: Any, *, bridge: Any = None,
                  hub: Any = None, transport: str = "auto",
                  now: float | None = None, log_summary: str | None = None,
                  command_log: CommandLog | None = None,
                  request: CommandRequest | None = None) -> CommandReceipt:
    """Send one already-built envelope by whichever transport is live.

    `transport` is `auto` (MQTT only when the device holds a session and the
    bridge is connected), `mqtt` or `heartbeat`. A failed MQTT publish falls
    back to the queue once, as before. Never raises for a transport failure.
    """
    command_log = COMMAND_LOG if command_log is None else command_log
    now = time.time() if now is None else now
    method = method_of(envelope)
    if request is None:
        request = CommandRequest(
            device=identity_for(device.petkit_id),
            capability=_CAPABILITY.get(method, "x-petkit.service"),
            action=method or suffix, issued_at=now,
            expires_at=now + ACTUATOR_TTL_SECONDS if is_actuator(envelope) else None)
    elif request.expires_at is None and is_actuator(envelope):
        # A caller's request keeps its id; an actuator still gets a deadline.
        request = CommandRequest(
            device=request.device, capability=request.capability,
            action=request.action, arguments=request.arguments,
            request_id=request.request_id, issued_at=request.issued_at,
            expires_at=request.issued_at + ACTUATOR_TTL_SECONDS)
    receipt = CommandReceipt.for_request(request)
    command_log.record(receipt)
    command_log.expect(envelope, suffix, receipt)

    # The real bridge's `_client` is None while it is disconnected; a sink that
    # does not expose one is tried, and a failure falls back below.
    bridge_up = bridge is not None and bool(getattr(bridge, "_client", True))
    if transport == "auto":
        transport = "mqtt" if (device.mqtt_connected and bridge_up) else "heartbeat"

    delivered = "heartbeat-queue"
    if transport == "mqtt" and bridge_up:
        try:
            await bridge.publish_to_device(device, suffix, envelope)
            delivered = "mqtt"
        except Exception as exc:  # transport failure, not a rejection
            log.warning("MQTT publish failed for device %d, queuing for heartbeat: %s",
                        device.petkit_id, exc)
    if delivered == "mqtt":
        receipt.advance(CommandState.SENT, at=now, transport="mqtt",
                        detail="published; MQTT has no delivery report")
    else:
        _queue(device, suffix, envelope, request)
        receipt.advance(CommandState.QUEUED, at=now, transport="heartbeat-queue")

    if hub is not None:
        if log_summary is None:
            params = envelope.get("params", envelope) if isinstance(envelope, dict) else envelope
            try:
                log_summary = f"{suffix} {json.dumps(params)[:80]}"
            except (TypeError, ValueError):
                log_summary = suffix
        hub.record_command(device.petkit_id, delivered, log_summary)
    return receipt


def note_heartbeat_pop(sent_ids: list[str], expired_ids: list[str],
                       now: float | None = None,
                       command_log: CommandLog | None = None) -> None:
    """Record what one heartbeat pop did. Synchronous; see `CommandLog.mark`."""
    command_log = COMMAND_LOG if command_log is None else command_log
    if sent_ids:
        command_log.mark(sent_ids, CommandState.SENT, at=now, transport="heartbeat",
                         detail="carried by a heartbeat reply")
    if expired_ids:
        command_log.mark(expired_ids, CommandState.EXPIRED, at=now,
                         detail=f"not collected within {ACTUATOR_TTL_SECONDS:g}s; never sent")


def note_service_reply(device: Any, service: str, payload: Any,
                       command_log: CommandLog | None = None) -> bool:
    """Hook for `thing/service/{service}_reply` (`mqtt/bridge.py`). Record-only."""
    if not isinstance(payload, dict):
        return False
    command_log = COMMAND_LOG if command_log is None else command_log
    return command_log.note_reply(identity_for(device.petkit_id).key, service,
                                  payload.get("id"), payload.get("code"))


def note_feed_report(device: Any, content: Any,
                     command_log: CommandLog | None = None) -> bool:
    """Hook for a feeder event that may echo one of our feed ids."""
    command_log = COMMAND_LOG if command_log is None else command_log
    return command_log.note_feed_report(identity_for(device.petkit_id).key, content)


def note_property_post(device: Any, params: Any,
                       command_log: CommandLog | None = None) -> int:
    """Hook for a `property/post`: confirms writes whose value it echoes."""
    command_log = COMMAND_LOG if command_log is None else command_log
    return command_log.note_properties(identity_for(device.petkit_id).key, params)
