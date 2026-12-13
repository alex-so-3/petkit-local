"""Home Assistant's text entity holds 255 characters at most; a single-hopper
feeder's schedule is published there as ``HH:MM=portions`` instead of JSON."""
import json

import pytest

from petkit_local.devices.registry import DeviceRegistry
from petkit_local.devices.base import Refused
from petkit_local.ha.categories import get_entities_for_device
from petkit_local.ha.commands import handle_ha_command
from petkit_local.ha.publisher import _feed_schedule_text
from petkit_local.http.handlers.feed import compact_feed, parse_compact_feed


def _sched(meals, re_="1,2,3,4,5,6,7"):
    return {"v": 2, "schedule": [{"re": re_, "it": [
        {"id": f"n_{t}", "t": t, "a1": a, "a2": 0} for t, a in meals]}]}


def test_round_trip():
    text = compact_feed(_sched([(43200, 2), (18000, 1), (84600, 1)]))
    assert text == "05:00=1, 12:00=2, 23:30=1"
    back = parse_compact_feed(text)
    assert [(i["t"], i["a1"]) for i in back["schedule"][0]["it"]] == [(18000, 1), (43200, 2), (84600, 1)]
    assert json.loads(back["schedule"][0]["itemJsonString"]) == back["schedule"][0]["it"]


def test_twenty_meals_fit_in_255_characters():
    text = compact_feed(_sched([(h * 3600, 10) for h in range(20)]))
    assert len(text) <= 255
    # What it replaces: four meals stored the way the panel saves them (with
    # itemJsonString) already exceed the cap as JSON.
    four = parse_compact_feed("05:00=1, 12:00=1, 19:00=1, 23:30=1")
    assert len(json.dumps(four)) > 255


@pytest.mark.parametrize("text", ["", "   ", "25:00=1", "07:60", "07:00=0", "07:00=x", "seven"])
def test_malformed_is_refused(text):
    assert parse_compact_feed(text) is None


def test_bare_time_is_one_portion_and_none_clears():
    assert parse_compact_feed("7:30")["schedule"][0]["it"][0]["a1"] == 1
    assert parse_compact_feed("none")["schedule"][0]["it"] == []
    assert compact_feed(parse_compact_feed("none")) == "none"


def test_weekday_groups_fall_back_to_json():
    assert compact_feed(_sched([(18000, 1)], re_="1,2,3,4,5")) is None


def _device(device_type, feed):
    d = DeviceRegistry().get_or_create(petkit_id=1, device_type=device_type, serial_number="SN1")
    d.config["feed_schedule"] = feed
    return d


def test_published_value_is_compact_only_for_single_hopper_feeders():
    feed = _sched([(18000, 1)])
    assert _feed_schedule_text(_device("d4", feed)) == "05:00=1"
    assert json.loads(_feed_schedule_text(_device("d4sh", feed))) == feed


def _text_entity(device):
    return next(e for e in get_entities_for_device(device) if e.key == "feeding_schedule")


def test_ha_save_in_compact_form_stores_the_schedule():
    d = _device("d4", {})
    handle_ha_command(d, _text_entity(d), "06:00=1, 18:00=2")
    assert [(i["t"], i["a1"]) for i in d.config["feed_schedule"]["schedule"][0]["it"]] == [(21600, 1), (64800, 2)]


def test_ha_blank_save_is_refused_and_keeps_the_schedule():
    feed = _sched([(18000, 1)])
    d = _device("d4", feed)
    with pytest.raises(Refused):
        handle_ha_command(d, _text_entity(d), "")
    assert d.config["feed_schedule"] == feed


def test_ha_json_save_still_works():
    d = _device("d4", {})
    handle_ha_command(d, _text_entity(d), json.dumps(_sched([(18000, 3)])))
    assert d.config["feed_schedule"]["schedule"][0]["it"][0]["a1"] == 3
