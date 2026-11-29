"""The BLE relay: accessories talked to through the WiFi device that relays
for them.

A K3 spray or an EverSweet fountain has no network of its own (`devices/ble/`).
It pairs to a mains-powered litter box or feeder, and everything it says
arrives inside that parent's MQTT traffic — as `ble_response` frames, or
piggybacked on the parent's own `property/post`. Nothing arrives unprompted:
the parent opens its radio only while the server holds a session open with
`thing/service/connect`, which is why this both polls and decodes.

It owns no broker connection. Every frame goes out through the bridge
(`mqtt/bridge.py`), which holds the one client to the embedded broker, and
every path here checks that connection first — a session opened for a publish
that cannot leave costs a sequence number and a throttle slot and delivers
nothing.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import TYPE_CHECKING

from petkit_local.devices.ble import ble_command_frame, parser_for
from petkit_local.devices.ble.framing import _iter_ble_frames
from petkit_local.utils.coerce import to_int
from petkit_local.utils.dicts import dig

if TYPE_CHECKING:
    from petkit_local.devices.base import Device
    from petkit_local.devices.ble import BLEDevice, BLERegistry
    from petkit_local.devices.registry import DeviceRegistry
    from petkit_local.ha.publisher import HAPublisher
    from petkit_local.mqtt.bridge import MQTTBridge

log = logging.getLogger(__name__)

#: Seconds to ask a parent to hold a BLE relay session open (`connect.time`).
#: Confirmed working at 30 on a CTW3 behind a D4SH; the unit is inferred.
BLE_SESSION_HOLD_SECONDS = 30

#: Seconds a write waits for the parent's `ble_relay_over(result=0)` — the
#: event that says the BLE link to the accessory is actually up — before
#: sending its frame anyway. A frame published the same second as the
#: `connect` reaches the parent before the radio has connected to the
#: accessory, and the parent forwards it into nothing: observed on a W5 and a
#: CTW3 behind a D4SH, where every mode write was acknowledged by the parent
#: and silently dropped, while reads (which send no frame — the parent polls
#: the accessory itself) worked every time. A sleeping CTW3 took 14 s to link;
#: 20 covers it with room and still ends well inside the 30 s session hold.
BLE_LINK_WAIT_SECONDS = 20

#: The accessory's own reply on the cmd we wrote is the ONLY proof the frame
#: landed — the parent acks `thing/service/ble` whatever its radio is doing
#: (every lost mode write on a W5/CTW3 behind a D4SH was acked by the parent,
#: and the CTW3 filter reset that "does nothing" was the same loss: the frame
#: is forwarded into nothing and nothing anywhere says so). A write with no
#: reply inside this window is resent, up to `BLE_WRITE_RETRIES` times; the
#: resend rides the session the previous attempt opened, which makes the old
#: manual workaround ("send the command twice") automatic. Bounded on purpose:
#: this shares the parent's radio with the poll loop, and an accessory that is
#: really gone must not hold it hostage.
BLE_WRITE_ACK_SECONDS = 6
BLE_WRITE_RETRIES = 2


class BLERelay:
    """Reads and writes BLE accessories through their parent's MQTT session.

    Constructed with the bridge rather than with a broker client, because both
    of the things it needs from that connection change over its lifetime: the
    client is rebound on every reconnect, and whether there is one at all
    decides whether a method does anything before it does it.

    The BLE registry and the HA publisher are both optional and both checked
    before use — an install can have no accessories and no Home Assistant.
    """

    def __init__(self, bridge: MQTTBridge, registry: DeviceRegistry,
                 ble_registry: BLERegistry | None = None,
                 ha_publisher: HAPublisher | None = None) -> None:
        self._bridge = bridge
        self._registry = registry
        self._ble_registry = ble_registry
        self._ha_publisher = ha_publisher
        self._ble_poll_ts: dict[int, float] = {}
        #: Per-accessory BLE frame sequence, wrapping at a byte.
        self._ble_seq: dict[int, int] = {}
        #: Per-accessory relay link state, fed by `ble_relay_start`/`_over`
        #: events: True only between `ble_relay_over(result=0)` and the
        #: session close that follows it.
        self._link_up: dict[int, bool] = {}
        self._link_ready: dict[int, asyncio.Event] = {}
        #: Writers waiting for the accessory's reply to a write frame,
        #: keyed by `(ble petkit_id, cmd)`. Set in `_handle_ble_response`.
        self._write_ack: dict[tuple[int, int], asyncio.Event] = {}

    def _link_event(self, ble_id: int) -> asyncio.Event:
        ev = self._link_ready.get(ble_id)
        if ev is None:
            ev = asyncio.Event()
            self._link_ready[ble_id] = ev
        return ev

    def note_relay_event(self, params: dict) -> None:
        """Record a `ble_relay_start`/`ble_relay_over` event against its accessory.

        `ble_relay_over(result=0)` is the only proof the parent's radio has
        actually connected to the accessory — the order is `connect(1)` ->
        `relay_start(action=1)` -> `relay_over(result=0)` -> data. A non-zero
        result means the link never came up (result=6 observed); the waiter is
        released either way so a write degrades to the old send-anyway
        behaviour rather than hanging.
        """
        if not self._ble_registry:
            return
        content = params.get("content", {})
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except (ValueError, TypeError):
                content = {}
        if not isinstance(content, dict):
            content = {}
        mac = (dig(content, "device", "mac", default="")
               or content.get("mac", "")
               or dig(params, "device", "mac", default="")
               or params.get("mac", ""))
        if not mac:
            return
        ble_dev = self._ble_registry.get_by_mac(mac)
        if not ble_dev:
            return
        result = content.get("result", params.get("result"))
        action = content.get("action", params.get("action"))
        ev = self._link_event(ble_dev.petkit_id)
        if result is not None:  # relay_over: the connect attempt finished
            self._link_up[ble_dev.petkit_id] = to_int(result, -1) == 0
            ev.set()
        elif action is not None and to_int(action, -1) == 0:  # relay_start action=0: hang-up
            self._link_up[ble_dev.petkit_id] = False
            ev.clear()

    async def publish_ble_command(self, device: Device, ble: BLEDevice,
                                 cmd: int, payload: bytes) -> bool:
        """Write one framed command to an accessory, through its parent.

        The mirror of `_handle_ble_response`: `thing/service/ble` carries the
        MQTT `cmd` alongside the same `FA FC FD ... FB` frame the accessory
        answers with. The parent forwards the bytes; it does not interpret them.

        A write needs a session that is already open. Published on its own it is
        accepted by the parent, forwarded, and does nothing — confirmed on a
        CTW3 by @strxno, who saw the same frame acknowledged with a session held
        and silently ignored without one. So the session is opened first, on
        every write, and left for `_handle_ble_response` to close once a reading
        comes back.

        Opening and writing in the same breath is not enough either: the parent
        answers `connect` with `relay_start`/`relay_over` only once its radio
        has actually linked the accessory, and a frame that arrives before that
        is forwarded into nothing (observed on a W5 and a CTW3 behind a D4SH —
        every mode write acknowledged by the parent, none ever applied). So
        unless a link is already up, the frame waits for `relay_over` — bounded
        by `BLE_LINK_WAIT_SECONDS`, after which it is sent anyway rather than
        dropped.

        Returns False when nothing could be sent, so a caller does not report
        success for a command that never left.

        Sent is not landed. The parent acks the MQTT no matter what its radio
        does with the bytes, and the accessory's own reply on the same cmd (a
        bare `01`) is the only proof the frame reached it — so the write waits
        for that reply and resends up to `BLE_WRITE_RETRIES` times when it
        never comes, each resend riding the session the previous attempt
        opened. A write that ends unconfirmed is still reported delivered: a
        frame went out, and only the next reading says whether it applied.
        """
        if not self._bridge.connected:
            return False
        if ble_command_frame(cmd, 0, payload) is None:
            log.warning("No BLE opcode known for cmd %s (%s id=%d)",
                        cmd, ble.ble_type, ble.petkit_id)
            return False

        ack = asyncio.Event()
        key = (ble.petkit_id, cmd)
        self._write_ack[key] = ack
        try:
            for attempt in range(BLE_WRITE_RETRIES + 1):
                # Only the first attempt gets the full link grace. If the
                # accessory did not answer that, its radio is slow or gone,
                # and the connect this loop keeps sending is what wakes it —
                # a second full wait would just stall the panel for nothing.
                await self._send_write_frame(
                    device, ble, cmd, payload,
                    link_wait=BLE_LINK_WAIT_SECONDS if attempt == 0
                    else BLE_WRITE_ACK_SECONDS)
                try:
                    await asyncio.wait_for(ack.wait(),
                                           timeout=BLE_WRITE_ACK_SECONDS)
                    return True
                except asyncio.TimeoutError:
                    if attempt < BLE_WRITE_RETRIES:
                        log.warning("BLE cmd %d to %s went unanswered —"
                                    " resending (%d/%d)", cmd, ble.ble_type,
                                    attempt + 1, BLE_WRITE_RETRIES)
            log.warning("BLE cmd %d to %s went unanswered after %d attempts —"
                        " the accessory never replied", cmd, ble.ble_type,
                        BLE_WRITE_RETRIES + 1)
            return True
        finally:
            self._write_ack.pop(key, None)

    async def _send_write_frame(self, device: Device, ble: BLEDevice,
                                cmd: int, payload: bytes,
                                link_wait: float) -> None:
        """Open the session and forward one frame; the ack wait is the caller's.

        A write needs a session that is already open, and the frame must not
        overtake the link: `connect` first, then the frame only once
        `relay_over(result=0)` says the radio is linked (bounded by
        `link_wait`, after which it is sent anyway rather than dropped).
        """
        seq = self._ble_seq.get(ble.petkit_id, 0)
        data = ble_command_frame(cmd, seq, payload)
        self._ble_seq[ble.petkit_id] = (seq + 1) & 0xFF
        ev = self._link_event(ble.petkit_id)
        already_up = bool(self._link_up.get(ble.petkit_id))
        if not already_up:
            ev.clear()
        await self._ble_connect(device, ble, action=1)
        if not already_up:
            try:
                await asyncio.wait_for(ev.wait(), timeout=link_wait)
                if not self._link_up.get(ble.petkit_id):
                    log.warning("BLE link to %s failed (relay_over result != 0)"
                                " — sending cmd %d anyway", ble.ble_type, cmd)
            except asyncio.TimeoutError:
                log.warning("BLE link to %s unconfirmed after %ds — sending"
                            " cmd %d anyway", ble.ble_type,
                            link_wait, cmd)
        now = int(time.time())
        envelope = {
            "method": "thing.service.ble",
            "id": str(now),
            "params": {
                "device": {"type": ble.ble_type_int, "mac": ble.wire_mac},
                "payload": {"cmd": cmd, "data": data},
                "timestamp": now,
            },
            "version": "1.0.0",
        }
        await self._bridge.publish_service(device, "ble", envelope)
        log.info("BLE cmd %d -> %s (mac=%s) via parent %d",
                 cmd, ble.ble_type, ble.mac, device.petkit_id)

    async def request_ble_reading(self, device: Device, ble: BLEDevice) -> bool:
        """Ask the parent for a reading from this accessory, right now.

        Bypasses the `interval` throttle on purpose: this exists for the moment
        somebody is standing in front of the panel asking "is it alive", and
        making them wait up to four minutes for the timer is the opposite of an
        answer. The throttle is then re-armed so the periodic loop does not
        immediately ask again.
        """
        if not self._bridge.connected:
            return False
        await self._ble_connect(device, ble, action=1)
        self._ble_poll_ts[ble.petkit_id] = time.time()
        return True

    async def poll_ble_loop(self, period: float = 30.0) -> None:
        """Ask every paired accessory's parent for a reading, forever.

        An accessory reports only when the server tells its parent to open a
        BLE session -- the parent never does it unprompted. Until this existed
        the only thing that asked was the handler for the parent's own
        `property/post`, which meant an accessory paired to a FEEDER never
        reported at all: a feeder does not send that topic. Its owner saw an
        accessory that paired, appeared in Home Assistant, and stayed unknown.

        A timer rather than a reaction, because that is what the cloud does and
        because it is the only trigger that does not depend on the parent
        having something of its own to say. `_poll_ble_accessories` still holds
        each accessory's `interval`, so this loop can tick often without
        talking often; `period` is only how finely those intervals are honoured.
        """
        while True:
            try:
                await asyncio.sleep(period)
                if not self._bridge.connected or not self._ble_registry:
                    continue
                for ble in self._ble_registry.all():
                    if not ble.link_with:
                        continue
                    parent = self._registry.get(ble.link_with)
                    if parent is not None:
                        await self._poll_ble_accessories(parent)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad poll must not end the loop
                log.exception("BLE poll loop")

    async def _ble_connect(self, device: Device, ble: BLEDevice, action: int) -> None:
        """Open (`action=1`) or close (`action=0`) the parent's BLE session.

        `thing.service.connect` is the only way an accessory reports at all:
        the parent does not poll on its own initiative, so nothing arrives
        until this is pushed. Closing matters too — an accessory whose session
        is never ended keeps the parent's radio busy between readings.
        """
        if not self._bridge.connected:
            return
        now = int(time.time())
        envelope = {
            "method": "thing.service.connect",
            "id": str(now),
            "params": {
                "connect_action": action,
                # How long to HOLD the session open, in seconds. Without it the
                # parent opens the radio and lets it go again before the
                # accessory has said anything useful: a CTW3 answers a bare
                # open with a short 251/252 and only then does its own run-info
                # pass, so the status arrives after the window we were giving
                # it. 30 is what @strxno confirmed on hardware; the unit is
                # inferred from the value working, not from a capture of the
                # field being varied.
                **({"time": BLE_SESSION_HOLD_SECONDS} if action else {}),
                "device": {"type": ble.ble_type_int, "mac": ble.wire_mac},
                "timestamp": now,
            },
            "version": "1.0.0",
        }
        await self._bridge.publish_service(device, "connect", envelope)
        if not action:
            # We hung up: the next write must re-link, not trust a stale link.
            self._link_up.pop(ble.petkit_id, None)
            self._link_ready.pop(ble.petkit_id, None)
        log.info("BLE %s -> %s (mac=%s) via parent %d",
                 "connect" if action else "disconnect",
                 ble.ble_type, ble.mac, device.petkit_id)

    async def publish_relay_update(self, device: Device) -> bool:
        """Tell a parent its accessory list has changed, so it refetches now.

        `dev_ble_device` answers with `nextTick: 3600`, and the parent honours
        it: pair an accessory and it is an HOUR before that parent knows to scan
        for the MAC. Everything downstream looks broken for that hour — the poll
        pushes `thing/service/connect` for an accessory the parent was never
        told about, and nothing comes back, which is indistinguishable from a
        wrong scan type or a bad MAC.

        `update_action: 1` is the trigger, and any other value (or no field at
        all) is logged by the firmware and ignored. Confirmed on a T5: the
        publish is followed immediately by a `GET /6/t5/dev_ble_device`.
        Reported by @strxno.

        Returns False when nothing could be sent, so a caller does not report a
        refresh that never left.
        """
        if not self._bridge.connected:
            return False
        now = int(time.time())
        envelope = {
            "method": "thing.service.ble_relay_update",
            "id": str(now),
            "params": {"update_action": 1},
            "version": "1.0.0",
        }
        await self._bridge.publish_service(device, "ble_relay_update", envelope)
        log.info("BLE relay list refresh -> parent %d", device.petkit_id)
        return True

    async def _poll_ble_accessories(self, device: Device) -> None:
        """Ask the parent to open a BLE relay session for each linked accessory
        so it starts posting ble_response frames. Without this poll the parent
        never relays W5 data. Throttled per accessory `interval`.

        Mirrors localkit ServiceConnect (thing/service/connect, connect_action=1).
        """
        if not self._bridge.connected or not self._ble_registry:
            return
        # `non_k3_for_parent`, not `get_linked`: a K3 is never in the relay list
        # at all (it travels inside the parent's own device_info), so asking a
        # parent to open a BLE session for one sent a `connect` with `type: 0`.
        linked = self._ble_registry.non_k3_for_parent(device.petkit_id)
        if not linked:
            return
        now = time.time()
        for ble in linked:
            interval = getattr(ble, "interval", 240) or 240
            if now - self._ble_poll_ts.get(ble.petkit_id, 0) < interval:
                continue
            self._ble_poll_ts[ble.petkit_id] = now
            await self._ble_connect(device, ble, action=1)

    def _update_linked_k3(self, device: Device, params: dict) -> BLEDevice | None:
        """Merge K3 consumable fields piggybacked on the parent's property post.

        The K3 spray is BLE-only and never posts anything itself: its
        battery and liquid level ride along in the parent litter box's own
        property post, which is why they are picked out here rather than in
        `_handle_ble_response`.

        Returns:
            The K3 BLEDevice if anything changed (the caller re-publishes it to
            HA), else None.
        """
        if not self._ble_registry:
            return None
        k3 = self._ble_registry.get_linked_k3(device.petkit_id)
        if not k3:
            return None

        updated = False
        if "battery" in params:
            k3.state.setdefault("consumables", {})["battery"] = params["battery"]
            updated = True
        if "liquid" in params:
            k3.state.setdefault("consumables", {})["liquid"] = params["liquid"]
            updated = True

        if not updated:
            return None
        self._ble_registry.mark_dirty()
        log.info("Updated K3 (id=%d) from parent device %d: battery=%s liquid=%s",
                 k3.petkit_id, device.petkit_id,
                 params.get("battery", "?"), params.get("liquid", "?"))
        return k3

    async def _handle_ble_response(self, device: Device, params: dict) -> None:
        """Apply one relayed BLE frame to the accessory it came from.

        The accessory is identified by MAC, not by the relaying parent: the
        same W5 can in principle be reachable through more than one WiFi
        device, and the MAC is the only stable key in the frame. That is not
        hypothetical: one D4SH in the 2026-08-11 capture relays two separate
        type-14 fountains.

        TWO THINGS THIS DOES NOT DO, both visible in that capture and neither
        fixed here because neither can be tested without the hardware:

        * `ble_relay_over` is the completion of the CONNECT, not of the data
          exchange. The order is `connect(1)` -> `ble_relay_start(action=1)`
          -> `ble_relay_over(result=0)` -> and only THEN the response frames.
          Anything that treats `relay_over` as the end of a session would cut
          off everything it was opened for.
        * A failed write used to be invisible: `result=6` on `action=1` means
          the link never came up (73 of 1081 attempts), the frame was forwarded
          into nothing, and all later reads still showed the setting
          unchanged, with nothing anywhere saying so. The retry now lives in
          `publish_ble_command` — it waits for the accessory's reply on the
          cmd it wrote and resends a bounded number of times, so it cannot
          race the next poll or leave the parent's radio permanently busy.
        """
        if not self._ble_registry:
            return

        content = params.get("content", {})
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except (ValueError, TypeError):
                content = {}

        ble_mac = dig(content, "device", "mac", default="")

        ble_dev = self._ble_registry.get_by_mac(ble_mac) if ble_mac else None
        if not ble_dev:
            log.debug("BLE response with no matching accessory (mac=%s)", ble_mac)
            return

        # A frame answering a cmd we wrote is the writer's proof it landed;
        # release whoever is waiting on it (see `publish_ble_command`). Status
        # frames match nothing here — the dict only ever holds write cmds.
        for fcmd, _ in _iter_ble_frames(content):
            waiter = self._write_ack.get((ble_dev.petkit_id, fcmd))
            if waiter is not None:
                waiter.set()

        parse = parser_for(ble_dev.ble_type)
        fragment = parse(content) if parse is not None else {}
        if fragment:
            for section, vals in fragment.items():
                ble_dev.state.setdefault(section, {}).update(vals)
            ble_dev.last_seen = time.time()
            self._ble_registry.mark_dirty()
            log.info("Decoded %s (id=%d) from parent %d: %s",
                     ble_dev.ble_type.upper(), ble_dev.petkit_id,
                     device.petkit_id, json.dumps(fragment)[:120])
        else:
            # Not a status frame, or one we cannot read. Either way, name what
            # came back: a write is answered with a bare `01` on its own cmd,
            # or a short 251/252, and dropping those in silence left "the
            # switch flipped back" as the only symptom of a frame the accessory
            # did not accept.
            replies = [(cmd, bytes(data).hex() or "(empty)")
                       for cmd, data in _iter_ble_frames(content)]
            if replies:
                log.info("%s (id=%d) replied: %s", ble_dev.ble_type.upper(),
                         ble_dev.petkit_id,
                         ", ".join(f"cmd {c} {d}" for c, d in replies))
            else:
                log.info("%s ble_response not decodable yet (id=%d) - turn capture on in the "
                         "panel (Setup -> Settings) to collect frames",
                         ble_dev.ble_type.upper(), ble_dev.petkit_id)

        # Hang up only once a reading is actually in. A session is also
        # answered with frames that are not status — a bare `01` write ack, a
        # short 251/252 — and closing on those cut the radio before the
        # accessory got to its run-info pass, which is most of why a CTW3 was so
        # hard to get anything out of. The hold above bounds the session, so
        # leaving it open costs a fixed number of seconds rather than for ever.
        if fragment:
            await self._ble_connect(device, ble_dev, action=0)

        if self._ha_publisher:
            await self._ha_publisher.publish_ble_discovery(ble_dev)
            await self._ha_publisher.publish_ble_state(ble_dev)
