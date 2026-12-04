"""What a device can report and do, and how sure we are (spec §6, brief §13).

A capability is declared by the manufacturer adapter for ONE device, graded by
the evidence behind it. Declaring one is a claim: never declare a capability to
make devices look consistent, and never mark one better tested than it is.

Ids are dotted, lowercase, manufacturer-neutral (`food.dispense`). A
manufacturer-specific capability uses the `x-<manufacturer>.` prefix
(`x-petkit.n60.remaining`) rather than inventing a neutral name for a concept
only one manufacturer has.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum


class Access(StrEnum):
    READ = "read"         # a readable state or reading
    WRITE = "write"       # a persistent configuration value
    EXECUTE = "execute"   # an action that does something once
    EVENT = "event"       # something the device reports happening


class Support(StrEnum):
    """Evidence grade, per device model and firmware (spec §5)."""

    UNKNOWN = "unknown"
    FIXTURE_TESTED = "fixture-tested"
    HARDWARE_TESTED = "hardware-tested"
    REGRESSION_TESTED = "regression-tested"


#: The neutral vocabulary in use. Seeded only with ids this codebase already
#: emits (the shared-history readings) or that an existing PetKit device backs;
#: add an id when a device actually provides it, not ahead of time.
VOCABULARY: frozenset[str] = frozenset({
    # feeders
    "food.dispense", "food.dispense.cancel", "food.level", "feeding.schedule",
    "feeding.completed", "eating.detected", "desiccant.remaining",
    # litter boxes
    "litter.clean", "litter.dump", "litter.deodorize", "litter.level",
    "litter.weight", "litter.visit", "waste.level", "safety.occupancy",
    # fountains
    "water.level", "water.refill", "water.flush", "pump.mode", "filter.remaining",
    # shared
    "device.battery", "device.uptime", "device.power", "device.child_lock",
    "device.timezone", "camera.stream",
})

_EXTENSION = re.compile(r"^x-[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9_]+)+$")


def is_valid_capability_id(capability_id: str) -> bool:
    """In the neutral vocabulary, or a well-formed `x-<manufacturer>.` id."""
    return capability_id in VOCABULARY or bool(_EXTENSION.match(capability_id))


@dataclass(frozen=True)
class Capability:
    """One thing one device can do or report.

    `minimum`/`maximum` bound a writable or executable argument in `unit`. A
    `channel` names the part of the device it belongs to (`hopper1`).
    `evidence` says where the claim comes from, briefly: a capture, a firmware
    function, a fixture.
    """

    id: str
    access: frozenset[Access]
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    channel: str | None = None
    support: Support = Support.UNKNOWN
    evidence: str = ""
    options: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not is_valid_capability_id(self.id):
            raise ValueError(f"unknown capability id {self.id!r}; add it to "
                             "VOCABULARY or use an x-<manufacturer>. prefix")
        if not self.access:
            raise ValueError(f"capability {self.id!r} declares no access")
        if (self.minimum is not None and self.maximum is not None
                and self.minimum > self.maximum):
            raise ValueError(f"capability {self.id!r}: minimum > maximum")

    def allows(self, access: Access) -> bool:
        return access in self.access
