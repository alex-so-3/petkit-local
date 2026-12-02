"""Run the real panel with synthetic D4S feeding history and no device/broker.

From addon/: .venv/bin/python tools/history_preview.py
"""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

from aiohttp import web

from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.events.store import EventStore
from petkit_local.web.hub import EventHub
from petkit_local.web.panel import create_panel_app


async def build_app() -> web.Application:
    temp = tempfile.TemporaryDirectory(prefix='petkit-history-preview-')
    devices = DeviceRegistry()
    devices.get_or_create(petkit_id=12345, device_type='d4s', serial_number='PREVIEW')
    ble = BLERegistry()
    store = EventStore(Path(temp.name) / 'petkit.db')
    now = time.time()
    for i, (a, b) in enumerate(((2, 0), (0, 1), (1, 1))):
        timestamp = now - i * 86400
        await store.upsert_event({'device_id': 12345, 'device_type': 'd4s',
            'event_type': '4', 'event_uid': f'preview-{i}:4',
            'related_event': f'preview-{i}', 'event_kind': 'feeding', 'ts': timestamp,
            'content_json': {'completed_at': timestamp, 'real_amount1': a,
                             'real_amount2': b, 'result': 0}})
    app = create_panel_app(devices, ble, EventHub(), {
        'api_url': 'http://localhost/6/', 'data_dir': temp.name,
        'media_root': str(Path(temp.name) / 'media'), 'capture_dir': '',
    }, event_store=store)

    async def cleanup(_app: web.Application) -> None:
        await store.close()
        temp.cleanup()

    app.on_cleanup.append(cleanup)
    return app


if __name__ == '__main__':
    web.run_app(build_app(), host='127.0.0.1', port=18099)
