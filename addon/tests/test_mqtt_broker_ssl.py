"""The embedded broker's device-friendly TLS patch must survive amqtt releases.

amqtt moved `Broker._create_ssl_context` between a plain `(self, listener)`
method and a `@staticmethod(listener)` across versions (0.11.0, 0.11.4,
0.12.2). The SECLEVEL=0 patch installed by `start_broker` captures the
original once; capturing it from the CLASS only works while the method has
one particular shape, and on the other the TLS listener — with it the whole
app — fails to start with a TypeError. These tests pin the patched listener
to actually produce a context, on whatever amqtt is installed.
"""
from __future__ import annotations

import ssl

from amqtt.contexts import ListenerConfig

from petkit_local.mqtt.broker import ensure_self_signed, start_broker


async def _started_broker(tmp_path):
    """A broker with the TLS listener on, bound to ephemeral ports."""
    cert = tmp_path / "broker.crt"
    key = tmp_path / "broker.key"
    assert ensure_self_signed(str(cert), str(key))
    return await start_broker(
        port=0, tls=True, tls_port=0,
        certfile=str(cert), keyfile=str(key),
    )


async def test_tls_listener_starts(tmp_path):
    # Regression: on amqtt 0.12.2 the class-captured original raised
    # "missing 1 required positional argument: 'listener'" here, and the
    # broker — with it the whole app — refused to start whenever TLS was on.
    broker = await _started_broker(tmp_path)
    try:
        assert broker is not None
    finally:
        await broker.shutdown()


async def test_patched_context_is_device_friendly(tmp_path):
    broker = await _started_broker(tmp_path)
    try:
        cert = tmp_path / "broker.crt"
        key = tmp_path / "broker.key"
        ctx = broker._create_ssl_context(ListenerConfig(
            type="tcp", bind="0.0.0.0:0", ssl=True,
            certfile=str(cert), keyfile=str(key)))
        # The patch's signature: the original context, loosened for the
        # device's RSA-only mbedtls and pinned to TLS 1.2+.
        assert isinstance(ctx, ssl.SSLContext)
        assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2
    finally:
        await broker.shutdown()