"""Every add-on option has a label, so the Configuration tab never shows a bare key."""
from pathlib import Path

import yaml

ADDON = Path(__file__).resolve().parents[1]


def test_every_option_has_a_name_and_description_and_nothing_extra():
    config = yaml.safe_load((ADDON / "config.yaml").read_text())
    labels = yaml.safe_load((ADDON / "translations" / "en.yaml").read_text())["configuration"]
    assert set(labels) == set(config["options"]), "translations and options differ"
    for key, text in labels.items():
        assert text["name"].strip() and text["description"].strip(), key


def test_the_aliyun_host_option_says_it_needs_dns_and_proxy_mode_off():
    labels = yaml.safe_load((ADDON / "translations" / "en.yaml").read_text())["configuration"]
    text = labels["esp32_aliyun_mqtt_host"]["description"].lower()
    assert "dns" in text and "proxy mode" in text
