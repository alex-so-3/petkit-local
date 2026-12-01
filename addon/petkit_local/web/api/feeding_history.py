"""Local daily/monthly feeding history from durable episode contributions."""
from __future__ import annotations

from datetime import datetime

from aiohttp import web

from petkit_local.utils.coerce import to_int
from petkit_local.utils.timeutil import local_day_bounds, parse_date


async def api_feeding_history(request: web.Request) -> web.Response:
    """Return D4S portions grouped by local day or month, with unknown coverage."""
    store = request.app.get("event_store")
    if store is None:
        return web.json_response({"error": "event store not available"}, status=503)
    device_id = to_int(request.query.get("device"), None)
    start_day = parse_date(request.query.get("start"))
    end_day = parse_date(request.query.get("end"))
    group = request.query.get("group", "day")
    if device_id is None or device_id <= 0 or start_day is None or end_day is None \
            or end_day < start_day or (end_day - start_day).days > 3660 \
            or group not in ("day", "month"):
        return web.json_response({"error": "provide device, start and end dates (YYYY-MM-DD), "
                                         "and group=day or month"}, status=400)
    start = local_day_bounds(start_day.isoformat())[0]
    end = local_day_bounds(end_day.isoformat())[1]
    rows = await store.feeding_history(device_id, start, end)
    periods: dict[str, dict] = {}
    for row in rows:
        day = datetime.fromtimestamp(row["occurred_at"]).strftime("%Y-%m-%d")
        label = day if group == "day" else day[:7]
        period = periods.setdefault(label, {"period": label, "episodes": 0,
            "dispenses": 0, "hopper1_portions": 0.0, "hopper2_portions": 0.0,
            "unknown_amount_episodes": 0, "hopper1_missing": 0,
            "hopper2_missing": 0, "origin_unknown": 0, "origin_manual": 0,
            "manual_hopper1_portions": 0.0, "manual_hopper2_portions": 0.0,
            "manual_hopper1_missing": 0, "manual_hopper2_missing": 0})
        period["episodes"] += 1
        a, b = row["hopper1"], row["hopper2"]
        if row["origin"] == "manual":
            period["origin_manual"] += 1
            period["manual_hopper1_portions"] += a or 0
            period["manual_hopper2_portions"] += b or 0
            period["manual_hopper1_missing"] += int(a is None)
            period["manual_hopper2_missing"] += int(b is None)
        else:
            period["origin_unknown"] += 1
        if a is None or b is None:
            period["unknown_amount_episodes"] += 1
        if a is None:
            period["hopper1_missing"] += 1
        if b is None:
            period["hopper2_missing"] += 1
        if (a or 0) > 0 or (b or 0) > 0:
            period["dispenses"] += 1
        period["hopper1_portions"] += a or 0
        period["hopper2_portions"] += b or 0
    for period in periods.values():
        if period["hopper1_missing"]:
            period["hopper1_portions"] = None
        if period["hopper2_missing"]:
            period["hopper2_portions"] = None
        if period["manual_hopper1_missing"]:
            period["manual_hopper1_portions"] = None
        if period["manual_hopper2_missing"]:
            period["manual_hopper2_portions"] = None
    return web.json_response({"device_id": device_id, "start": start_day.isoformat(),
        "end": end_day.isoformat(), "group": group, "unit": "portions",
        "coverage": "unknown", "periods": list(periods.values())})
