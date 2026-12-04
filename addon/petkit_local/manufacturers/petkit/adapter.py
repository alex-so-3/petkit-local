"""The PetKit manufacturer adapter: a thin wrapper, not a rewrite (ADR-0002).

It delegates to the modules that already speak PetKit (`devices/`, `mqtt/`,
`http/`) and maps what they hold onto the `core` contracts:

* `start`/`stop` own the device-facing MQTT transport -- the embedded broker,
  the bridge onto it and proxy mode's upstream supervisor -- started at exactly
  the point `main/lifecycle.py` used to start them, in the same order. The
  HTTP device API, the bucket and the registries stay where they are: they are
  entangled with the panel and the shared store, and moving them is not worth
  a startup-order risk (recorded in TODO).
* `list_devices` snapshots both registries; a BLE accessory is a child of the
  WiFi device that relays for it, a dual-hopper feeder has two channels.
* `capabilities` is a deliberately small, graded table. A capability is listed
  only where an existing control or reading backs it; most are fixture-tested.
* `execute` runs a named PetKit action through `delivery.deliver`, so it gets
  the same receipt, transport choice and actuator expiry as every other path.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Coroutine
from typing import Any

from petkit_local.core.adapters import DeviceSnapshot
from petkit_local.core.capabilities import Access, Capability, Support
from petkit_local.core.commands import CommandReceipt, CommandRequest, CommandState
from petkit_local.core.identity import DeviceIdentity, DeviceRelations
from petkit_local.devices.base import Refused
from petkit_local.events import codes
# PetKit command builders still live in `ha/`; P2.6 moves them here.
from petkit_local.manufacturers.petkit.commands import ALL_ACTIONS
from petkit_local.manufacturers.petkit.delivery import COMMAND_LOG, deliver
from petkit_local.manufacturers.petkit.readings import MANUFACTURER, identity_for
from petkit_local.mqtt.broker import start_broker
from petkit_local.utils.const import (
    DEVICE_TYPES_FEEDER_DUAL, DEVICE_TYPES_TIMEZONE_PROPERTY_SET,
)

log = logging.getLogger(__name__)

#: PetKit behaviour family -> neutral category.
_CATEGORY = {"litter": "litter_box", "feeder": "feeder", "fountain": "fountain",
             "purifier": "purifier"}

_R, _W, _X, _E = (frozenset({Access.READ}), frozenset({Access.WRITE}),
                  frozenset({Access.EXECUTE}), frozenset({Access.EVENT}))
_F = Support.FIXTURE_TESTED

#: Per category; every row is backed by an existing control or reading.
_CAPABILITIES: dict[str, tuple[Capability, ...]] = {
    "feeder": (
        Capability("food.dispense", _X, unit="device amount", support=_F,
                   evidence="ha/commands.py::_feed; D4S hardware-verified 1 portion"),
        Capability("food.dispense.cancel", _X, support=_F,
                   evidence="feed_realtime_cancel"),
        Capability("feeding.schedule", _W, support=_F,
                   evidence="dev_feed_get / property.set feed"),
        Capability("feeding.completed", _E, support=_F, evidence="feed_over reports"),
    ),
    "litter_box": (
        Capability("litter.clean", _X, support=_F, evidence="thing.service.start 0"),
        Capability("litter.dump", _X, support=_F, evidence="thing.service.start 1"),
        Capability("litter.visit", _E, support=_F,
                   evidence="confirmed numeric HTTP visit summaries"),
        Capability("litter.level", _R, unit="%", support=_F, evidence="sandPercent"),
        Capability("litter.weight", _R, unit="g", support=_F, evidence="sandWeight"),
    ),
    "fountain": (
        Capability("filter.remaining", _R, unit="days", support=_F,
                   evidence="filterLeftDays"),
    ),
}

#: Model-specific additions.
_MODEL_CAPABILITIES: dict[str, tuple[Capability, ...]] = {
    "w7h": (
        Capability("water.flush", _X, support=_F, evidence="start_action 1"),
        Capability("water.refill", _X, support=_F, evidence="start_action 2"),
    ),
}

_TIMEZONE = Capability("device.timezone", _W, unit="h", minimum=-12, maximum=14,
                       support=_F, evidence="string property.set{timezone}")


def _last_seen(device: Any) -> float | None:
    latest = max(device.last_heartbeat, device.last_state_report,
                 device.last_seen, device.last_mqtt)
    return latest or None


class PetKitAdapter:
    """`core.adapters.ManufacturerAdapter` for PetKit."""

    manufacturer = MANUFACTURER

    def __init__(self, *, registry: Any, ble_registry: Any = None, bridge: Any = None,
                 upstream: Any = None, hub: Any = None,
                 broker_options: dict[str, Any] | None = None,
                 spawn: Callable[[str, Coroutine[Any, Any, Any]], Any] | None = None,
                 start_broker: Callable[..., Coroutine[Any, Any, Any]] | None = None
                 ) -> None:
        """Wire the adapter to the PetKit services `main/wiring.py` built.

        Args:
            broker_options: `start_broker` keyword arguments, or None when MQTT
                is disabled (`--no-mqtt`): then `start` starts nothing.
            spawn: Registers a long-lived task for shutdown
                (`main/lifecycle.py::_spawn`); the bridge and the upstream
                supervisor are cancelled with every other background task.
        """
        self._registry = registry
        self._ble_registry = ble_registry
        self._bridge = bridge
        self._upstream = upstream
        self._hub = hub
        self._broker_options = broker_options
        self._spawn = spawn
        self._start_broker = start_broker
        self.broker: Any = None

    # --- lifecycle ----------------------------------------------------------

    async def start(self) -> None:
        if self._broker_options is None:
            return
        self.broker = await (self._start_broker or start_broker)(**self._broker_options)
        if self._bridge is not None and self._spawn is not None:
            self._spawn("mqtt-bridge",
                        self._bridge.start("127.0.0.1", self._broker_options["port"]))
        if self._upstream is not None and self._spawn is not None:
            self._spawn("upstream-mqtt-supervisor", self._upstream.supervise())

    async def stop(self) -> None:
        """Close what cancelling the spawned tasks does not.

        The upstream supervisor SPAWNED per-device connections, so cancelling it
        leaves them open; they are closed first, then the broker.
        """
        if self._upstream is not None:
            await self._upstream.stop()
        if self.broker is not None:
            await self.broker.shutdown()
            self.broker = None

    # --- snapshots ----------------------------------------------------------

    def _children(self, device_id: int) -> tuple[DeviceIdentity, ...]:
        if self._ble_registry is None:
            return ()
        return tuple(identity_for(b.petkit_id)
                     for b in self._ble_registry.get_linked(device_id))

    def _snapshot(self, device: Any) -> DeviceSnapshot:
        device_type = device.device_type.lower()
        channels = (("hopper1", "hopper2") if device_type in DEVICE_TYPES_FEEDER_DUAL
                    else ())
        seen = _last_seen(device)
        return DeviceSnapshot(
            identity=identity_for(device.petkit_id),
            model=device.device_type,
            category=_CATEGORY.get(codes.category_of(device_type) or ""),
            name=f"PetKit {device.device_type.upper()} {device.serial_number}".strip(),
            firmware=device.firmware or None,
            relations=DeviceRelations(children=self._children(device.petkit_id),
                                      channels=channels),
            # Never contacted since start is unknown, not offline.
            online=bool(device.online) if seen is not None else None,
            last_seen=seen,
            capabilities=tuple(self._capabilities_for(device_type)),
        )

    def _ble_snapshot(self, ble: Any) -> DeviceSnapshot:
        return DeviceSnapshot(
            identity=identity_for(ble.petkit_id),
            model=ble.ble_type,
            category=_CATEGORY.get(codes.category_of(ble.ble_type) or ""),
            name=f"PetKit {ble.ble_type.upper()}",
            relations=DeviceRelations(
                parent=identity_for(ble.link_with) if ble.link_with else None),
            online=None,  # relayed: only the parent's polls say anything
            last_seen=getattr(ble, "last_seen", 0) or None,
            capabilities=tuple(self._capabilities_for(ble.ble_type.lower())),
        )

    async def list_devices(self) -> list[DeviceSnapshot]:
        snapshots = [self._snapshot(d) for d in self._registry.all()]
        if self._ble_registry is not None:
            snapshots.extend(self._ble_snapshot(b) for b in self._ble_registry.all())
        return snapshots

    def _capabilities_for(self, device_type: str) -> list[Capability]:
        category = _CATEGORY.get(codes.category_of(device_type) or "")
        caps = list(_CAPABILITIES.get(category or "", ()))
        caps.extend(_MODEL_CAPABILITIES.get(device_type, ()))
        if device_type in DEVICE_TYPES_TIMEZONE_PROPERTY_SET:
            caps.append(_TIMEZONE)
        return caps

    def capabilities(self, device: DeviceIdentity) -> list[Capability]:
        if device.manufacturer != MANUFACTURER or not device.native_id.isdigit():
            return []
        native = int(device.native_id)
        found = self._registry.get(native)
        if found is not None:
            return self._capabilities_for(found.device_type.lower())
        ble = self._ble_registry.get(native) if self._ble_registry is not None else None
        return self._capabilities_for(ble.ble_type.lower()) if ble is not None else []

    # --- commands -----------------------------------------------------------

    async def execute(self, request: CommandRequest) -> CommandReceipt:
        """Run one named PetKit action (`ha/commands.py::ALL_ACTIONS`).

        Anything that cannot be built is `rejected` with the reason, and no
        frame leaves. Arguments are not accepted yet: every action here is a
        button press.
        """
        receipt = CommandReceipt.for_request(request)
        device = (self._registry.get(int(request.device.native_id))
                  if request.device.native_id.isdigit() else None)
        builder = ALL_ACTIONS.get(request.action)
        reason = ("unknown device" if device is None
                  else "unknown action" if builder is None
                  else "expired before sending" if request.is_expired()
                  else "arguments are not supported" if request.arguments else "")
        if not reason:
            try:
                suffix, envelope = builder(device)
            except (Refused, ValueError) as exc:
                reason = str(exc)
        if reason:
            receipt.advance(CommandState.REJECTED, at=time.time(), detail=reason)
            COMMAND_LOG.record(receipt)
            return receipt
        return await deliver(device, suffix, envelope, bridge=self._bridge, hub=self._hub,
                             request=request)
