"""The D4's signup reply must carry the settings block the real cloud sends.

Captured 2026-12-13 (firmware 1.267): `settings` has exactly seven keys and
`factor` is what the firmware divides a scheduled meal's `a` by. Without the
block scheduled meals never dispensed; with only part of it (no `lightRange`,
no `feedSound`) the feeder reboot-looped at signup every ~2 minutes.
"""
from petkit_local.devices import payloads
from petkit_local.devices.registry import DeviceRegistry

CLOUD_SETTINGS = {"foodWarn": 0, "foodWarnRange": [480, 1200], "manualLock": 0,
                  "lightMode": 1, "lightRange": [0, 1440], "factor": 10, "feedSound": 0}


def _device(device_type, settings=None):
    reg = DeviceRegistry()
    d = reg.get_or_create(petkit_id=1, device_type=device_type, serial_number="SN1")
    if settings is not None:
        d.config["settings"] = settings
    return d


def test_d4_signup_has_the_cloud_settings_block():
    s = payloads.to_signup(_device("d4"))["result"]["settings"]
    assert set(s) == set(CLOUD_SETTINGS)
    assert s["factor"] == 10
    assert s["lightRange"] == [0, 1440] and s["feedSound"] == 0


def test_d4_signup_keeps_stored_values_but_never_adds_or_drops_keys():
    d = _device("d4", {"manualLock": 1, "lightMode": "x", "surplusControl": 0, "numLimit": 5})
    s = payloads.to_signup(d)["result"]["settings"]
    assert set(s) == set(CLOUD_SETTINGS)
    assert s["manualLock"] == 1          # stored, same type: kept
    assert s["lightMode"] == 1           # stored with the wrong type: cloud default
    assert s["factor"] == 10


def test_other_models_signup_is_unchanged():
    for t in ("d4sh", "d4h", "t5"):
        assert "settings" not in payloads.to_signup(_device(t))["result"]
