"""Read-only, versioned, manufacturer-independent views (ADR-0009).

Shapes come from `core` contracts, so a second manufacturer appears here
without a change to this module. Nothing here mutates anything: commands over
this API wait for standalone authentication (Phase 3). The `/api/*` routes the
panel uses are unchanged.
"""
from __future__ import annotations

from typing import Any

from aiohttp import web

from petkit_local.core.adapters import DeviceSnapshot
from petkit_local.core.capabilities import Capability
from petkit_local.manufacturers.petkit.delivery import COMMAND_LOG


def capability_dict(cap: Capability) -> dict[str, Any]:
    return {"id": cap.id, "access": sorted(str(a) for a in cap.access),
            "unit": cap.unit, "minimum": cap.minimum, "maximum": cap.maximum,
            "channel": cap.channel, "options": list(cap.options),
            "support": str(cap.support), "evidence": cap.evidence}


def snapshot_dict(snap: DeviceSnapshot) -> dict[str, Any]:
    rel = snap.relations
    return {
        "id": snap.identity.key,
        "manufacturer": snap.identity.manufacturer,
        "native_id": snap.identity.native_id,
        "model": snap.model, "category": snap.category, "name": snap.name,
        "firmware": snap.firmware, "hardware": snap.hardware,
        "parent": rel.parent.key if rel.parent else None,
        "children": [c.key for c in rel.children],
        "channels": list(rel.channels),
        "online": snap.online, "last_seen": snap.last_seen,
        "capabilities": [capability_dict(c) for c in snap.capabilities],
    }


def _host(request: web.Request):
    host = request.app.get("adapter_host")
    if host is None:
        raise web.HTTPServiceUnavailable(
            text='{"error": "adapters not started"}', content_type="application/json")
    return host


async def _find(request: web.Request) -> DeviceSnapshot:
    wanted = request.match_info["id"]
    for snap in await _host(request).list_devices():
        if snap.identity.key == wanted:
            return snap
    raise web.HTTPNotFound(text='{"error": "unknown device"}',
                           content_type="application/json")


async def api_v2_devices(request: web.Request) -> web.Response:
    snaps = await _host(request).list_devices()
    return web.json_response({"items": [snapshot_dict(s) for s in snaps]})


async def api_v2_device(request: web.Request) -> web.Response:
    return web.json_response(snapshot_dict(await _find(request)))


async def api_v2_device_capabilities(request: web.Request) -> web.Response:
    snap = await _find(request)
    return web.json_response({"items": [capability_dict(c) for c in snap.capabilities]})


async def api_v2_command(request: web.Request) -> web.Response:
    receipt = COMMAND_LOG.get(request.match_info["request_id"])
    if receipt is None:
        return web.json_response({"error": "unknown command"}, status=404)
    return web.json_response(receipt.to_dict())
