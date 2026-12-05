"""A Bluetooth accessory relayed through an HTTP-only parent reports through event 53.

Seen on the owner's D4 (an ESP32 feeder that never reaches the local MQTT broker) with a CTW3
bound to it, 2026-12-05: the D4 posted `dev_event_report` with `event_type=53` and
`content={"payload":[{"cmd":230,"data":...}],"device":{"type":14,"mac":...}}`. Every frame decoded
with the existing CTW3 parser, but only the MQTT path was wired to it, so the readings were dropped.
"""
import json
import tempfile
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.ble.relay_apply import apply_relayed_content
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.events.store import EventStore
from petkit_local.http.server import create_app

# A real cmd-230 frame set relayed by a D4 for a CTW3 (type 14 on the wire).
FRAME = "AQEBAgAAAAAAAADd22EBAAC7gAAUERB8ZAAKCfoIAwMAGQ4QAAIAAAAA"
MAC = "a4c138e62b9e"
HDR = {"X-Device": "id=20&sn=SN20"}
CONFIG = {"api_url": "http://x/6/", "mqtt_port": 1883, "proxy_mode": False,
          "proxy_upstream": "", "proxy_block_run_cmd": True, "capture": False}


def _ble():
    ble = BLERegistry()
    ble.register(ble_type="ctw3", petkit_id=900001, mac=MAC, link_with=20)
    return ble


def _content(mac=MAC):
    return {"payload": [{"cmd": 230, "data": FRAME}], "device": {"type": 14, "mac": mac}}


def test_a_relayed_frame_updates_the_accessory_it_names():
    ble = _ble()
    dev, fragment, _ = apply_relayed_content(ble, _content())
    assert dev is not None and fragment
    assert dev.state["states"]["batteryPercent"] == 100
    assert dev.last_seen > 0


def test_content_may_arrive_as_a_json_string():
    ble = _ble()
    dev, fragment, content = apply_relayed_content(ble, json.dumps(_content()))
    assert dev is not None and fragment and content["device"]["mac"] == MAC


def test_an_unknown_mac_or_junk_changes_nothing_and_does_not_raise():
    ble = _ble()
    for junk in (_content("aabbccddeeff"), "not json", None, [], {}, 7):
        dev, fragment, _ = apply_relayed_content(ble, junk)
        assert dev is None and fragment == {}
    assert apply_relayed_content(None, _content())[0] is None


async def test_event_53_over_http_reaches_the_accessory():
    with tempfile.TemporaryDirectory() as tmp:
        reg = DeviceRegistry()
        reg.get_or_create(petkit_id=20, device_type="d4", serial_number="SN20")
        ble = _ble()
        app = create_app(reg, dict(CONFIG))
        app["ble_registry"] = ble
        app["event_store"] = EventStore(Path(tmp) / "petkit.db")
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            r = await client.post("/6/d4/dev_event_report", headers=HDR, data={
                "event_type": "53", "event_id": "20_1", "timestamp": "1796451543",
                "content": json.dumps(_content())})
            assert r.status == 200
            dev = ble.get_by_mac(MAC)
            assert dev.state["states"]["batteryPercent"] == 100
            assert dev.state["states"]["todayPumpRunTime"] > 0
        finally:
            await client.close()
            await app["event_store"].close()
