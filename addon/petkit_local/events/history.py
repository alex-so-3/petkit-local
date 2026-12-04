"""Small shared history contracts; protocol interpretation lives with each manufacturer.

Existing PetKit numeric identifiers are retained externally. A manufacturer and
native ID together identify a device in this history, without changing HA IDs.
"""
from __future__ import annotations

import json

# The identity contract lives in `core` (ADR-0003); re-exported for callers here.
from petkit_local.core.identity import DeviceIdentity

__all__ = ["DeviceIdentity", "event_key"]

# Which PetKit state fields become readings is PetKit interpretation and lives
# in `manufacturers/petkit/readings.py`; the store receives finished readings.


def event_key(identity: DeviceIdentity, uid: str | None, row_id: int) -> str:
    """Namespace report identities without interpreting the device's session ID."""
    return json.dumps([identity.manufacturer, identity.native_id,
                       "uid" if uid else "row", uid or row_id], separators=(",", ":"))
