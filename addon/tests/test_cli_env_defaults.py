"""The standalone command line reads PETKIT_* environment variables as defaults.

Precedence under test everywhere: explicit flag > environment > built-in
default. The add-on path (`--ha-addon`) must stay untouched by all of it — the
Supervisor's options file is the only source of truth there.
"""
from __future__ import annotations

import os

import pytest

from petkit_local.main.cli import build_config, parse_args


@pytest.fixture(autouse=True)
def _hermetic_env(monkeypatch):
    """A PETKIT_* variable in the developer's shell must never leak into a test."""
    for name in [n for n in os.environ if n.startswith("PETKIT_")]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)


def test_env_default_api_url(monkeypatch):
    monkeypatch.setenv("PETKIT_API_URL", "http://192.168.1.200/6/")
    assert parse_args([]).api_url == "http://192.168.1.200/6/"


def test_explicit_flag_beats_env(monkeypatch):
    monkeypatch.setenv("PETKIT_API_URL", "http://from-env/6/")
    args = parse_args(["--api-url", "http://from-flag/6/"])
    assert args.api_url == "http://from-flag/6/"


def test_empty_env_counts_as_unset(monkeypatch):
    # Compose passes through variables the operator left blank; an empty
    # string is the absence of a setting, not one.
    monkeypatch.setenv("PETKIT_API_URL", "")
    assert parse_args([]).api_url is None


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "Yes", "on"])
def test_flag_env_truthy(monkeypatch, raw):
    monkeypatch.setenv("PETKIT_NO_HA", raw)
    assert parse_args([]).no_ha is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", "", "maybe"])
def test_flag_env_falsy(monkeypatch, raw):
    # "0"/"false" must not read as true — every non-empty string is truthy
    # to Python, which is why the value is parsed instead of used directly.
    monkeypatch.setenv("PETKIT_NO_HA", raw)
    assert parse_args([]).no_ha is False


def test_flag_env_unset_is_false(monkeypatch):
    monkeypatch.delenv("PETKIT_NO_HA", raising=False)
    assert parse_args([]).no_ha is False


def test_mqtt_tls_and_debug_env(monkeypatch):
    monkeypatch.setenv("PETKIT_MQTT_TLS", "1")
    monkeypatch.setenv("PETKIT_DEBUG", "true")
    args = parse_args([])
    assert args.mqtt_tls is True
    assert args.debug is True


def test_int_env_converted(monkeypatch):
    # argparse applies type=int to string defaults, so an env port arrives a
    # real int — and garbage dies with a proper CLI error, not a traceback.
    monkeypatch.setenv("PETKIT_MQTT_TLS_PORT", "8443")
    monkeypatch.setenv("PETKIT_HA_MQTT_PORT", "1884")
    args = parse_args([])
    assert args.mqtt_tls_port == 8443
    assert args.ha_mqtt_port == 1884


def test_invalid_int_env_exits(monkeypatch):
    monkeypatch.setenv("PETKIT_MQTT_TLS_PORT", "not-a-port")
    with pytest.raises(SystemExit):
        parse_args([])


def test_ha_mqtt_env(monkeypatch):
    monkeypatch.setenv("PETKIT_HA_MQTT_HOST", "192.168.1.10")
    monkeypatch.setenv("PETKIT_HA_MQTT_USER", "petkit")
    args = parse_args([])
    assert args.ha_mqtt_host == "192.168.1.10"
    assert args.ha_mqtt_user == "petkit"


def test_bucket_endpoint_env(monkeypatch):
    monkeypatch.setenv("PETKIT_BUCKET_ENDPOINT", "https://uploads.example:9000")
    assert parse_args([]).bucket_endpoint == "https://uploads.example:9000"


def test_env_reaches_config(monkeypatch, tmp_path):
    # The point of the whole feature: env values land in the Config the
    # process runs with, on the standalone path.
    monkeypatch.setenv("PETKIT_API_URL", "http://192.168.1.200/6/")
    monkeypatch.setenv("PETKIT_MQTT_TLS", "1")
    monkeypatch.setenv("PETKIT_DEBUG", "1")
    args = parse_args(["--config", str(tmp_path / "absent.json"),
                       "--data-dir", str(tmp_path)])
    config = build_config(args)
    assert config.api_url == "http://192.168.1.200/6/"
    assert config.mqtt_tls is True
    assert config.log_level == "DEBUG"


def test_ha_addon_mode_ignores_env(monkeypatch):
    # --ha-addon reads the Supervisor's options file; env defaults must not
    # leak into that path. from_ha_addon never raises on a bare test box:
    # no options file, no SUPERVISOR_TOKEN, everything degrades to defaults.
    monkeypatch.setenv("PETKIT_API_URL", "http://from-env/6/")
    monkeypatch.setenv("PETKIT_MQTT_TLS", "1")
    config = build_config(parse_args(["--ha-addon"]))
    assert config.api_url != "http://from-env/6/"