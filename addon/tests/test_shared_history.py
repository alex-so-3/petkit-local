"""Shared history preserves reports across retries, pruning and restart."""
import sqlite3
from datetime import datetime

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from petkit_local.devices.registry import DeviceRegistry
from petkit_local.events.history import readings_from_state, record_report_readings
from petkit_local.events.models import HistoryEvent, HistoryReading
from petkit_local.events.store import EventStore
from petkit_local.http.server import create_app
from petkit_local.media.retention import RetentionConfig, sweep_all
from petkit_local.mqtt.bridge import MQTTBridge
from petkit_local.web.api.history import api_history


async def test_events_survive_pruning_and_correct_after_restart(tmp_path):
    path = tmp_path / "history.db"
    store = EventStore(path)
    row = {"device_id": 1, "event_uid": "visit:2", "event_type": "2",
           "ts": 100.0, "source": "http", "content_json": {"amount": 1}}
    await store.upsert_event(row)
    await store.prune_events(101)
    await store.close()
    store = EventStore(path)
    try:
        await store.upsert_event({**row, "ts": 200.0, "content_json": {"amount": 2}})
        async with store._read() as session:
            from sqlalchemy import select
            rows = list(await session.scalars(select(HistoryEvent)))
            assert len(rows) == 1
            assert rows[0].content_json == '{"amount": 2}'
            assert rows[0].occurred_at is None
            assert rows[0].time_source == "receipt"
    finally:
        await store.close()


async def test_readings_record_changes_not_absent_or_invalid_values(event_store):
    await event_store.record_readings(1, "t5", {"sandPercent": 40}, "http", 10)
    await event_store.record_readings(1, "t5", {"sandPercent": 40}, "mqtt", 11)
    await event_store.record_readings(1, "t5", {"sandPercent": 0}, "mqtt", 12)
    async with event_store._read() as session:
        from sqlalchemy import select
        rows = list(await session.scalars(select(HistoryReading).order_by(HistoryReading.id)))
        assert [(r.value, r.source, r.unit) for r in rows] == [(40, "http", "%"), (0, "mqtt", "%")]
    assert readings_from_state({"sandPercent": None, "totalTime": float("nan")}) == []


async def test_absent_countdowns_do_not_sample_merged_device_state(event_store):
    registry = DeviceRegistry()
    device = registry.get_or_create(petkit_id=1, device_type="t5", serial_number="SN")
    device.state.update({"sprayLeftDays": 10, "deodorantLeftDays": 20})
    await record_report_readings(event_store, device, {"sandPercent": 40}, "mqtt")
    readings = await event_store.query_history("readings", device_id=1)
    assert [reading["reading_type"] for reading in readings] == ["litter.level"]


async def test_upgrade_backfills_retained_rows_once(tmp_path):
    path = tmp_path / "old.db"
    store = EventStore(path)
    await store.upsert_event({"device_id": 1, "event_uid": "old:2", "ts": 100})
    await store.close()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE history_events")
    store = EventStore(path)
    try:
        assert await store.backfill_shared_history(batch_size=1) == 1
        assert await store.backfill_shared_history(batch_size=1) == 0
        assert len(await store.query_history("events")) == 1
        assert len(await store.all_events()) == 1
    finally:
        await store.close()


async def test_backfill_resumes_after_a_committed_batch(tmp_path):
    path = tmp_path / "resume.db"
    store = EventStore(path)
    for uid in ("one:2", "two:2", "three:2"):
        await store.upsert_event({"device_id": 1, "event_uid": uid, "ts": 100})
    await store.close()
    with sqlite3.connect(path) as db:
        first_id = db.execute("SELECT min(id) FROM events").fetchone()[0]
        db.execute("DELETE FROM history_events WHERE event_uid != ?", ("one:2",))
        db.execute("INSERT INTO history_migrations (name, cursor, complete) VALUES (?, ?, 0)",
                   ("shared_history_events_v1", first_id))
    store = EventStore(path)
    try:
        assert await store.backfill_shared_history(batch_size=1) == 2
        assert {row["event_uid"] for row in await store.query_history("events")} == {
            "one:2", "two:2", "three:2"}
        assert await store.backfill_shared_history(batch_size=1) == 0
    finally:
        await store.close()


async def test_history_api_filters_and_pages(event_store):
    ts = datetime(2026, 11, 30, 12).timestamp()
    for device, event_type in [(1, "2"), (1, "3"), (2, "2")]:
        await event_store.upsert_event({"device_id": device, "event_type": event_type, "ts": ts})
    app = web.Application()
    app["event_store"] = event_store
    app.router.add_get("/api/history/{kind}", api_history)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.get("/api/history/events", params={"device": "1", "type": "2",
            "start": "2026-11-30", "end": "2026-11-30", "limit": "1"})
        data = await response.json()
        assert response.status == 200 and data["coverage"] == "unknown"
        assert [x["event_type"] for x in data["items"]] == ["2"]
        assert data["next_offset"] is None
        response = await client.get("/api/history/events", params={"limit": "1"})
        assert (await response.json())["next_offset"] == 1
        assert (await client.get("/api/history/events?start=bad")).status == 400
    finally:
        await client.close()


async def test_history_retention_is_independent_of_raw_events(event_store):
    await event_store.upsert_event({"device_id": 1, "event_uid": "one:2", "ts": 100})
    await event_store.record_readings(1, "t5", {"sandPercent": 30}, "http", 100)
    config = RetentionConfig()
    config.update({"events": {"max_days": 1}, "history": {"max_days": 5}})
    await sweep_all(event_store, config, now=2 * 86400)
    assert await event_store.all_events() == []
    assert len(await event_store.query_history("events")) == 1
    assert len(await event_store.query_history("readings")) == 1
    await sweep_all(event_store, config, now=6 * 86400)
    assert await event_store.query_history("events") == []
    assert await event_store.query_history("readings") == []


async def test_http_and_mqtt_reports_record_readings(event_store):
    registry = DeviceRegistry()
    device = registry.get_or_create(petkit_id=100, device_type="t5", serial_number="SN100")
    app = create_app(registry, {"api_url": "http://server/6/", "proxy_mode": False})
    app["event_store"] = event_store
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.post("/6/t5/dev_state_report",
            headers={"X-Device": "id=100&sn=SN100"}, json={"sandPercent": 40})
        assert response.status == 200
        bridge = MQTTBridge(registry, None, event_store=event_store)
        await bridge._handle_event(device, "property", {"params": {"litter": {"percent": 30}}})
        rows = await event_store.query_history("readings", device_id=100)
        assert [(row["value"], row["source"]) for row in rows] == [(30, "mqtt"), (40, "http")]
    finally:
        await client.close()
