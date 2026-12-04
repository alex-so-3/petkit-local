"""Which PetKit state fields become shared-history readings (ADR-0004).

The key names on the left are PetKit's own, read from a freshly parsed state
report; the reading ids on the right are `core.capabilities` ids. This is
PetKit interpretation, so it lives with the manufacturer: the history store
receives finished readings and never sees a PetKit field name.

Only values actually present in a fresh report are sampled. N50/N60 countdowns
are estimates (the device counts down from a reset we may not have seen);
filter days are device-reported. Missing values are never stored as zero.
"""
from __future__ import annotations

import logging
import math
from typing import Any

from petkit_local.core.identity import DeviceIdentity

log = logging.getLogger(__name__)

MANUFACTURER = "petkit"

#: PetKit state key -> (reading id, unit, provenance).
READINGS: dict[str, tuple[str, str, str]] = {
    "sandPercent": ("litter.level", "%", "reported"),
    "sandWeight": ("litter.weight", "g", "reported"),
    "totalTime": ("device.uptime", "s", "reported"),
    "batteryPercent": ("device.battery", "%", "reported"),
    "filterLeftDays": ("filter.remaining", "days", "reported"),
    "sprayLeftDays": ("n60.remaining", "days", "estimated"),
    "deodorantLeftDays": ("n50.remaining", "days", "estimated"),
}


def identity_for(device_id: int | str) -> DeviceIdentity:
    """A PetKit device's shared identity: its numeric id, verbatim."""
    return DeviceIdentity(MANUFACTURER, str(device_id))


def readings_from_state(state: dict[str, Any]) -> list[tuple[str, float, str, str]]:
    """Return only finite numeric values explicitly present in this report."""
    result = []
    for key, (kind, unit, provenance) in READINGS.items():
        value = state.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        try:
            number = float(value)
        except OverflowError:
            continue
        if math.isfinite(number):
            result.append((kind, number, unit, provenance))
    return result


async def record_petkit_readings(store: Any, device_id: int, device_type: str,
                                 state: dict, source: str,
                                 observed_at: float | None = None) -> None:
    """Extract this report's readings and hand them to the shared store."""
    readings = readings_from_state(state)
    if readings:
        await store.record_readings(identity_for(device_id), device_id, device_type,
                                    readings, source, observed_at)


async def record_report_readings(store: Any, device: Any, state: dict, source: str) -> None:
    """Keep a history-write failure from interrupting device communication."""
    if store is None:
        return
    try:
        await record_petkit_readings(store, device.petkit_id, device.device_type,
                                     state, source)
    except Exception:
        log.exception("Could not record device readings for %s", device.petkit_id)
