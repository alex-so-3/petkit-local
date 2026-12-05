"""Optional panel authentication (ADR-0011): off changes nothing, token protects every route."""
import logging

import pytest
from aiohttp.test_utils import TestClient, TestServer

from petkit_local.config import PANEL_LIVE_KEYS, Config
from petkit_local.devices.ble import BLERegistry
from petkit_local.devices.registry import DeviceRegistry
from petkit_local.web.auth import (
    CSRF_HEADER, MAX_FAILURES, OPEN_PATHS, OPEN_PREFIXES, PanelAuth, auth_mode,
)
from petkit_local.web.hub import EventHub
from petkit_local.web.panel import create_panel_app

TOKEN = "t" * 32
CFG = {"api_url": "http://x/6/", "mqtt_tls": True, "mqtt_tls_port": 443,
       "capture": False, "capture_dir": "/nope"}


def _app(auth=None):
    return create_panel_app(DeviceRegistry(), BLERegistry(), EventHub(), dict(CFG), None,
                            auth=auth)


async def _client(auth=None):
    c = TestClient(TestServer(_app(auth)))
    await c.start_server()
    return c


def _concrete(resource) -> str:
    return resource.canonical.replace("{path:.*}", "x").replace("{", "").replace("}", "")


def _routes(app):
    for resource in app.router.resources():
        path = _concrete(resource)
        for route in resource:
            if route.method not in ("HEAD", "*"):
                yield route.method, path


# --- off is exactly as before -------------------------------------------------------------

async def test_with_auth_off_the_panel_is_open():
    c = await _client(None)
    try:
        assert (await c.get("/api/devices")).status == 200
    finally:
        await c.close()


@pytest.mark.parametrize("value, mode", [(None, "off"), ("", "off"), ("off", "off"),
                                         (" OFF ", "off"), ("token", "token"), ("Token", "token"),
                                         ("tokn", "token"), ("on", "token")])
def test_only_an_explicit_off_means_off(value, mode):
    """A typo must never switch protection off."""
    assert auth_mode(value) == mode


def test_the_switch_and_token_are_not_panel_writable():
    assert "panel_auth" not in PANEL_LIVE_KEYS and "panel_token" not in PANEL_LIVE_KEYS
    assert Config().panel_auth == "off" and Config().panel_token == ""


# --- every route is protected -------------------------------------------------------------

async def test_every_route_answers_401_without_credentials():
    auth = PanelAuth(TOKEN)
    c = await _client(auth)
    checked = 0
    try:
        for method, path in _routes(c.server.app):
            if path in OPEN_PATHS or path.startswith(OPEN_PREFIXES):
                continue
            r = await c.request(method, path)
            if path == "/" and method == "GET":
                assert r.status == 200 and "Sign in" in await r.text()   # the sign-in page
                continue
            assert r.status == 401, f"{method} {path} answered {r.status} without credentials"
            checked += 1
        assert checked > 50     # the router was really enumerated
    finally:
        await c.close()


async def test_a_bearer_token_is_accepted_and_a_wrong_one_is_not():
    c = await _client(PanelAuth(TOKEN))
    try:
        ok = await c.get("/api/devices", headers={"Authorization": f"Bearer {TOKEN}"})
        assert ok.status == 200
        for bad in (f"Bearer {TOKEN}x", "Bearer short", "Bearer ", TOKEN, "Basic abc"):
            r = await c.get("/api/devices", headers={"Authorization": bad})
            assert r.status == 401
    finally:
        await c.close()


async def test_a_bearer_write_needs_no_csrf_header():
    c = await _client(PanelAuth(TOKEN))
    try:
        r = await c.post("/api/devices/1/command", json={},
                         headers={"Authorization": f"Bearer {TOKEN}"})
        assert r.status != 401 and r.status != 403
    finally:
        await c.close()


# --- browser session ----------------------------------------------------------------------

async def _login(c, token=TOKEN, headers=None):
    return await c.post("/api/login", json={"token": token},
                        headers={CSRF_HEADER: "1", **(headers or {})})


async def test_login_sets_an_httponly_strict_cookie_and_it_authenticates():
    c = await _client(PanelAuth(TOKEN))
    try:
        r = await _login(c)
        assert r.status == 200
        cookie = r.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        assert TOKEN not in cookie                       # a signed session, not the token
        assert (await c.get("/api/devices")).status == 200
    finally:
        await c.close()


async def test_a_cookie_write_needs_the_csrf_header_and_a_same_origin():
    c = await _client(PanelAuth(TOKEN))
    try:
        await _login(c)
        no_header = await c.post("/api/devices/1/command", json={})
        assert no_header.status == 403
        foreign = await c.post("/api/devices/1/command", json={},
                               headers={CSRF_HEADER: "1", "Origin": "http://evil.example"})
        assert foreign.status == 403
        ok = await c.post("/api/devices/1/command", json={}, headers={CSRF_HEADER: "1"})
        assert ok.status not in (401, 403)
    finally:
        await c.close()


async def test_the_websocket_refuses_a_foreign_origin_and_no_credentials():
    c = await _client(PanelAuth(TOKEN))
    try:
        assert (await c.get("/api/ws")).status == 401
        await _login(c)
        r = await c.get("/api/ws", headers={"Origin": "http://evil.example"})
        assert r.status == 403
    finally:
        await c.close()


def test_a_session_expires_and_a_token_change_revokes_it():
    clock = [1000.0]
    a = PanelAuth(TOKEN, now=lambda: clock[0])
    s = a.make_session()
    assert a.session_valid(s)
    clock[0] += 7 * 24 * 3600 + 1
    assert not a.session_valid(s)
    clock[0] = 1000.0
    assert not PanelAuth("u" * 32, now=lambda: clock[0]).session_valid(s)
    assert not a.session_valid("garbage") and not a.session_valid(None)
    assert not a.session_valid(s[:-1] + ("0" if s[-1] != "0" else "1"))


async def test_failed_logins_are_throttled_and_never_log_the_value(caplog):
    c = await _client(PanelAuth(TOKEN))
    try:
        with caplog.at_level(logging.DEBUG):
            for _ in range(MAX_FAILURES):
                assert (await _login(c, "wrong-" + "z" * 30)).status == 401
            blocked = await _login(c, TOKEN)            # even the right one, once blocked
        assert blocked.status == 429 and "Retry-After" in blocked.headers
        assert "wrong-" not in caplog.text and TOKEN not in caplog.text
    finally:
        await c.close()


async def test_login_without_the_csrf_header_is_refused():
    c = await _client(PanelAuth(TOKEN))
    try:
        r = await c.post("/api/login", json={"token": TOKEN})
        assert r.status == 403
    finally:
        await c.close()


# --- misconfiguration fails closed, for the panel only -----------------------------------

@pytest.mark.parametrize("token", ["", "short", "x" * 23])
async def test_a_missing_or_short_token_answers_503_everywhere(token):
    c = await _client(PanelAuth(token))
    try:
        assert (await c.get("/api/devices")).status == 503
        assert (await c.get("/")).status == 503
        assert (await c.get("/api/devices",
                            headers={"Authorization": f"Bearer {token}"})).status == 503
        assert (await _login(c, token)).status == 401
        assert (await c.get("/api/health")).status == 200
    finally:
        await c.close()


# --- Ingress ------------------------------------------------------------------------------

@pytest.mark.parametrize("supervised, trusted, expect", [
    (True, ("127.0.0.1",), 200),    # the caller IS the Supervisor
    (True, ("10.0.0.9",), 401),     # another address is not
    (False, ("127.0.0.1",), 401),   # outside a verified add-on nothing is trusted
])
async def test_the_supervisor_is_trusted_only_when_supervised(supervised, trusted, expect):
    """The test server connects from loopback, which stands in for the Supervisor's address."""
    c = await _client(PanelAuth(TOKEN, supervised=supervised, trusted_remotes=trusted))
    try:
        assert (await c.get("/api/devices")).status == expect
    finally:
        await c.close()
