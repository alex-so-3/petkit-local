"""Read-only view of recent command receipts (ADR-0008).

What each state means is in `core/commands.py`; in short, `sent` is the most
an MQTT publish can ever show, and only a report showing the effect is
`confirmed`. In memory and bounded: a restart starts an empty log, as it starts
an empty queue. No mutation here — that waits for standalone authentication.
"""
from __future__ import annotations

from aiohttp import web

from petkit_local.manufacturers.petkit.delivery import COMMAND_LOG
from petkit_local.manufacturers.petkit.readings import identity_for
from petkit_local.utils.coerce import to_int


async def api_commands(request: web.Request) -> web.Response:
    """`GET /api/commands[?device=ID][&limit=N]`, newest first."""
    query = request.query
    limit = to_int(query.get("limit", "100"), None)
    device = to_int(query.get("device"), None) if "device" in query else None
    if limit is None or not 1 <= limit <= 500 or ("device" in query and (device is None or device <= 0)):
        return web.json_response({"error": "invalid command filter"}, status=400)
    receipts = (COMMAND_LOG.for_device(identity_for(device).key) if device is not None
                else COMMAND_LOG.recent(limit))
    return web.json_response({"items": [r.to_dict() for r in receipts[:limit]]})


async def api_command(request: web.Request) -> web.Response:
    """`GET /api/commands/{request_id}`."""
    receipt = COMMAND_LOG.get(request.match_info["request_id"])
    if receipt is None:
        return web.json_response({"error": "unknown command"}, status=404)
    return web.json_response(receipt.to_dict())
