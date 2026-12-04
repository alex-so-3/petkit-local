"""Conservative PetKit episode contributions from retained history reports."""
from __future__ import annotations

import json
from typing import Any

from petkit_local.events import codes
from petkit_local.utils.coerce import to_float, to_int


def episode_from_report(row: dict[str, Any]) -> dict[str, Any] | None:
    """Project only a visit summary or an actual cleaning completion.

    A shared session ID can contain several report types, so it is paired with
    the category. A report without one retains its own stable history key.
    """
    # PetKit codes only mean something for PetKit reports.
    if row.get("manufacturer", "petkit") != "petkit":
        return None
    device_type = row.get("device_type")
    if not device_type:
        return None
    # MQTT semantic topic names remain hardware-unverified even though some
    # shared table entries carry the default CONFIRMED grade. Only numeric HTTP
    # reports have the evidence needed for durable counts at present.
    event_type = str(row.get("event_type") or "")
    if row.get("source") != "http" or not event_type.isascii() or not event_type.isdigit():
        return None
    code = codes.codes_for(device_type).get(event_type)
    if code is None or code.grade != codes.CONFIRMED:
        return None
    kind = row.get("event_kind")
    if kind == codes.KIND_TOILET and code.role == codes.ROLE_VISIT_SUMMARY:
        category = "toilet_visit"
    elif (kind == codes.KIND_CLEANING and code.role == codes.ROLE_DONE
          and code.done_word == "cleaning"):
        category = "cleaning"
    else:
        return None
    try:
        content = json.loads(row.get("content_json") or "{}")
    except (ValueError, TypeError):
        content = {}
    if not isinstance(content, dict):
        content = {}
    # A pet appearance is not a toilet visit, even if a report also uses a
    # visit-like code. Missing flags do not override the authoritative summary.
    if category == "toilet_visit":
        if "toiletEvent" in content and to_int(content["toiletEvent"], None) != 1:
            return None
        if content.get("petEvent") and not content.get("toiletEvent"):
            return None
    session = row.get("related_event")
    manufacturer = row.get("manufacturer") or "petkit"
    native_id = row.get("native_id") or str(row["device_id"])
    key = json.dumps([manufacturer, native_id, category,
                      "session" if session else "report", session or row["key"]],
                     separators=(",", ":"))
    received = row["received_at"]
    timestamp = to_float(content.get("time_in" if category == "toilet_visit" else "start_time"), None)
    if timestamp is None or not 946684800 <= timestamp <= 4102444800:
        timestamp, time_source = received, "receipt"
    else:
        time_source = "device"
    weight = to_float(content.get("pet_weight", content.get("petWeight")), None)
    if weight is not None and weight < 0:
        weight = None
    start = to_float(content.get("time_in"), None)
    end = to_float(content.get("time_out"), None)
    duration = end - start if start is not None and end is not None and end >= start else None
    return {"key": key, "source_key": row["key"], "manufacturer": manufacturer,
            "native_id": native_id, "device_id": row["device_id"],
            "device_type": device_type, "kind": category, "related_event": session,
            "occurred_at": timestamp, "received_at": received, "time_source": time_source,
            "source": row.get("source"), "pet_ref": row.get("pet_ref"),
            "pet_id": row.get("pet_id"), "weight": weight if category == "toilet_visit" else None,
            "duration": duration if category == "toilet_visit" else None}
