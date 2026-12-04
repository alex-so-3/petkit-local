"""One delivery path for PetKit commands, with receipts and actuator expiry (ADR-0008)."""
import json
import time

import pytest
from aiohttp.test_utils import TestClient, TestServer

from petkit_local.core.commands import CommandState
from petkit_local.devices.base import Device
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.manufacturers.petkit.commands import make_mqtt_property_set
from petkit_local.http.server import create_app
from petkit_local.manufacturers.petkit.delivery import (
    ACTUATOR_TTL_SECONDS, COMMAND_LOG, deliver, is_actuator,
)

HDR = {"X-Device": "id=100&sn=SN100"}
CONFIG = {"api_url": "http://server/6/", "mqtt_port": 1883, "proxy_mode": False,
          "proxy_upstream": "", "proxy_block_run_cmd": True}


@pytest.fixture(autouse=True)
def _fresh_log():
    COMMAND_LOG.clear()
    yield
    COMMAND_LOG.clear()


class Bridge:
    def __init__(self, fail=False):
        self._client = object()
        self.sent = []
        self._fail = fail

    async def publish_to_device(self, device, suffix, envelope):
        if self._fail:
            raise ConnectionError("broker gone")
        self.sent.append((suffix, envelope))


def _clean():
    return ("start", {"method": "thing.service.start", "id": "1",
                      "params": {"start_action": 0}, "version": "1.0"})


def _setting():
    return ("property/set", make_mqtt_property_set({"manualLock": 1}))


def test_actuators_are_the_one_shot_services_only():
    assert is_actuator(_clean()[1])
    assert is_actuator({"method": "thing.service.feed_realtime"})
    assert is_actuator({"method": "thing.service.feed_realtime_cancel"})
    assert not is_actuator(_setting()[1])
    assert not is_actuator({"method": "thing.service.end"})  # a stop is not withheld
    assert not is_actuator("run_cmd text")


async def test_mqtt_is_sent_never_confirmed():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    bridge = Bridge()
    receipt = await deliver(d, *_clean(), bridge=bridge)
    assert receipt.state is CommandState.SENT and receipt.transport == "mqtt"
    assert bridge.sent and not d.command_queue
    assert COMMAND_LOG.get(receipt.request_id) is receipt


async def test_a_failed_publish_falls_back_to_the_queue_once():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    receipt = await deliver(d, *_clean(), bridge=Bridge(fail=True))
    assert receipt.state is CommandState.QUEUED and len(d.command_queue) == 1


async def test_only_actuators_get_a_deadline_in_the_queue():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    await deliver(d, *_clean(), now=1000.0)
    await deliver(d, *_setting(), now=1000.0)
    act, setting = d.command_queue
    assert act["_expires_at"] == 1000.0 + ACTUATOR_TTL_SECONDS
    assert "_expires_at" not in setting and "_request_id" in setting


async def test_the_pop_drops_expired_actuators_and_strips_bookkeeping():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    stale = await deliver(d, *_clean(), now=1000.0)
    old_setting = await deliver(d, *_setting(), now=1000.0)
    d.command_queue.append("raw run_cmd")                       # patcher shape
    d.command_queue.append({"msgType": 1, "payload": {"feed_get": "1"}})  # nudge shape
    fresh = await deliver(d, *_clean(), now=1000.0 + ACTUATOR_TTL_SECONDS + 5)

    cmds, sent, expired = d.pop_commands_detailed(now=1000.0 + ACTUATOR_TTL_SECONDS + 10)
    assert expired == [stale.request_id]
    assert sent == [old_setting.request_id, fresh.request_id]  # settings never expire
    assert "raw run_cmd" in cmds and {"msgType": 1, "payload": {"feed_get": "1"}} in cmds
    assert len(cmds) == 4
    for cmd in cmds:
        if isinstance(cmd, dict):
            assert "_request_id" not in cmd and "_expires_at" not in cmd
    assert not d.command_queue  # at-most-once: drained regardless


async def test_heartbeat_never_sends_an_expired_feed_and_says_so():
    reg = DeviceRegistry()
    app = create_app(reg, CONFIG)
    async with TestClient(TestServer(app)) as client:
        await client.post("/6/t5/dev_signup", headers=HDR)
        d = reg.get(100)
        late = await deliver(d, *_clean(), now=time.time() - ACTUATOR_TTL_SECONDS - 1)
        r = await client.get("/6/poll/t5/heartbeat", headers=HDR)
        result = (await r.json())["result"]
        assert result == [{"time": result[0]["time"]}]  # the idle answer
        assert COMMAND_LOG.get(late.request_id).state is CommandState.EXPIRED

        ontime = await deliver(d, *_clean())
        r = await client.get("/6/poll/t5/heartbeat", headers=HDR)
        (entry,) = (await r.json())["result"]
        content = json.loads(entry["content"])
        assert content["payload"] == {"start_action": 0}
        assert "_request_id" not in entry["content"] and "_expires_at" not in entry["content"]
        receipt = COMMAND_LOG.get(ontime.request_id)
        assert receipt.state is CommandState.SENT and receipt.transport == "heartbeat"


async def test_the_log_is_bounded_per_device():
    from petkit_local.manufacturers.petkit.delivery import CommandLog
    log = CommandLog(per_device=3, total=5)
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    receipts = [await deliver(d, *_setting(), command_log=log) for _ in range(4)]
    kept = log.for_device("petkit:1")
    assert [r.request_id for r in kept] == [r.request_id for r in reversed(receipts[1:])]
    assert log.get(receipts[0].request_id) is None


async def test_panel_reports_the_receipt_and_serves_it():
    from petkit_local.devices.ble import BLERegistry
    from petkit_local.web.hub import EventHub
    from petkit_local.web.panel import create_panel_app

    reg = DeviceRegistry()
    reg.get_or_create(petkit_id=1, device_type="t5", serial_number="SN")
    app = create_panel_app(reg, BLERegistry(), EventHub(),
                           {"api_url": "http://x/6/", "mqtt_tls": True, "mqtt_tls_port": 443,
                            "capture": False, "capture_dir": "/nope"}, None)
    async with TestClient(TestServer(app)) as c:
        r = await c.post("/api/devices/1/command", json={"action": "cleaning_start"})
        out = await r.json()
        assert out["delivered"] == "heartbeat-queue" and out["state"] == "queued"
        assert "_request_id" not in out["envelope"]
        r = await c.get(f"/api/commands/{out['request_id']}")
        assert (await r.json())["state"] == "queued"
        r = await c.get("/api/commands?device=1")
        assert [i["request_id"] for i in (await r.json())["items"]] == [out["request_id"]]
        assert (await c.get("/api/commands/nope")).status == 404
        assert (await c.get("/api/commands?device=x")).status == 400


# --- evidence (P2.4) ---------------------------------------------------------

from petkit_local.manufacturers.petkit.delivery import (  # noqa: E402
    note_feed_report, note_property_post, note_service_reply,
)


async def test_a_matching_reply_acknowledges_but_never_confirms():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    suffix, env = _clean()
    receipt = await deliver(d, suffix, env, bridge=Bridge())
    assert not note_service_reply(d, "start", {"id": "999"})          # not ours
    assert note_service_reply(d, "start", {"id": env["id"], "code": 200})
    assert receipt.state is CommandState.ACKNOWLEDGED and "code 200" in receipt.detail


async def test_an_ambiguous_reply_upgrades_nothing():
    """Envelope ids are epoch seconds: two starts in one second share one."""
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    a = await deliver(d, *_clean(), bridge=Bridge())
    b = await deliver(d, *_clean(), bridge=Bridge())
    assert not note_service_reply(d, "start", {"id": "1"})
    assert a.state is b.state is CommandState.SENT


async def test_a_feed_is_confirmed_only_by_a_dispensed_amount():
    d = Device(device_type="d4s", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    env = {"method": "thing.service.feed_realtime", "id": "7",
           "params": {"amount1": 1, "amount2": 0, "id": "r_20261204_100_100-1"}}
    receipt = await deliver(d, "feed_realtime", env, bridge=Bridge())
    assert note_feed_report(d, {"id": "r_20261204_100_100-1"})          # feed_start
    assert receipt.state is CommandState.ACKNOWLEDGED
    assert note_feed_report(d, {"id": "r_20261204_100_100-1", "real_amount1": 1,
                                "real_amount2": 0, "result": 0})
    assert receipt.state is CommandState.CONFIRMED

    empty = await deliver(d, "feed_realtime", {**env, "params": {**env["params"], "id": "r2"}},
                          bridge=Bridge())
    note_feed_report(d, {"id": "r2", "real_amount1": 0, "real_amount2": 0, "result": 4})
    assert empty.state is CommandState.ACKNOWLEDGED
    assert "nothing dispensed (result 4)" in empty.detail


async def test_a_property_echo_confirms_the_value_that_was_written():
    d = Device(device_type="t5", petkit_id=1, serial_number="S")
    d.mqtt_connected = True
    lock = await deliver(d, "property/set", make_mqtt_property_set({"manualLock": 1}),
                         bridge=Bridge())
    tz = await deliver(d, "property/set", make_mqtt_property_set({"timezone": "5.75"}),
                       bridge=Bridge())
    assert note_property_post(d, {"manualLock": 0, "timezone": 3.0}) == 0  # not (yet) ours
    assert lock.state is tz.state is CommandState.SENT
    assert note_property_post(d, {"manualLock": 1, "timezone": 5.8}) == 2  # %.1f readback
    assert lock.state is tz.state is CommandState.CONFIRMED


async def test_the_bridge_routes_a_device_reply_to_the_receipt():
    from petkit_local.mqtt.bridge import MQTTBridge

    reg = DeviceRegistry()
    d = reg.get_or_create(petkit_id=1, device_type="t5", serial_number="S")
    d.mqtt_connected = True
    bridge = MQTTBridge(reg)
    bridge._client = None  # nothing is published back in this test
    suffix, env = _clean()
    receipt = await deliver(d, suffix, env, bridge=Bridge())
    topic = f"/sys/{d.mqtt_product_key}/{d.mqtt_device_name}/thing/service/start_reply"
    from tests._fakes import FakeMessage
    await bridge._handle_message(FakeMessage(topic, json.dumps({"id": env["id"], "code": 200}).encode()))
    assert receipt.state is CommandState.ACKNOWLEDGED
