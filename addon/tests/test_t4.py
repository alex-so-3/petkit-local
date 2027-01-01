"""Synthetic T4 snapshots, with no device identifiers from the field."""
import pytest

from petkit_local.devices.base import Device
from petkit_local.devices.state_parsers import normalize_property_params, parse_state_report
from petkit_local.ha.categories import get_entities_for_device
from petkit_local.ha.commands import handle_ha_command
from petkit_local.ha.discovery import build_discovery_payload


@pytest.mark.parametrize("parse", [normalize_property_params, parse_state_report])
def test_t4_light_and_accessory(parse):
    snapshot = {"litter": {}, "light_state": {"work_process": 1},
                "k3Id": 1, "battery": 90, "liquid": 0}
    fields = parse("t4", snapshot)
    assert fields["lightOn"] == 1
    assert fields["k3Battery"] == 90 and fields["k3Liquid"] == 0
    assert parse("t4", {"litter": {}})["lightOn"] == 0
    assert "lightOn" not in parse("t4", {"wifi": {}})
    assert "k3Battery" not in parse("t4", {"battery": 90})
    assert "k3Liquid" not in parse("t4", {"k3Id": 1, "liquid": -1})
    assert "k3Battery" not in parse("t3", snapshot)
    assert "rssi" not in parse("t4", {"wifi": {}})


def test_t4_illuminator_is_not_display():
    dev = Device(device_type="t4", petkit_id=42, serial_number="TEST")
    lamp = next(e for e in get_entities_for_device(dev) if e.key == "illuminator")
    assert lamp.is_settable
    cfg = build_discovery_payload(lamp, device_id=42, device_type="t4",
                                  device_name="Box", serial_number="TEST", state_topic="test")
    assert "lightOn" in cfg["state_value_template"]
    assert "value_template" not in cfg
    assert cfg["command_topic"].endswith("/cmd/illuminator")
    for payload, method in (("ON", "start"), ("OFF", "end")):
        suffix, envelope = handle_ha_command(dev, lamp, payload)
        assert suffix == method
        assert envelope["params"] == {method + "_action": 7}
    assert handle_ha_command(dev, lamp, "bad") is None


@pytest.mark.asyncio
async def test_first_heartbeat_announces_availability(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from petkit_local.http.handlers import heartbeat

    device = Device(device_type="t4", petkit_id=42, serial_number="TEST")
    seen = AsyncMock()
    request = MagicMock(app={"on_device_seen": seen}, query={})
    monkeypatch.setattr(heartbeat, "request_device", lambda req: device)
    await heartbeat.handle_heartbeat(request)
    await heartbeat.handle_heartbeat(request)
    assert device.online
    seen.assert_awaited_once_with(device)
