"""K3 readings from a parent's HTTP telemetry reach the linked accessory."""
import json
from urllib.parse import urlencode

from aiohttp.test_utils import TestClient, TestServer

from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.events.store import EventStore
from petkit_local.http.server import create_app


async def test_http_state_and_event_snapshot_update_only_linked_k3(tmp_path):
    devices = DeviceRegistry()
    devices.get_or_create(petkit_id=1, device_type='t4')
    ble = BLERegistry(persist_path=tmp_path / 'ble.json')
    k3 = ble.register(ble_type='k3', petkit_id=2, mac='AABBCCDDEEFF', link_with=1)
    other = ble.register(ble_type='k3', petkit_id=3, mac='AABBCCDDEE00', link_with=99)
    store = EventStore(tmp_path / 'events.db')
    app = create_app(devices, {'api_url': 'http://server/6/', 'proxy_mode': False})
    app['ble_registry'] = ble
    app['event_store'] = store
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        headers = {'X-Device': 'id=1&type=T4'}
        response = await client.post('/6/t4/dev_state_report', headers=headers,
                                     data={'state': json.dumps({'battery': 80, 'liquid': 60})})
        assert response.status == 200
        assert k3.state['consumables'] == {'battery': 80, 'liquid': 60}
        response = await client.post('/6/t4/dev_event_report', headers=headers,
            data=urlencode({'event_type': '19', 'event_id': 'e1',
                            'state': json.dumps({'battery': 75})}))
        assert response.status == 200
        assert k3.state['consumables'] == {'battery': 75, 'liquid': 60}
        assert not other.state.get('consumables')
    finally:
        await client.close()
        await store.close()
