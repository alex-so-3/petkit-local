"""Render every HA discovery config this add-on publishes, deterministically.

Shared by `tests/test_ha_contract.py` and the one-off regeneration command in
its docstring. The version string is normalised so a release bump does not
churn the snapshot; everything else is compared byte for byte.
"""
import asyncio
import hashlib
import json

from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.ha.publisher import HAPublisher
from petkit_local.utils.const import (
    DEVICE_TYPES_FEEDER, DEVICE_TYPES_LITTER, DEVICE_TYPES_PURIFIER,
    DEVICE_TYPES_WATER_FOUNTAIN, VERSION,
)
from tests._fakes import FakeMqttClient

BLE_TYPES = ("w5", "ctw3", "k3")


async def render() -> dict[str, object]:
    reg = DeviceRegistry()
    ble = BLERegistry()
    wifi = sorted((DEVICE_TYPES_LITTER | DEVICE_TYPES_FEEDER | DEVICE_TYPES_WATER_FOUNTAIN
                   | DEVICE_TYPES_PURIFIER) - set(BLE_TYPES) - {"w4", "ctw2", "k2"})
    for i, device_type in enumerate(wifi, start=1):
        reg.get_or_create(petkit_id=i, device_type=device_type, serial_number=f"SN{i}")
    for j, ble_type in enumerate(BLE_TYPES, start=500):
        ble.register(ble_type=ble_type, petkit_id=j, mac=f"AABBCCDDEE{j % 100:02d}",
                     link_with=1)
    pub = HAPublisher(reg, {}, ble_registry=ble)
    pub._client = FakeMqttClient()
    pub._connected = True
    for device in reg.all():
        await pub.publish_discovery(device)
    for accessory in ble.all():
        await pub.publish_ble_discovery(accessory)
    out: dict[str, object] = {}
    for topic, payload, _ in pub._client.published:
        if not topic.endswith("/config"):
            continue
        text = payload if isinstance(payload, str) else payload.decode()
        out[topic] = json.loads(text.replace(VERSION, "<version>")) if text else ""
    return dict(sorted(out.items()))


def digests(rendered: dict[str, object]) -> dict[str, str]:
    """Topic -> SHA-256 of its canonical JSON payload ("" for a cleared one)."""
    return {topic: ("" if payload == "" else hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
        for topic, payload in rendered.items()}


if __name__ == "__main__":
    # python -m tests._ha_golden > tests/fixtures/ha_discovery_golden.json
    print(json.dumps(digests(asyncio.run(render())), indent=0, sort_keys=True))
