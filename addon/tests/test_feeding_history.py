"""D4S historical feeding projections survive retries, pruning and restart."""
from datetime import datetime

from aiohttp.test_utils import TestClient, TestServer
from aiohttp import web

from petkit_local.events.store import EventStore
from petkit_local.web.api.feeding_history import api_feeding_history


def completion(uid, amount1=2, amount2=0, ts=1796078969):
    return {"device_id": 42, "device_type": "d4s", "event_type": "4",
            "event_uid": uid, "related_event": uid.rsplit(':', 1)[0],
            "event_kind": "feeding", "ts": ts,
            "content_json": {"completed_at": ts, "manual": 0,
                             "real_amount1": amount1, "real_amount2": amount2,
                             "result": 0, "err_code": 0}}


async def test_history_retries_corrections_pruning_and_restart(tmp_path):
    path = tmp_path / 'data' / 'petkit.db'
    store = EventStore(path)
    row = completion('session:4')
    await store.upsert_event(row)
    await store.upsert_event(row)
    await store.upsert_event(completion('session:4', 1, 1))
    rows = await store.feeding_history(42, 0, 4102444800)
    assert len(rows) == 1
    assert (rows[0]['hopper1'], rows[0]['hopper2'], rows[0]['origin']) == (1, 1, 'unknown')
    await store.prune_events(4102444800)
    await store.close()
    reopened = EventStore(path)
    try:
        assert len(await reopened.feeding_history(42, 0, 4102444800)) == 1
        await reopened.upsert_event(completion('session:4', 2, 1))
        rows = await reopened.feeding_history(42, 0, 4102444800)
        assert len(rows) == 1 and rows[0]['hopper1'] == 2
    finally:
        await reopened.close()


async def test_backfill_existing_events_without_changing_originals(tmp_path):
    import sqlite3
    path = tmp_path / 'petkit.db'
    store = EventStore(path)
    await store.upsert_event(completion('old:4'))
    await store.close()
    with sqlite3.connect(path) as db:
        # Simulate an existing installation created before the new table.
        db.execute('DROP TABLE feeding_episodes')
    store = EventStore(path)
    try:
        assert await store.backfill_feeding_history(batch_size=1) == 1
        assert await store.backfill_feeding_history(batch_size=1) == 0
        assert len(await store.feeding_history(42, 0, 4102444800)) == 1
        assert len(await store.all_events()) == 1
    finally:
        await store.close()


async def test_daily_and_monthly_api(event_store):
    ts = datetime(2026, 11, 30, 12).timestamp()
    await event_store.upsert_event({**completion('a:4', 2, 0, ts), '_feeding_origin': 'manual'})
    await event_store.upsert_event(completion('b:4', 0, 1, ts))
    app = web.Application()
    app['event_store'] = event_store
    app.router.add_get('/api/feeding-history', api_feeding_history)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        for group, period in [('day', '2026-11-30'), ('month', '2026-11')]:
            response = await client.get('/api/feeding-history', params={
                'device': '42', 'start': '2026-11-01', 'end': '2026-11-30', 'group': group})
            body = await response.json()
            assert body['coverage'] == 'unknown'
            assert body['periods'][0]['period'] == period
            assert body['periods'][0]['hopper1_portions'] == 2
            assert body['periods'][0]['hopper2_portions'] == 1
            assert body['periods'][0]['origin_unknown'] == 1
            assert body['periods'][0]['origin_manual'] == 1
            assert body['periods'][0]['manual_hopper1_portions'] == 2
    finally:
        await client.close()


async def test_missing_hopper_amount_is_not_reported_as_zero(event_store):
    row = completion('missing:4')
    del row['content_json']['real_amount2']
    ts = datetime(2026, 11, 30, 12).timestamp()
    row['ts'] = row['content_json']['completed_at'] = ts
    await event_store.upsert_event(row)
    app = web.Application()
    app['event_store'] = event_store
    app.router.add_get('/api/feeding-history', api_feeding_history)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.get('/api/feeding-history', params={
            'device': '42', 'start': '2026-11-30', 'end': '2026-11-30'})
        period = (await response.json())['periods'][0]
        assert period['hopper1_portions'] == 2
        assert period['hopper2_portions'] is None
        assert period['unknown_amount_episodes'] == 1
    finally:
        await client.close()


async def test_history_rolls_back_with_event_transaction(event_store):
    try:
        async with event_store.transaction():
            await event_store.upsert_event(completion('rollback:4'))
            raise RuntimeError('abort')
    except RuntimeError:
        pass
    assert await event_store.all_events() == []
    assert await event_store.feeding_history(42, 0, 4102444800) == []


async def test_other_devices_and_non_feeding_events_are_not_projected(event_store):
    for index, changes in enumerate(({'device_type': 't4'}, {'event_type': '5'},
                                     {'device_type': 'd4sh'})):
        row = completion(f'other-{index}:4')
        row.update(changes)
        await event_store.upsert_event(row)
    assert len(await event_store.all_events()) == 3
    assert await event_store.feeding_history(42, 0, 4102444800) == []


async def test_manual_origin_requires_echoed_locally_issued_feed_id(event_store):
    from petkit_local.devices.base import Device
    from petkit_local.events.feeding_history import manual_feed_origin
    from petkit_local.ha.categories import get_entities_for_device
    from petkit_local.ha.commands import handle_ha_command

    device = Device(device_type='d4s', petkit_id=42)
    entity = next(e for e in get_entities_for_device(device) if e.key == 'feed_hopper_1')
    _, envelope = handle_ha_command(device, entity, '')
    feed_id = envelope['params']['id']
    row = completion('manual:4')
    row['content_json']['id'] = feed_id
    row['_feeding_origin'] = manual_feed_origin(device, row['content_json'])
    assert row['_feeding_origin'] == 'manual'
    await event_store.upsert_event(row)
    await event_store.upsert_event({**row, '_feeding_origin': 'unknown'})
    result = await event_store.feeding_history(42, 0, 4102444800)
    assert result[0]['origin'] == 'manual'
    assert manual_feed_origin(device, {'id': 'not-the-command'}) == 'unknown'
    device.config['local']['manualFeedIds'].append(feed_id)
    assert manual_feed_origin(device, {'id': feed_id}) == 'unknown'


def test_manual_command_ids_survive_device_registry_restart(tmp_path):
    from petkit_local.devices.registry import DeviceRegistry
    from petkit_local.events.feeding_history import manual_feed_origin
    from petkit_local.ha.categories import get_entities_for_device
    from petkit_local.ha.commands import handle_ha_command

    path = tmp_path / 'devices.json'
    registry = DeviceRegistry(persist_path=path)
    device = registry.get_or_create(petkit_id=42, device_type='d4s')
    entity = next(e for e in get_entities_for_device(device) if e.key == 'feed_hopper_2')
    _, cmd = handle_ha_command(device, entity, '')
    registry.save()
    restored = DeviceRegistry(persist_path=path).get(42)
    assert manual_feed_origin(restored, {'id': cmd['params']['id']}) == 'manual'


async def test_http_and_mqtt_completions_share_one_episode(event_store):
    http = completion('same:4', 2, 0)
    mqtt = {**completion('same:feed_over', 2, 0), 'event_type': 'feed_over'}
    await event_store.upsert_event(http)
    await event_store.upsert_event(mqtt)
    assert len(await event_store.all_events()) == 2
    rows = await event_store.feeding_history(42, 0, 4102444800)
    assert len(rows) == 1 and rows[0]['hopper1'] == 2


async def test_late_retry_preserves_receipt_day_and_accepts_better_device_day(event_store):
    row = completion('late:4', ts=1796078969)
    del row['content_json']['completed_at']
    await event_store.upsert_event(row)
    await event_store.prune_events(4102444800)
    row['ts'] += 86400
    await event_store.upsert_event(row)
    saved = (await event_store.feeding_history(42, 0, 4102444800))[0]
    assert saved['occurred_at'] == 1796078969 and saved['time_source'] == 'receipt'
    row['content_json']['day'] = 20261129
    await event_store.upsert_event(row)
    saved = (await event_store.feeding_history(42, 0, 4102444800))[0]
    assert datetime.fromtimestamp(saved['occurred_at']).strftime('%Y%m%d') == '20261129'
    assert saved['time_source'] == 'device_day'


async def test_legacy_pruned_contribution_migrates_to_session_key(tmp_path):
    import sqlite3
    path = tmp_path / 'old.db'
    store = EventStore(path)
    await store.upsert_event(completion('legacy:4'))
    await store.prune_events(4102444800)
    await store.close()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE feeding_episodes SET key = '42:uid:legacy:4'")
    store = EventStore(path)
    try:
        await store.backfill_feeding_history()
        await store.upsert_event({**completion('legacy:feed_over'), 'event_type': 'feed_over'})
        rows = await store.feeding_history(42, 0, 4102444800)
        assert len(rows) == 1 and rows[0]['key'] == '42:session:legacy'
    finally:
        await store.close()
