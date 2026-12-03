"""Small shared history contracts; protocol interpretation remains in adapters.

Existing PetKit numeric identifiers are retained externally. A manufacturer and
native ID together identify a device in this history, without changing HA IDs.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeviceIdentity:
    manufacturer: str
    native_id: str


def event_key(identity: DeviceIdentity, uid: str | None, row_id: int) -> str:
    """Namespace report identities without interpreting the device's session ID."""
    return json.dumps([identity.manufacturer, identity.native_id,
                       "uid" if uid else "row", uid or row_id], separators=(",", ":"))


# Only values actually present in a freshly parsed report are sampled. These
# names are internal contract identifiers, not claims of measured consumption.
READINGS = {
    "sandPercent": ("litter.level", "%", "reported"),
    "sandWeight": ("litter.weight", "g", "reported"),
    "totalTime": ("device.uptime", "s", "reported"),
    "batteryPercent": ("device.battery", "%", "reported"),
    "filterLeftDays": ("filter.remaining", "days", "reported"),
    "sprayLeftDays": ("n60.remaining", "days", "estimated"),
    "deodorantLeftDays": ("n50.remaining", "days", "estimated"),
}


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


async def record_report_readings(store: Any, device: Any, state: dict, source: str) -> None:
    """Keep a history-write failure from interrupting device communication."""
    if store is None:
        return
    try:
        values = dict(state)
        for key in ("sprayLeftDays", "deodorantLeftDays"):
            if key in device.state:
                values[key] = device.state[key]
        await store.record_readings(device.petkit_id, device.device_type, values, source)
    except Exception:
        log.exception("Could not record device readings for %s", device.petkit_id)
