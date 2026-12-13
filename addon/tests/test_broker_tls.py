"""The device-friendly TLS override must survive amqtt's API changes.

amqtt 0.12.2 turned `Broker._create_ssl_context` from a staticmethod into an
instance method; the old override called it with `listener` alone and the
broker died at startup with a TypeError whenever the TLS listener was on.
"""
import socket
import ssl

from amqtt.broker import Broker, BrokerConfig
from amqtt.contexts import ListenerConfig

from petkit_local.mqtt.broker import (
    _install_device_friendly_tls, ensure_self_signed, start_broker,
)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tls_listener(tmp_path) -> ListenerConfig:
    cert, key = str(tmp_path / "b.crt"), str(tmp_path / "b.key")
    assert ensure_self_signed(cert, key)
    return ListenerConfig(type="tcp", bind=f"127.0.0.1:{_free_port()}",
                          ssl=True, certfile=cert, keyfile=key)


async def test_override_builds_a_device_friendly_context(tmp_path):
    listener = _tls_listener(tmp_path)
    broker = Broker(BrokerConfig(listeners={"default": listener}))
    _install_device_friendly_tls(broker)

    ctx = broker._create_ssl_context(listener)

    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2
    # SECLEVEL=0 is what re-admits the plain-RSA suites the device offers.
    assert any(c["kea"] == "kx-rsa" for c in ctx.get_ciphers())


async def test_broker_starts_with_tls_listener(tmp_path):
    cert, key = str(tmp_path / "b.crt"), str(tmp_path / "b.key")
    broker = await start_broker(port=_free_port(), tls=True, tls_port=_free_port(),
                                certfile=cert, keyfile=key)
    try:
        assert "tls" in broker.config.listeners
    finally:
        await broker.shutdown()
