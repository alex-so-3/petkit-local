"""Conservative D4S feeding history projections from persisted reports.

The device reports portions, not measured grams. `manual` is deliberately not
interpreted: the owner's manually initiated feeds also carried manual=0.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from petkit_local.events import codes
from petkit_local.utils.coerce import to_float, to_int
from petkit_local.utils.timeutil import local_day_bounds


def episode_key(device_id: int, uid: str | None, session: str | None,
                row_id: int | None = None) -> str:
    """Use the device's session across both HTTP and MQTT completion names."""
    if not session and uid and ':' in uid:
        session = uid.rsplit(':', 1)[0]
    if session:
        return f"{device_id}:session:{session}"
    return f"{device_id}:uid:{uid}" if uid else f"{device_id}:row:{row_id}"


def record_manual_feed(device: Any, feed_id: str) -> None:
    """Remember command IDs, including collisions, in the device registry."""
    if device.device_type.lower() != "d4s":
        return
    local = device.config.setdefault("local", {})
    if not isinstance(local, dict):
        return
    ids = local.get("manualFeedIds")
    if not isinstance(ids, list):
        ids = []
    local["manualFeedIds"] = (ids + [feed_id])[-512:]


def manual_feed_origin(device: Any, content: Any) -> str:
    """Only a unique exact echoed ID establishes a local manual request."""
    if device.device_type.lower() != "d4s" or not isinstance(content, dict):
        return "unknown"
    feed_id = content.get("id")
    local = device.config.get("local")
    ids = local.get("manualFeedIds") if isinstance(local, dict) else None
    if isinstance(feed_id, str) and feed_id and isinstance(ids, list) and ids.count(feed_id) == 1:
        return "manual"
    return "unknown"


def feeding_episode(row: dict[str, Any]) -> dict[str, Any] | None:
    """Return a durable completion projection, or None for unrelated reports."""
    if str(row.get("device_type") or "").lower() != "d4s":
        return None
    definition = codes.lookup(row.get("event_type"), "d4s")
    if not definition or definition.kind != codes.KIND_FEEDING or \
            definition.role != codes.ROLE_DONE or definition.done_word != "feeding":
        return None
    raw = row.get("content_json")
    try:
        content = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return None
    if not isinstance(content, dict):
        return None
    uid = row.get("event_uid")
    if not uid and row.get("id") is None:
        return None
    received = to_float(row.get("ts"), None)
    if received is None or received <= 0:
        return None
    occurred = to_float(content.get("completed_at", content.get("completedAt")), None)
    # Do not silently use implausible device clocks as historical dates.
    time_source = "device" if occurred is not None and 946684800 <= occurred <= 4102444800 else "receipt"
    if time_source == "receipt":
        day = str(content.get("day") or "")
        try:
            parsed = datetime.strptime(day, "%Y%m%d") if len(day) == 8 and day.isascii() and day.isdigit() else None
        except ValueError:
            parsed = None
        if parsed is not None and 2000 <= parsed.year <= 2099:
            occurred = local_day_bounds(parsed.date().isoformat())[0]
            time_source = "device_day"
        else:
            occurred = received

    def amount(snake: str, camel: str) -> float | None:
        value = to_float(content.get(snake, content.get(camel)), None)
        return value if value is not None and value >= 0 else None

    device_id = row["device_id"]
    return {
        "key": episode_key(device_id, uid, row.get("related_event"), row.get("id")),
        "device_id": device_id, "event_uid": uid,
        "occurred_at": occurred, "received_at": received,
        "hopper1": amount("real_amount1", "realAmount1"),
        "hopper2": amount("real_amount2", "realAmount2"),
        "result": to_int(content.get("result"), None),
        "error_code": to_int(content.get("err_code", content.get("errCode")), None),
        "origin": "unknown", "time_source": time_source,
    }
