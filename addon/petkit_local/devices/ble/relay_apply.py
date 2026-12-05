"""Apply one relayed BLE frame to the accessory it came from, on either transport.

A parent that relays an accessory reports what the accessory said as
`{"payload": [{"cmd", "data"}], "device": {"type", "mac"}}`. Over MQTT that arrives as
`ble_response/post`; over HTTP the same object is the `content` of a `dev_event_report` whose
`event_type` is `53`. Confirmed on a D4 (2026-12-05): a CTW3 relayed through an HTTP-only ESP32
feeder reported battery, filter and pump runtime this way, and nothing read it because only the
MQTT path was wired to the decoder.

The accessory is identified by MAC, never by the relaying parent.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from petkit_local.devices.ble import parser_for
from petkit_local.devices.ble.registry import BLEDevice, BLERegistry
from petkit_local.utils.dicts import dig

log = logging.getLogger(__name__)


def normalize_content(content: Any) -> dict:
    """Return the relay content as a dict; anything undecodable becomes `{}`."""
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except (ValueError, TypeError):
            return {}
    return content if isinstance(content, dict) else {}


def apply_relayed_content(ble_registry: BLERegistry | None,
                          content: Any) -> tuple[BLEDevice | None, dict, dict]:
    """Decode one relayed frame set and merge it into its accessory's state.

    Returns:
        `(accessory, fragment, content)`: the accessory (None when the MAC matches nothing we
        know), whatever the type's parser could read (empty for a bare write acknowledgement or
        an unknown frame), and the normalised content for the caller's own logging.
    """
    content = normalize_content(content)
    if ble_registry is None:
        return None, {}, content
    mac = dig(content, "device", "mac", default="")
    ble_dev = ble_registry.get_by_mac(mac) if mac else None
    if ble_dev is None:
        log.debug("BLE response with no matching accessory (mac=%s)", mac)
        return None, {}, content
    parse = parser_for(ble_dev.ble_type)
    fragment = parse(content) if parse is not None else {}
    if fragment:
        for section, vals in fragment.items():
            ble_dev.state.setdefault(section, {}).update(vals)
        ble_dev.last_seen = time.time()
        ble_registry.mark_dirty()
    return ble_dev, fragment, content
