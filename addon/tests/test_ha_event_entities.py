"""HA `event` entities: discovery shape, options coverage and payload hygiene.

Regression tests for three faults seen on a live T5/D4SH/W7H install:
HA rejected every event ("No valid JSON event payload") because discovery
carried a value_template that rendered a bare name; `spray_over` and other
catalogued codes were missing from the hand-written options; and the raw MQTT
envelope (`XDevice`, the signed request credential) reached HA as attributes.
"""
import json
import tempfile
from pathlib import Path

import pytest

from petkit_local.ai.pets import PetRegistry
from petkit_local.devices.base import Device
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.events import codes
from petkit_local.events.normalize import entity_for_event
from petkit_local.events.store import EventStore
from petkit_local.ha.categories import get_entities_for_device
from petkit_local.ha.discovery import build_discovery_payload
from petkit_local.ha.publisher import HAPublisher
from petkit_local.mqtt.bridge import MQTTBridge
from petkit_local.web.hub import EventHub
from tests._fakes import FakeMqttClient
from tests.test_bridge_events import FakePublisher

EVENT_DEVICES = ["t3", "t4", "t5", "t6", "t7", "d4h", "d4sh", "w7h"]


def _event_entities(device_type):
    d = Device(device_type=device_type, petkit_id=1, serial_number="SN")
    return {e.key: e for e in get_entities_for_device(d) if e.component == "event"}


@pytest.mark.parametrize("dt", EVENT_DEVICES)
def test_event_discovery_has_no_value_template(dt):
    for e in _event_entities(dt).values():
        p = build_discovery_payload(entity=e, device_id=1, device_type=dt,
                                    device_name="dev", serial_number="SN",
                                    state_topic="petkit-local/1/state")
        # HA's MQTT event platform needs the template to render a JSON object;
        # without one the published `{"event_type": ...}` doc is used as is.
        assert "value_template" not in p
        assert p["state_topic"] == f"petkit-local/1/event/{e.unique_id_suffix}"
        assert p["event_types"] == e.options


@pytest.mark.parametrize("dt", EVENT_DEVICES)
def test_every_event_the_device_emits_is_an_accepted_option(dt):
    entities = _event_entities(dt)
    for name, code in codes.MQTT_EVENT_TOPICS.items():
        if dt not in code.families:
            continue
        suffix = entity_for_event(name, dt)
        if suffix is None or suffix not in entities:
            continue
        assert name in entities[suffix].options, f"{dt}: {name} rejected by {suffix}"


def test_t5_cleaning_event_accepts_spray_over():
    assert "spray_over" in _event_entities("t5")["cleaning_event"].options


async def test_publish_event_keeps_event_type_over_attributes():
    reg = DeviceRegistry()
    dev = reg.get_or_create(petkit_id=1, device_type="t5", serial_number="SN")
    pub = HAPublisher(reg, {})
    pub._client = FakeMqttClient()
    pub._connected = True
    await pub.publish_event(dev, "toilet_event", "pet_out",
                            {"event_type": "bogus", "pet_weight": 4200})
    topic, payload, kw = pub._client.published[-1]
    assert topic == "petkit-local/1/event/toilet_event"
    assert json.loads(payload) == {"event_type": "pet_out", "pet_weight": 4200}
    assert kw.get("retain") is False


async def test_bridge_event_attributes_exclude_transport_envelope():
    with tempfile.TemporaryDirectory() as tmp:
        reg = DeviceRegistry()
        dev = reg.get_or_create(petkit_id=10, device_type="t5", serial_number="SN")
        pub = FakePublisher()
        store = EventStore(Path(tmp) / "petkit.db")
        bridge = MQTTBridge(reg, pub, event_store=store, hub=EventHub(),
                            pet_registry=PetRegistry(store, str(Path(tmp) / "faces")))
        await bridge._handle_event(dev, "pet_out", {"params": {
            "XDevice": "id=10&nonce=x&sign=secret",
            "event_id": "10_1",
            "timestamp": 1797769057,
            "state": json.dumps({"sandPercent": 40}),
            "content": json.dumps({"pet_weight": 4200}),
        }})
        (_, suffix, event_type, attrs), = pub.events
        assert (suffix, event_type) == ("toilet_event", "pet_out")
        assert attrs == {"pet_weight": 4200, "event_id": "10_1", "timestamp": 1797769057}
