# ADR-0011: Optional panel authentication

Status: **proposed** (2026-12-04). Implementation is Phase 3 item 3.3. Evidence: [SECURITY_REVIEW.md](../SECURITY_REVIEW.md).

## Context

The web panel and its JSON API (device settings, commands, history, captures, recordings, patchers,
pets) have no authentication. Under the add-on, Home Assistant Ingress authenticates the user, but the
panel does not check that a request came from the Supervisor. In the standalone compose file the
panel is published to the whole LAN by default. The device API, the bucket and the device-facing broker
are unauthenticated by necessity, because the firmware offers no credential, and they are out of scope
here.

## Problem

An operator who does not run Home Assistant, or who maps the panel port, has no way to require a login,
and a compromised or curious host on the LAN can drive every device. Any fix must not change device
communication, must not lock an operator out of their own installation, and must leave existing
installs working unchanged until they opt in.

## Considered alternatives

| Option | Why not (or why) |
|---|---|
| Do nothing; rely on network controls | The status quo. Leaves the default standalone setup open, and makes the safe setup depend on documentation being read. |
| HTTP Basic auth | Credentials on every request, no logout, awkward with the panel's WebSocket and fetch calls, and no CSRF story for browsers that cache credentials. |
| Mutual TLS | Strong, but unworkable for most operators and for Web Bluetooth provisioning, which needs an ordinary browser session. |
| OIDC or an external identity provider | A heavy dependency and a network requirement for a local-first project. |
| Rely only on Home Assistant | Excludes standalone and HA Container/Core users, which are first-class here. |
| **Optional bearer token, plus a session cookie for browsers** | Small, local, works in a browser and for scripts and the planned MCP server, and can be off by default. **Chosen.** |

## Decision

1. **A new setting, `panel_auth`, with values `off` (default) and `token`.** It is set through the
   add-on option, a CLI flag or an environment variable, **never from the panel itself**. An attacker who
   reaches an open panel must not be able to switch protection off, and a locked-out operator must be able
   to recover from outside. This is the same reasoning that keeps proxy mode and capture panel-only,
   applied the other way.
2. **The token comes from the operator**: `panel_token`, at least 24 characters. It is compared with
   `hmac.compare_digest`. It is never logged, never returned by any API and never placed in a URL.
3. **API clients** send `Authorization: Bearer <token>`. **Browsers** log in once at a login page and
   receive an `HttpOnly`, `SameSite=Strict` cookie holding a signed, expiring session value, not the
   token. The cookie is `Secure` when the request arrived over HTTPS.
4. **CSRF:** every state-changing request (`POST`, `PUT`, `PATCH`, `DELETE`) authenticated by cookie
   must carry a custom header the browser will not add cross-site and pass an `Origin` check. Bearer
   requests are not cookie-authenticated and are exempt. The WebSocket upgrade is checked the same way.
5. **Fail closed for the panel only.** If `panel_auth` is `token` and the token is missing or short, the
   panel answers 503 with a clear message and **the device API, bucket and broker keep running**.
6. **Rate limiting** of failed logins per client address, with a growing delay, and **auth failures
   recorded** in the persistent diagnostics as literal templates, never with the presented value.
7. **Home Assistant Ingress.** Under the add-on, requests from the Supervisor's address are trusted as
   already authenticated, **only when the process runs in verified add-on mode** (the Supervisor
   environment is present). Any other caller, including another add-on that reaches the port, must present
   the token when `panel_auth` is `token`. Whether to also refuse non-Supervisor callers when
   `panel_auth` is `off` is a separate decision (below).
8. **Scope:** everything the panel application serves except the login page, its static assets and a
   minimal health response. The device API, bucket and broker are separate listeners with
   protocol-specific authentication and are untouched.

## Rationale

It adds the missing control without a new dependency or a cloud, keeps the default behaviour identical,
and gives scripts and the future MCP server a credential. Keeping the switch outside the panel keeps the
protection meaningful. Failing closed only for the panel respects the project's central rule that a
device must never be left without its cloud because of a management-side problem.

## Consequences

- A new setting, documented in the add-on and standalone docs, plus a login page and a small session module.
- Every panel route gains an authentication check; a test enumerates the router so a new route cannot be
  added without one.
- Automations or scripts that call the panel API directly need the token once `panel_auth` is `token`.
- The panel's own front end needs the CSRF header on its mutating calls.

## Compatibility

`off` is the default and behaves exactly as today; no existing install changes until the operator opts
in. Nothing here renames an identifier, topic, path or entity. The compose file's published-port default
is **not** changed by this ADR (see open decisions).

## Validation requirements

- With `panel_auth` off, the full existing suite passes unchanged.
- With it on: every registered panel route returns 401 without credentials (checked by enumerating the
  router, with an explicit allow-list for the login page, assets and health); a bearer request and a
  cookie session each succeed; a cookie-authenticated `POST` without the CSRF header or with a foreign
  `Origin` is refused; the WebSocket is refused unauthenticated.
- Token comparison is constant-time; a wrong token, a short token and a missing token never reveal which
  was wrong; failed attempts are throttled.
- A planted token never appears in logs, diagnostics, API responses or error pages.
- Misconfiguration (token missing or short) leaves the device API, bucket and broker serving.
- Ingress mode: a request from the Supervisor address succeeds without the token; the same request from
  another address does not.

## Open decisions for the owner

1. **Standalone compose default.** Ship `127.0.0.1:8099:8099` as the active line and the LAN mapping as
   the commented option? It protects people who copy the template without reading it, and breaks anyone
   who relied on the old default after refreshing their file.
2. **Add-on mode with `panel_auth: off`.** Refuse callers other than the Supervisor? It closes the
   cross-add-on exposure for everyone, but breaks the documented "map 8099 for debugging" use unless that
   case requires the token.
3. **Session lifetime** and whether a revoke-all-sessions control is wanted.
