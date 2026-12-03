"""Day/month summaries of conservative retained episode contributions."""
from __future__ import annotations

from datetime import datetime

from aiohttp import web

from petkit_local.utils.coerce import to_int
from petkit_local.utils.timeutil import local_day_bounds, parse_date


async def api_history_summary(request: web.Request) -> web.Response:
    store = request.app.get("event_store")
    if store is None:
        return web.json_response({"error": "event store not available"}, status=503)
    device_id = to_int(request.query.get("device"), None)
    start_day = parse_date(request.query.get("start"))
    end_day = parse_date(request.query.get("end"))
    group = request.query.get("group", "day")
    if (device_id is None or device_id <= 0 or start_day is None or end_day is None or
            end_day < start_day or (end_day - start_day).days > 3660 or group not in ("day", "month")):
        return web.json_response({"error": "provide device, start and end dates (YYYY-MM-DD), "
                                         "and group=day or month"}, status=400)
    start = local_day_bounds(start_day.isoformat())[0]
    end = local_day_bounds(end_day.isoformat())[1]
    episodes = await store.history_episodes(device_id, start, end)
    periods: dict[str, dict] = {}
    for episode in episodes:
        day = datetime.fromtimestamp(episode["occurred_at"]).strftime("%Y-%m-%d")
        label = day if group == "day" else day[:7]
        period = periods.setdefault(label, {"period": label, "observed_toilet_visits": 0,
            "observed_cleaning_completions": 0, "receipt_time_episodes": 0})
        period["observed_toilet_visits" if episode["kind"] == "toilet_visit" else "observed_cleaning_completions"] += 1
        period["receipt_time_episodes"] += int(episode["time_source"] == "receipt")
    return web.json_response({"device_id": device_id, "start": start_day.isoformat(),
        "end": end_day.isoformat(), "group": group,
        "coverage": await store.history_observed_bounds(device_id), "periods": list(periods.values())})
