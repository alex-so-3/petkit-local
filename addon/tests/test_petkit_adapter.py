"""The thin PetKit adapter (ADR-0002) and the read-only /api/v2 views."""
import pytest
from aiohttp.test_utils import TestClient, TestServer

from petkit_local.core.adapters import AdapterHost, ManufacturerAdapter
from petkit_local.core.commands import CommandRequest, CommandState
from petkit_local.core.identity import DeviceIdentity
from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.manufacturers.petkit.adapter import PetKitAdapter
from petkit_local.manufacturers.petkit.delivery import COMMAND_LOG


@pytest.fixture(autouse=True)
def _fresh_log():
    COMMAND_LOG.clear()
    yield
    COMMAND_LOG.clear()


def _registries():
    reg = DeviceRegistry()
    feeder = reg.get_or_create(petkit_id=10, device_type="d4s", serial_number="F")
    reg.get_or_create(petkit_id=20, device_type="t4", serial_number="T")
    ble = BLERegistry()
    ble.register(ble_type="w5", petkit_id=700, mac="AABBCCDDEEFF", link_with=10)
    return reg, ble, feeder


def test_the_adapter_satisfies_the_core_protocol():
    reg, ble, _ = _registries()
    assert isinstance(PetKitAdapter(registry=reg, ble_registry=ble), ManufacturerAdapter)


async def test_snapshots_map_identity_relations_and_unknowns():
    reg, ble, feeder = _registries()
    snaps = {s.identity.key: s for s in
             await PetKitAdapter(registry=reg, ble_registry=ble).list_devices()}
    f = snaps["petkit:10"]
    assert (f.model, f.category, f.relations.channels) == ("d4s", "feeder", ("hopper1", "hopper2"))
    assert f.relations.children == (DeviceIdentity("petkit", "700"),)
    assert f.online is None and f.last_seen is None  # never contacted: unknown, not offline
    fountain = snaps["petkit:700"]
    assert fountain.relations.parent == DeviceIdentity("petkit", "10")
    assert fountain.category == "fountain" and fountain.online is None
    assert snaps["petkit:20"].category == "litter_box"

    feeder.last_heartbeat = 123.0
    feeder.online = True
    f = {s.identity.key: s for s in
         await PetKitAdapter(registry=reg, ble_registry=ble).list_devices()}["petkit:10"]
    assert f.online is True and f.last_seen == 123.0


def test_capabilities_are_graded_and_only_where_backed():
    reg, ble, _ = _registries()
    adapter = PetKitAdapter(registry=reg, ble_registry=ble)
    feeder = {c.id for c in adapter.capabilities(DeviceIdentity("petkit", "10"))}
    litter = {c.id for c in adapter.capabilities(DeviceIdentity("petkit", "20"))}
    assert "food.dispense" in feeder and "litter.clean" not in feeder
    assert "litter.clean" in litter and "device.timezone" not in litter  # T4 has no evidence
    assert all(str(c.support) == "fixture-tested"
               for c in adapter.capabilities(DeviceIdentity("petkit", "10")))
    assert adapter.capabilities(DeviceIdentity("petlibro", "10")) == []
    assert adapter.capabilities(DeviceIdentity("petkit", "999")) == []


async def test_execute_delivers_or_rejects_with_a_reason():
    reg, ble, _ = _registries()
    adapter = PetKitAdapter(registry=reg, ble_registry=ble)
    t4 = DeviceIdentity("petkit", "20")

    ok = CommandRequest(t4, "litter.clean", "cleaning_start")
    receipt = await adapter.execute(ok)
    assert receipt.request_id == ok.request_id  # the caller's id is kept
    assert receipt.state is CommandState.QUEUED and reg.get(20).command_queue
    assert reg.get(20).command_queue[0]["_expires_at"] > ok.issued_at  # actuator deadline

    for request, why in [
        (CommandRequest(t4, "litter.clean", "no_such_action"), "unknown action"),
        (CommandRequest(DeviceIdentity("petkit", "999"), "litter.clean", "cleaning_start"),
         "unknown device"),
        (CommandRequest(t4, "litter.clean", "cleaning_start", {"x": 1}), "arguments"),
        (CommandRequest(t4, "litter.clean", "cleaning_start", issued_at=1.0, expires_at=2.0),
         "expired"),
    ]:
        rejected = await adapter.execute(request)
        assert rejected.state is CommandState.REJECTED and why in rejected.detail
        assert COMMAND_LOG.get(request.request_id) is rejected
    assert len(reg.get(20).command_queue) == 1  # nothing else left


async def test_start_owns_broker_bridge_and_upstream_in_order():
    order = []

    class Broker:
        async def shutdown(self):
            order.append("broker.shutdown")

    async def fake_start_broker(**kw):
        order.append(f"broker:{kw['port']}")
        return Broker()

    class Bridge:
        def start(self, host, port):
            order.append(f"bridge.start:{port}")
            return "bridge-coro"

    class Upstream:
        def supervise(self):
            order.append("upstream.supervise")
            return "upstream-coro"

        async def stop(self):
            order.append("upstream.stop")

    spawned = []
    reg, ble, _ = _registries()
    adapter = PetKitAdapter(registry=reg, ble_registry=ble, bridge=Bridge(),
                            upstream=Upstream(), broker_options={"port": 1883},
                            spawn=lambda name, coro: spawned.append((name, coro)),
                            start_broker=fake_start_broker)
    host = AdapterHost([adapter])
    await host.start()
    await host.stop()
    assert order == ["broker:1883", "bridge.start:1883", "upstream.supervise",
                     "upstream.stop", "broker.shutdown"]
    assert [n for n, _ in spawned] == ["mqtt-bridge", "upstream-mqtt-supervisor"]


async def test_no_mqtt_starts_nothing():
    reg, ble, _ = _registries()
    adapter = PetKitAdapter(registry=reg, ble_registry=ble, broker_options=None)
    await adapter.start()
    await adapter.stop()
    assert adapter.broker is None


async def test_v2_views_are_read_only_and_versioned():
    from petkit_local.web.hub import EventHub
    from petkit_local.web.panel import create_panel_app

    reg, ble, _ = _registries()
    app = create_panel_app(reg, ble, EventHub(),
                           {"api_url": "http://x/6/", "mqtt_tls": True, "mqtt_tls_port": 443,
                            "capture": False, "capture_dir": "/nope"}, None)
    app["adapter_host"] = AdapterHost([PetKitAdapter(registry=reg, ble_registry=ble)])
    async with TestClient(TestServer(app)) as c:
        items = (await (await c.get("/api/v2/devices")).json())["items"]
        assert {i["id"] for i in items} == {"petkit:10", "petkit:20", "petkit:700"}
        one = await (await c.get("/api/v2/devices/petkit:700")).json()
        assert one["parent"] == "petkit:10" and one["online"] is None
        caps = (await (await c.get("/api/v2/devices/petkit:10/capabilities")).json())["items"]
        assert any(cap["id"] == "food.dispense" and cap["access"] == ["execute"] for cap in caps)
        assert (await c.get("/api/v2/devices/petkit:999")).status == 404
        assert (await c.get("/api/v2/commands/nope")).status == 404
        assert (await c.post("/api/v2/devices")).status == 405  # no mutation over v2


async def test_v2_without_adapters_is_unavailable_not_empty():
    from petkit_local.web.hub import EventHub
    from petkit_local.web.panel import create_panel_app

    reg, ble, _ = _registries()
    app = create_panel_app(reg, ble, EventHub(),
                           {"api_url": "http://x/6/", "mqtt_tls": True, "mqtt_tls_port": 443,
                            "capture": False, "capture_dir": "/nope"}, None)
    async with TestClient(TestServer(app)) as c:
        assert (await c.get("/api/v2/devices")).status == 503
