"""The feeder's schedule `text` entity must fit HA's 255-character cap."""
import json
import time

from petkit_local.devices.base import Device
from petkit_local.ha.categories import get_entities_for_device
from petkit_local.ha.commands import handle_ha_command
from petkit_local.ha.publisher import _feed_schedule_text

#: Verbatim shape from a live D4SH (three daily meals), 394 characters as stored.
LIVE_D4SH = {
    "schedule": [{
        "re": "1,2,3,4,5,6,7",
        "it": [{"id": "n_28800", "t": 25200, "a1": 2, "a2": 2},
               {"id": "n_43200", "t": 43200, "a1": 2, "a2": 2},
               {"id": "n_64800", "t": 64800, "a1": 2, "a2": 2}],
        "itemJsonString": "[{\"a1\":2,\"a2\":2,\"id\":\"n_28800\",\"t\":25200},"
                          "{\"a1\":2,\"a2\":2,\"id\":\"n_43200\",\"t\":43200},"
                          "{\"a1\":2,\"a2\":2,\"id\":\"n_64800\",\"t\":64800}]",
    }],
    "v": 2,
    # A one-off feed far enough ahead that pruning of expired ones keeps it.
    "deferred": [{"id": "d_1", "fire_at": time.time() + 30 * 86400, "a1": 1, "a2": 0}],
}


def test_live_schedule_fits_under_ha_text_cap():
    assert len(json.dumps(LIVE_D4SH)) > 255
    text = _feed_schedule_text(LIVE_D4SH)
    assert len(text) <= 255
    assert json.loads(text) == {"schedule": [{"re": LIVE_D4SH["schedule"][0]["re"],
                                              "it": LIVE_D4SH["schedule"][0]["it"]}]}


def test_saving_the_compact_view_keeps_what_it_does_not_show():
    dev = Device(device_type="d4sh", petkit_id=1, serial_number="SN")
    dev.config["feed_schedule"] = json.loads(json.dumps(LIVE_D4SH))
    entity = next(e for e in get_entities_for_device(dev)
                  if e.component == "text" and e.value_path == "feed_schedule")
    edited = json.loads(_feed_schedule_text(LIVE_D4SH))
    edited["schedule"][0]["it"][0]["a1"] = 3
    handle_ha_command(dev, entity, json.dumps(edited))
    stored = dev.config["feed_schedule"]
    assert stored["deferred"] == LIVE_D4SH["deferred"]
    assert stored["schedule"][0]["it"][0]["a1"] == 3
    assert stored["v"] == 2
