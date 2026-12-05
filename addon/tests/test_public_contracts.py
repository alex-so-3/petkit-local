"""The shapes documented in docs/CONTRACTS.md, pinned.

Adding a key is a compatible change and passes; removing or renaming one, or changing a value
vocabulary, fails here and means a new API version (see the versioning policy in the document).
"""
import re
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from petkit_local.core.adapters import AdapterHost
from petkit_local.core.capabilities import Access, Support
from petkit_local.core.commands import CommandState
from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.manufacturers.petkit.adapter import PetKitAdapter
from petkit_local.web.hub import EventHub
from petkit_local.web.panel import create_panel_app

DOC = Path(__file__).resolve().parents[2] / "docs" / "CONTRACTS.md"

DEVICE_KEYS = {"id", "manufacturer", "native_id", "model", "category", "name", "firmware",
               "hardware", "parent", "children", "channels", "online", "last_seen", "capabilities"}
CAPABILITY_KEYS = {"id", "access", "unit", "minimum", "maximum", "channel", "options", "support",
                   "evidence"}
RECEIPT_KEYS = {"request_id", "device", "state", "updated_at", "transport", "detail", "history"}


async def _client():
    reg = DeviceRegistry()
    reg.get_or_create(petkit_id=10, device_type="d4s", serial_number="F")
    ble = BLERegistry()
    ble.register(ble_type="w5", petkit_id=700, mac="AABBCCDDEEFF", link_with=10)
    app = create_panel_app(reg, ble, EventHub(),
                           {"api_url": "http://x/6/", "mqtt_tls": True, "mqtt_tls_port": 443,
                            "capture": False, "capture_dir": "/nope"}, None)
    app["adapter_host"] = AdapterHost([PetKitAdapter(registry=reg, ble_registry=ble)])
    return TestClient(TestServer(app))


async def test_v2_device_and_capability_shapes_are_pinned():
    async with await _client() as c:
        listing = await (await c.get("/api/v2/devices")).json()
        assert set(listing) == {"items"}
        for item in listing["items"]:
            assert DEVICE_KEYS <= set(item)
            assert item["id"] == f"{item['manufacturer']}:{item['native_id']}"
            for cap in item["capabilities"]:
                assert CAPABILITY_KEYS <= set(cap)
                assert set(cap["access"]) <= {str(a) for a in Access}
                assert cap["support"] in {str(s) for s in Support}
        one = await (await c.get(f"/api/v2/devices/{listing['items'][0]['id']}")).json()
        assert DEVICE_KEYS <= set(one)
        caps = await (await c.get(f"/api/v2/devices/{one['id']}/capabilities")).json()
        assert set(caps) == {"items"}


async def test_v2_errors_and_read_only_contract():
    async with await _client() as c:
        for url in ("/api/v2/devices/petkit:999", "/api/v2/commands/none"):
            r = await c.get(url)
            assert r.status == 404 and "error" in await r.json()
        for method in ("post", "put", "patch", "delete"):
            assert (await getattr(c, method)("/api/v2/devices")).status == 405


def test_the_command_receipt_shape_and_states_are_pinned():
    from petkit_local.core.commands import CommandReceipt, CommandRequest
    from petkit_local.core.identity import DeviceIdentity
    assert {str(s) for s in CommandState} == {
        "requested", "rejected", "queued", "sent", "acknowledged", "confirmed", "failed",
        "expired", "unknown"}
    request = CommandRequest(device=DeviceIdentity("petkit", "10"), capability="food.dispense",
                             action="execute")
    receipt = CommandReceipt.for_request(request)
    receipt.advance(CommandState.QUEUED, detail="waiting")
    as_dict = receipt.to_dict()
    assert set(as_dict) == RECEIPT_KEYS
    assert as_dict["device"] == "petkit:10" and as_dict["state"] == "queued"
    assert set(as_dict["history"][-1]) == {"state", "at", "detail"}


def test_the_document_names_every_pinned_key_and_state():
    text = DOC.read_text()
    for word in sorted(DEVICE_KEYS | CAPABILITY_KEYS | RECEIPT_KEYS):
        assert re.search(rf"`{re.escape(word)}`", text), f"CONTRACTS.md does not mention {word}"
    for state in CommandState:
        assert f"`{state}`" in text
    for access in Access:
        assert f"`{access}`" in text
    for support in Support:
        assert f"`{support}`" in text
