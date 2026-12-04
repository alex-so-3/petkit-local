"""Contributions count only evidence-backed completed activities."""
import sqlite3
import os
import time
from datetime import datetime

import pytest

from petkit_local.manufacturers.petkit.readings import record_petkit_readings
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from petkit_local.events.store import EventStore
from petkit_local.utils.timeutil import local_day_bounds
from petkit_local.web.api.history_summary import api_history_summary


def report(uid, event_type, ts, content, kind):
    return {"device_id": 1, "device_type": "t5", "event_uid": uid,
            "related_event": uid.rsplit(":", 1)[0], "event_type": event_type,
            "event_kind": kind, "ts": ts, "source": "http", "content_json": content}


async def test_episode_retry_correction_survives_raw_pruning_and_restart(tmp_path):
    path = tmp_path / "db.sqlite"
    store = EventStore(path)
    row = report("visit:10", "10", 1800000000,
                 {"time_in": 1799999900, "time_out": 1799999920, "pet_weight": 4200},
                 "toilet_visit")
    await store.upsert_event(row)
    await store.upsert_event(row)
    await store.upsert_event(report("visit:9", "9", 1800000001, {}, "toilet_visit"))
    await store.upsert_event(report("seen:20", "20", 1800000001,
                                    {"petEvent": 1, "toiletEvent": 0}, "pet"))
    await store.upsert_event(report("not-a-visit:10", "10", 1800000001,
                                    {"toiletEvent": 0}, "toilet_visit"))
    await store.upsert_event(report("clean:5", "5", 1800000001, {}, "cleaning"))
    await store.prune_events(1800000010)
    await store.close()
    store = EventStore(path)
    try:
        await store.upsert_event({**row, "ts": 1800000020,
                                  "content_json": {"time_in": 1799999900,
                                                   "time_out": 1799999930, "pet_weight": 4300}})
        episodes = await store.history_episodes(1, 0, 4102444800)
        assert len(episodes) == 2
        visit = next(e for e in episodes if e["kind"] == "toilet_visit")
        assert (visit["weight"], visit["duration"], visit["time_source"]) == (4300, 30, "device")
    finally:
        await store.close()


async def test_episode_backfill_uses_history_after_raw_events_were_pruned(tmp_path):
    path = tmp_path / "old.db"
    store = EventStore(path)
    await store.upsert_event(report("visit:10", "10", 1800000000, {}, "toilet_visit"))
    await store.prune_events(1800000001)
    await store.close()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE history_episodes")
    store = EventStore(path)
    try:
        assert await store.backfill_history_episodes(batch_size=1) == 1
        assert await store.backfill_history_episodes(batch_size=1) == 0
        assert len(await store.history_episodes(1, 0, 4102444800)) == 1
    finally:
        await store.close()


async def test_episode_backfill_resumes_after_a_committed_batch(tmp_path):
    path = tmp_path / "resume.db"
    store = EventStore(path)
    for session in ("one", "two", "three"):
        await store.upsert_event(report(f"{session}:10", "10", 1800000000, {}, "toilet_visit"))
    await store.close()
    with sqlite3.connect(path) as db:
        first_key = db.execute("SELECT key FROM history_events ORDER BY key LIMIT 1").fetchone()[0]
        db.execute("DELETE FROM history_episodes WHERE source_key != ?", (first_key,))
        db.execute("INSERT INTO episode_backfills (name, cursor, complete) VALUES (?, ?, 0)",
                   ("episodes_v1", first_key))
    store = EventStore(path)
    try:
        assert await store.backfill_history_episodes(batch_size=1) == 2
        assert await store.backfill_history_episodes(batch_size=1) == 0
        assert len(await store.history_episodes(1, 0, 4102444800)) == 3
    finally:
        await store.close()


async def test_event_and_episode_rollback_together(event_store):
    with pytest.raises(RuntimeError):
        async with event_store.transaction():
            await event_store.upsert_event(report("visit:10", "10", 1800000000, {}, "toilet_visit"))
            raise RuntimeError("simulate interrupted write")
    assert await event_store.all_events() == []
    assert await event_store.query_history("events") == []
    assert await event_store.history_episodes(1, 0, 4102444800) == []


async def test_same_session_id_is_scoped_by_device_and_activity(event_store):
    visit = report("shared:10", "10", 1800000000, {}, "toilet_visit")
    cleaning = report("shared:5", "5", 1800000001, {}, "cleaning")
    await event_store.upsert_event(visit)
    await event_store.upsert_event(cleaning)
    await event_store.upsert_event({**visit, "device_id": 2})
    first = await event_store.history_episodes(1, 0, 4102444800)
    second = await event_store.history_episodes(2, 0, 4102444800)
    assert {row["kind"] for row in first} == {"toilet_visit", "cleaning"}
    assert len(second) == 1 and second[0]["kind"] == "toilet_visit"


async def test_unverified_semantic_report_does_not_replace_http_contribution(event_store):
    first = report("visit:10", "10", 1800000000, {}, "toilet_visit")
    second = {**report("visit:pet_out", "pet_out", 1800000010, {}, "toilet_visit"),
              "source": "mqtt"}
    await event_store.upsert_event(first)
    await event_store.upsert_event(second)
    await event_store.upsert_event({**second, "ts": 1800000020, "event_kind": "pet",
                                   "content_json": {"petEvent": 1, "toiletEvent": 0}})
    episodes = await event_store.history_episodes(1, 0, 4102444800)
    assert len(episodes) == 1
    assert episodes[0]["source"] == "http"
    assert episodes[0]["received_at"] == 1800000000


async def test_mqtt_semantic_events_remain_in_history_but_do_not_create_counts(event_store):
    for event_type, kind in (("pet_out", "toilet_visit"), ("clean_over", "cleaning")):
        await event_store.upsert_event({**report(f"episode:{event_type}", event_type,
            1800000000, {}, kind), "source": "mqtt"})
    assert len(await event_store.query_history("events")) == 2
    assert await event_store.history_episodes(1, 0, 4102444800) == []


@pytest.mark.parametrize("event_type,source", [("10", "mqtt"), ("pet_out", "http"), ("10", None)])
async def test_unverified_transport_and_event_names_are_not_counted(event_store, event_type, source):
    await event_store.upsert_event({**report(f"episode:{event_type}", event_type,
        1800000000, {}, "toilet_visit"), "source": source})
    assert len(await event_store.query_history("events")) == 1
    assert await event_store.history_episodes(1, 0, 4102444800) == []


async def test_correction_moves_a_contribution_to_its_reported_period(event_store):
    earlier = datetime(2026, 11, 29, 12).timestamp()
    later = datetime(2026, 11, 30, 12).timestamp()
    row = report("visit:10", "10", later, {"time_in": earlier}, "toilet_visit")
    await event_store.upsert_event(row)
    await event_store.upsert_event({**row, "ts": later + 1, "content_json": {"time_in": later}})
    assert await event_store.history_episodes(1, earlier - 1, later - 1) == []
    assert len(await event_store.history_episodes(1, later - 1, later + 2)) == 1


async def test_summary_filters_local_day_and_reports_unknown_coverage(event_store):
    timestamp = datetime(2026, 11, 30, 12).timestamp()
    await event_store.upsert_event(report("visit:10", "10", timestamp, {}, "toilet_visit"))
    await event_store.upsert_event(report("visit:9", "9", timestamp, {}, "toilet_visit"))
    await event_store.upsert_event(report("clean:5", "5", timestamp, {}, "cleaning"))
    app = web.Application()
    app["event_store"] = event_store
    app.router.add_get("/api/history-summary", api_history_summary)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.get("/api/history-summary", params={"device": "1",
            "start": "2026-11-30", "end": "2026-11-30", "group": "day"})
        body = await response.json()
        assert body["coverage"]["status"] == "unknown"
        assert body["coverage"]["event_first_received"] == timestamp
        assert body["periods"] == [{"period": "2026-11-30", "observed_toilet_visits": 1,
                                    "observed_cleaning_completions": 1, "receipt_time_episodes": 2}]
        assert (await client.get("/api/history-summary?device=1&start=bad")).status == 400
    finally:
        await client.close()


async def test_retention_records_known_pruned_observations(event_store):
    await event_store.upsert_event(report("visit:10", "10", 100, {}, "toilet_visit"))
    await record_petkit_readings(event_store, 1, "t5", {"sandPercent": 40}, "http", 120)
    await event_store.prune_shared_history(200)
    bounds = await event_store.history_observed_bounds(1)
    assert bounds["status"] == "unknown"
    assert bounds["event_first_received"] is None
    assert bounds["latest_pruned_event"] == 100
    assert bounds["latest_pruned_reading"] == 120


async def test_daily_summary_obeys_dst_boundaries(event_store):
    original = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Warsaw"
    time.tzset()
    try:
        for day, expected_hours in (("2026-03-29", 23), ("2026-10-25", 25)):
            start, end, _ = local_day_bounds(day)
            assert end - start == expected_hours * 3600
            local_noon = datetime.fromisoformat(day + "T12:00:00").timestamp()
            await event_store.upsert_event(report(f"{day}:10", "10", local_noon, {}, "toilet_visit"))
            rows = await event_store.history_episodes(1, start, end)
            assert len(rows) == 1
    finally:
        if original is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = original
        time.tzset()


async def test_episodes_carry_identity_and_keep_their_2_7_keys(tmp_path):
    """The episode key is persisted; making it identity-driven must not change
    it for PetKit, or every 2.7.0 contribution would be duplicated."""
    import json
    from petkit_local.events.episodes import episode_from_report

    store = EventStore(tmp_path / "db.sqlite")
    try:
        await store.upsert_event(report("visit:10", "10", 1800000000, {}, "toilet_visit"))
        (episode,) = await store.history_episodes(1, 0, 4102444800)
        assert json.loads(episode["key"])[:3] == ["petkit", "1", "toilet_visit"]
        with sqlite3.connect(tmp_path / "db.sqlite") as db:
            row = db.execute("SELECT manufacturer, native_id FROM history_episodes").fetchone()
        assert row == ("petkit", "1")
    finally:
        await store.close()
    # A PetKit code means nothing on another manufacturer's report.
    other = {"key": "k", "manufacturer": "petlibro", "native_id": "x", "device_id": 1,
             "device_type": "t5", "event_type": "10", "event_kind": "toilet_visit",
             "source": "http", "received_at": 1.0, "content_json": "{}"}
    assert episode_from_report(other) is None


async def test_a_2_7_database_gains_episode_identity_on_upgrade(tmp_path):
    path = tmp_path / "old.db"
    store = EventStore(path)
    await store.upsert_event(report("visit:10", "10", 1800000000, {}, "toilet_visit"))
    await store.close()
    with sqlite3.connect(path) as db:  # the 2.7.0 shape: no identity columns
        db.execute("ALTER TABLE history_episodes DROP COLUMN manufacturer")
        db.execute("ALTER TABLE history_episodes DROP COLUMN native_id")
    store = EventStore(path)
    try:
        assert len(await store.history_episodes(1, 0, 4102444800)) == 1
    finally:
        await store.close()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT manufacturer, native_id FROM history_episodes").fetchall() \
            == [("petkit", "1")]


async def test_readings_are_keyed_by_identity_not_by_petkit(event_store):
    from petkit_local.core.identity import DeviceIdentity

    other = DeviceIdentity("petlibro", "ABC")
    reading = [("water.level", 50.0, "%", "reported")]
    await event_store.record_readings(other, 1, "plwf106", reading, "mqtt", 100)
    await event_store.record_readings(other, 1, "plwf106", reading, "mqtt", 200)  # unchanged
    await record_petkit_readings(event_store, 1, "t5", {"sandPercent": 50}, "http", 300)
    rows = await event_store.query_history("readings", device_id=1, limit=10)
    assert sorted((r["manufacturer"], r["native_id"]) for r in rows) == [
        ("petkit", "1"), ("petlibro", "ABC")]
