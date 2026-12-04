"""Who a device is, independently of who made it (ADR-0003).

A device is `(manufacturer, native_id)`. Serial numbers are not unique across
manufacturers, and a native id means nothing without its namespace. External
identifiers -- PetKit numeric ids, Home Assistant unique ids, MQTT topics -- are
NOT derived from this and do not change because of it (ADR-0009).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DeviceIdentity:
    """A device's namespaced identity.

    `manufacturer` is a short lowercase slug (`petkit`); `native_id` is the
    manufacturer's own id for the device, as a string, verbatim.
    """

    manufacturer: str
    native_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.manufacturer, str) or not self.manufacturer:
            raise ValueError("manufacturer must be a non-empty string")
        if self.manufacturer != self.manufacturer.lower():
            raise ValueError(f"manufacturer must be lowercase: {self.manufacturer!r}")
        if not isinstance(self.native_id, str) or not self.native_id:
            raise ValueError("native_id must be a non-empty string")

    @property
    def key(self) -> str:
        """`manufacturer:native_id` — a stable internal key, never an HA id."""
        return f"{self.manufacturer}:{self.native_id}"

    def __str__(self) -> str:
        return self.key


@dataclass(frozen=True)
class DeviceRelations:
    """How a device sits among others.

    `parent` is the device it is reached through (a BLE fountain's feeder, a
    hub's child's hub, a K3 bound to a T4); `children` the reverse. `channels`
    name independently addressable parts of the device itself -- the hoppers of
    a dual-hopper feeder -- which are not devices of their own.
    """

    parent: DeviceIdentity | None = None
    children: tuple[DeviceIdentity, ...] = field(default_factory=tuple)
    channels: tuple[str, ...] = field(default_factory=tuple)
