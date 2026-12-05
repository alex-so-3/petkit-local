"""Optional authentication for the web panel (ADR-0011).

Off by default: with `panel_auth` unset or `off` this module installs nothing and the panel behaves
exactly as before. With `token` every panel route needs either

* `Authorization: Bearer <token>` (scripts, the planned MCP server), or
* a session cookie from `POST /api/login` (the browser), or
* being the Home Assistant Supervisor's Ingress proxy, when running as a verified add-on.

The switch and the token come from the add-on options, a CLI flag or the environment and never from
the panel: whoever reaches an open panel must not be able to turn protection off, and an operator
locked out of their own panel recovers from outside.

The device API, the bucket and the broker are separate listeners with their own authentication and
are not touched here.

Never logged, returned or placed in a URL: the token. A wrong, short or missing credential all
answer the same 401. Failed logins are throttled per client address.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from urllib.parse import urlparse

import aiohttp_jinja2
from aiohttp import web

log = logging.getLogger(__name__)

MIN_TOKEN_LENGTH = 24
SESSION_SECONDS = 7 * 24 * 3600
COOKIE_NAME = "localpaw_session"
#: Browsers will not add a custom header to a cross-site request without a CORS preflight, which
#: we never grant, so its presence proves the request came from our own page.
CSRF_HEADER = "X-LocalPaw-CSRF"
#: The Supervisor's address on the add-on network; Ingress requests arrive from it.
SUPERVISOR_ADDRESS = "172.30.32.2"
#: Reachable without credentials: the login page's assets, the login call and a health probe.
OPEN_PREFIXES = ("/static/", "/asset/")
OPEN_PATHS = {"/api/login", "/api/health"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
#: Failed-login throttle: this many failures inside the window blocks that address for the rest of it.
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 300


def auth_mode(value: object) -> str:
    """`off` only when explicitly off; any other value, including a typo, means protected.

    A typo that quietly switched protection off would be the worst outcome, so it fails closed
    (the panel then answers 503 until the setting is fixed).
    """
    return "off" if str(value or "").strip().lower() in ("", "off") else "token"


class PanelAuth:
    """Token, session and request checks for one panel application."""

    def __init__(self, token: str, *, supervised: bool = False,
                 trusted_remotes: tuple[str, ...] = (SUPERVISOR_ADDRESS,),
                 now=time.time) -> None:
        self._token = token or ""
        self._supervised = supervised
        self._trusted = set(trusted_remotes) if supervised else set()
        self._now = now
        # Rotating the token changes the key, which ends every session: that is the revoke-all.
        self._key = hashlib.sha256(b"localpaw-panel-session\0" + self._token.encode()).digest()
        self._failures: dict[str, list[float]] = {}

    @property
    def usable(self) -> bool:
        """False when the token is missing or too short: the panel then fails closed."""
        return len(self._token) >= MIN_TOKEN_LENGTH

    # -- credentials ------------------------------------------------------------------------
    def token_matches(self, presented: str) -> bool:
        return self.usable and hmac.compare_digest(
            presented.encode(), self._token.encode())

    def make_session(self) -> str:
        expires = str(int(self._now()) + SESSION_SECONDS)
        sig = hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()
        return f"{expires}.{sig}"

    def session_valid(self, value: str | None) -> bool:
        if not value or not self.usable or "." not in value:
            return False
        expires, _, sig = value.partition(".")
        good = hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig.encode(), good.encode()):
            return False
        try:
            return int(expires) > self._now()
        except ValueError:
            return False

    def bearer_valid(self, request: web.Request) -> bool:
        header = request.headers.get("Authorization", "")
        scheme, _, presented = header.partition(" ")
        return scheme.lower() == "bearer" and self.token_matches(presented.strip())

    def from_supervisor(self, request: web.Request) -> bool:
        return request.remote in self._trusted

    # -- throttle ---------------------------------------------------------------------------
    def blocked(self, remote: str | None) -> bool:
        stamps = [t for t in self._failures.get(remote or "", ())
                  if self._now() - t < FAILURE_WINDOW_SECONDS]
        self._failures[remote or ""] = stamps
        return len(stamps) >= MAX_FAILURES

    def record_failure(self, remote: str | None) -> None:
        self._failures.setdefault(remote or "", []).append(self._now())
        # A literal template: the presented value is never part of a log line.
        log.warning("panel login refused")

    def clear_failures(self, remote: str | None) -> None:
        self._failures.pop(remote or "", None)

    # -- CSRF -------------------------------------------------------------------------------
    @staticmethod
    def same_origin(request: web.Request) -> bool:
        origin = request.headers.get("Origin")
        if origin is None:
            return True
        return urlparse(origin).netloc == request.host


def _unauthorized() -> web.Response:
    return web.json_response({"error": "authentication required"}, status=401)


def make_middleware(auth: PanelAuth):
    """Build the aiohttp middleware enforcing `auth` on every panel request."""

    @web.middleware
    async def middleware(request: web.Request, handler):
        path = request.path
        if path in OPEN_PATHS or path.startswith(OPEN_PREFIXES):
            return await handler(request)
        if not auth.usable:
            return web.json_response(
                {"error": "panel authentication is on but no valid token is configured "
                          f"(at least {MIN_TOKEN_LENGTH} characters); fix the add-on options"},
                status=503)
        if auth.from_supervisor(request):
            return await handler(request)
        if auth.bearer_valid(request):
            return await handler(request)
        if auth.session_valid(request.cookies.get(COOKIE_NAME)):
            # Cookie-authenticated, so a forged cross-site request would carry it automatically.
            if request.method in UNSAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
                return web.json_response({"error": "missing CSRF header"}, status=403)
            if (request.method in UNSAFE_METHODS or path == "/api/ws") \
                    and not auth.same_origin(request):
                return web.json_response({"error": "cross-origin request refused"}, status=403)
            return await handler(request)
        if path == "/" and request.method == "GET":
            return await login_page(request)
        return _unauthorized()

    return middleware


async def login_page(request: web.Request) -> web.Response:
    """A minimal sign-in page; its script lives in static/js/login.js (no inline handlers)."""

    response = aiohttp_jinja2.render_template("login.html", request, {})
    response.headers["Cache-Control"] = "no-store"
    return response


def make_login_handler(auth: PanelAuth):
    async def handle_login(request: web.Request) -> web.Response:
        remote = request.remote
        if auth.blocked(remote):
            return web.json_response({"error": "too many attempts, try again later"}, status=429,
                                     headers={"Retry-After": str(FAILURE_WINDOW_SECONDS)})
        if request.headers.get(CSRF_HEADER) != "1" or not auth.same_origin(request):
            return web.json_response({"error": "refused"}, status=403)
        try:
            body = await request.json()
            presented = str(body.get("token", "")) if isinstance(body, dict) else ""
        except Exception:  # noqa: BLE001 - junk input is a failed login, never an error page
            presented = ""
        if not auth.token_matches(presented):
            auth.record_failure(remote)
            return _unauthorized()
        auth.clear_failures(remote)
        response = web.json_response({"ok": True})
        response.set_cookie(COOKIE_NAME, auth.make_session(), max_age=SESSION_SECONDS,
                            httponly=True, samesite="Strict", path="/",
                            secure=request.secure)
        return response
    return handle_login


async def handle_health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True})
