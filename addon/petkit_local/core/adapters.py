"""The contract a manufacturer implements, and the host that runs them (ADR-0002).

An adapter owns everything manufacturer-specific: authentication, protocol,
cloud emulation, firmware quirks, and the mapping between native state and
`core` contracts. The host only starts and stops adapters, in order, and hands
out their snapshots; it never interprets a payload.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from petkit_local.core.capabilities import Capability
from petkit_local.core.commands import CommandReceipt, CommandRequest
from petkit_local.core.identity import DeviceIdentity, DeviceRelations

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeviceSnapshot:
    """A device as the rest of the system may see it, at one moment.

    `online` and `last_seen` are None when unknown -- never False/0 by default.
    `category` is a neutral family (`feeder`, `litter_box`, `fountain`,
    `purifier`); `model` the manufacturer's own model id, verbatim.
    """

    identity: DeviceIdentity
    model: str
    category: str | None = None
    name: str | None = None
    firmware: str | None = None
    hardware: str | None = None
    relations: DeviceRelations = field(default_factory=DeviceRelations)
    online: bool | None = None
    last_seen: float | None = None
    capabilities: tuple[Capability, ...] = field(default_factory=tuple)


@runtime_checkable
class ManufacturerAdapter(Protocol):
    manufacturer: str

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def list_devices(self) -> list[DeviceSnapshot]: ...

    async def execute(self, request: CommandRequest) -> CommandReceipt: ...

    def capabilities(self, device: DeviceIdentity) -> list[Capability]: ...


class AdapterHost:
    """Starts adapters in registration order and stops them in reverse.

    A failed start stops the adapters already started, then re-raises: a half
    started system is worse than a stopped one. A failing stop is logged and
    the rest still stop.
    """

    def __init__(self, adapters: Iterable[ManufacturerAdapter] = ()) -> None:
        self._adapters: dict[str, ManufacturerAdapter] = {}
        self._started: list[ManufacturerAdapter] = []
        for adapter in adapters:
            self.register(adapter)

    def register(self, adapter: ManufacturerAdapter) -> None:
        if adapter.manufacturer in self._adapters:
            raise ValueError(f"adapter for {adapter.manufacturer!r} already registered")
        self._adapters[adapter.manufacturer] = adapter

    @property
    def adapters(self) -> list[ManufacturerAdapter]:
        return list(self._adapters.values())

    def get(self, manufacturer: str) -> ManufacturerAdapter | None:
        return self._adapters.get(manufacturer)

    async def start(self) -> None:
        for adapter in self._adapters.values():
            try:
                await adapter.start()
            except BaseException:
                log.exception("adapter %s failed to start", adapter.manufacturer)
                await self.stop()
                raise
            self._started.append(adapter)

    async def stop(self) -> None:
        while self._started:
            adapter = self._started.pop()
            try:
                await adapter.stop()
            except Exception:
                log.exception("adapter %s failed to stop", adapter.manufacturer)

    async def list_devices(self) -> list[DeviceSnapshot]:
        snapshots: list[DeviceSnapshot] = []
        for adapter in self._adapters.values():
            snapshots.extend(await adapter.list_devices())
        return snapshots

    async def execute(self, request: CommandRequest) -> CommandReceipt:
        adapter = self._adapters.get(request.device.manufacturer)
        if adapter is None:
            raise LookupError(f"no adapter for {request.device.manufacturer!r}")
        return await adapter.execute(request)
