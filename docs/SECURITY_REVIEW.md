# Security review (Phase 3, 3.2)

Scope: the 15 areas in the LocalPaw brief (section 23), against the code at **2.9.0**
(2026-12-04). Method: reading the code, configuration and CI files named below. **No live testing,
no penetration test and no dependency scan was run**, and anything not read is marked *not reviewed*
rather than assumed safe. [SECURITY.md](../SECURITY.md) is the user-facing statement; this document
is the working review behind it. The proposed fix for the largest gap is
[ADR-0011](adr/0011-optional-panel-authentication.md).

Each finding has a status: **gap** (a weakness worth fixing), **by design** (deliberate, documented,
with a stated reason), **ok** (checked, nothing found) or **not reviewed**.

## Summary

| # | Area | Status | Priority |
|---|---|---|---|
| 1 | Standalone administration authentication | optional token sign-in available (off by default) | **high** until enabled |
| 2 | Home Assistant Ingress boundary | gap (untested) | medium |
| 3 | MQTT authentication and authorisation | by design + gap | medium |
| 4 | Device credential storage | ok, with a note | low |
| 5 | Secret handling | ok; the BLE pairing secret was returned, **fixed in the guided Bluetooth add** | low |
| 6 | Log redaction | partly reviewed | low |
| 7 | Cloud proxy data | by design | medium |
| 8 | Uploaded device logs | partly reviewed | low |
| 9 | Camera and media access | gap (follows from 1) | medium |
| 10 | Network listener exposure | gap (follows from 1) | **high** |
| 11 | Device enrolment | by design | medium |
| 12 | Backup contents | by design, documented | low |
| 13 | Firmware patching | by design | medium |
| 14 | Dependency security | gap | medium |
| 15 | API access control | gap (is area 1) | **high** |

## Findings

### 1 and 15. Standalone authentication and API access control: gap, high

The web panel and its whole JSON API have **no authentication**. `web/panel.py` says so, and
`SECURITY.md` and `docker-compose.yml` both warn about it. Through that API an unauthenticated
caller can change device settings, queue feeds and cleans, read history, captures and recordings, run
the on-device patchers and edit pet records. Home Assistant Ingress is the only gate, and it exists
only under the add-on.

The panel API has no versioned or scoped access: every route is equally privileged, and there is no
CSRF protection, because there is no session to forge. Anything that adds a login must also add it.

### 2. Home Assistant Ingress boundary: gap, untested, medium

Ingress authenticates the user in Home Assistant, then the Supervisor proxies to the panel on port
8099. **Nothing in the panel checks that a request came from the Supervisor** (`web/panel.py` has no
caller check; no reference to the Supervisor's address exists in the code). By default 8099 is not
published (`config.yaml`: `8099/tcp: null`), so the exposure is to other containers on the add-on
network and to an operator who maps the port for debugging, which the panel's own docstring allows.
Whether another add-on can reach 8099 directly was **not tested** here; it is the standard concern for
add-ons and the standard defence is to accept only the Supervisor's address.

### 3. MQTT authentication and authorisation: by design and a gap, medium

- Device CONNECTs are verified against the Aliyun HMAC signature, but **`mqtt_strict_auth` defaults to
  `false`**, so the broker accepts any CONNECT. The reason is documented: a signature mismatch that
  locks a working device out is worse on a LAN that already exposes the device API.
- The broker adds each device's subscriptions itself (`mqtt/auth.py`, `_server_subscribe`), because the
  firmware sends none. In this pass **no publish or subscribe access control per topic was found** in
  `mqtt/auth.py`; an authenticated client's reach was not tested, so cross-device topic access is
  *not ruled out*.
- Plain MQTT on 1883 is internal to the container and not published by default; the TLS listener on 443
  is. The broker's TLS context deliberately allows weak ciphers (`DEFAULT:@SECLEVEL=0`) because the
  device offers nothing better (AGENTS.md).

### 4. Device credential storage: ok, with a note

Registries are written by `utils/jsonio.atomic_write_bytes`, which uses `tempfile.mkstemp`; those files
are created `0600` and `os.replace` keeps that, so `devices.json` (device secrets, signing secrets) is
owner-only on disk. Credentials are stored as plain JSON, **not encrypted at rest**, which is the
accepted position for a local service. The SQLite database, captures and uploaded media use default
file modes, which were **not verified** here.

### 5. Secret handling: ok for device secrets, with one exception, medium

The panel API's device summary and detail do not return `api_secret`, `mqtt_device_secret` or
`signing_secret` (searched `web/api`, `web/hub.py`, `web/panel.py`). The signed `XDevice` envelope
credential is stripped with `telemetry_only()` before MQTT params reach `device.state`, which the panel
renders verbatim (AGENTS.md invariant).

**Exception, found after this review was first published:** the Bluetooth accessory API returns each
accessory's pairing `secret` (`web/api/ble.py`, `"secret": dev.secret`), and the accessory form shows it.
That secret lets whoever holds it connect to the fountain or purifier over Bluetooth and operate it, so
panel access (area 1) exposes it as well as control. The first pass missed it because it searched for the
device-level secret names only. It is not a secret the panel needs to display after saving; withholding it
from list responses (and showing only whether one is set) was noted as a follow-up and is **done**:
the accessory API now returns `secret_set` and no secret, and the copy of the parent's list entry it
shows (`wire_entry`) carries `"set"` in place of it. The parent-facing handlers still send the real value,
because the relay firmware needs it, and a test pins both. Note also that `state` can still contain what the device reports about itself, including its Wi-Fi network name
and address, so panel access is a privacy matter, not only a control matter.

### 6. Log redaction: partly reviewed, low

Persistent diagnostics store only literal log templates, severity, location and exception class, never
runtime arguments (`main/diagnostics.py`). Proxy mode redacts content-keyed, not endpoint-keyed
(`http/redact/`). The live in-memory log and the activity ring were **not reviewed** for credential
content. Captures are deliberately verbatim and contain secrets (SECURITY.md).

### 7. Cloud proxy data: by design, medium

Proxy mode forwards device traffic to PetKit and records it, is configured only from the panel, and
never hands the device an upstream credential, server address or firmware. Its upstream MQTT TLS is
encrypted but **not authenticated** (the Aliyun root is private), the same position as the device.
Proxy sessions can carry PetKit account credentials into captures (SECURITY.md). Because the panel is
unauthenticated, whoever reaches it can switch proxy mode and capture on.

### 8. Uploaded device logs: partly reviewed, low

The bucket (port 9000) is unauthenticated by design and bounds uploads at 50 MB
(`http/bucket.py`, `client_max_size`), with object keys containment-checked through
`utils/paths.safe_join`. Retention for logs and media is configurable. Content of uploaded logs was
**not reviewed**.

### 9. Camera and media access: gap, medium

Media and recordings are served by the panel API, so they are as exposed as area 1. RTSP is published
by `docker-compose.yml` (the camera stream via go2rtc) with its own exposure that was not reviewed.

### 10. Network listener exposure: gap, high

| Listener | Default | Notes |
|---|---|---|
| Device API, 80 | published | Unauthenticated by design: the firmware has no credential to offer |
| MQTT over TLS, 443 | published | Signature check only when `mqtt_strict_auth` is on |
| Bucket, 9000 | published | Unauthenticated by design; containment-checked, size-bounded |
| MQTT plain, 1883 | internal | Not published by default |
| Panel, 8099 | **add-on: not published. Standalone compose: `8099:8099`, the whole LAN** | The compose file warns in capital letters and offers `127.0.0.1:8099:8099`, but the active line is the LAN one |
| Camera RTSP | published by compose | Not reviewed |

All listeners bind `0.0.0.0` (`main/lifecycle.py`). The standalone default is the single most
exposed configuration this project ships.

### 11. Device enrolment: by design, medium

`dev_signup` registers an unknown device (`registry.get_or_create`) for any caller that can reach port 80,
and fills only blanks on an existing one. This is how a factory-fresh device gets adopted, and the firmware
leaves no alternative. The consequence is that any host on the LAN can create a device entry. There is no
approval step.

### 12. Backup contents: by design, documented

Backups of the data directory hold registries (credentials), history, pet photos and possibly media.
SECURITY.md says to protect them. Nothing is encrypted.

### 13. Firmware patching: by design, medium

Patchers modify firmware on a rooted device and are reachable from the panel (area 1). They check the
binary type and free space first. Proxy mode strips firmware pushes and shell commands from cloud replies
(`proxy_block_run_cmd`).

### 14. Dependency security: gap, medium

`addon/requirements.txt` pins lower bounds with some upper bounds (for example `aiohttp>=3.9,<4`,
`cryptography>=42` with none), and `addon/uv.lock` is present. **CI has no dependency audit and there is
no Dependabot configuration** (`.github/` holds only workflows and issue templates). A vulnerable
dependency would not be reported to the maintainer. The container image is rebuilt on each release, which
bounds the age of what ships.

## Recommended work, in order

1. ~~Optional token authentication for the panel~~: **done in 2.13.0** ([ADR-0011](adr/0011-optional-panel-authentication.md)), off by default; areas 1, 9, 10 and 15 are mitigated for anyone who turns it on, and unchanged for anyone who does not.
2. **Make the standalone compose default safer**: ship `127.0.0.1:8099:8099` as the active line and the
   LAN line as the commented option. A behaviour change for people who copy the template, so it is the
   owner's call (decision in ADR-0011).
3. **A dependency audit in CI** (`pip-audit` against the lock, report-only first) and a Dependabot
   configuration.
4. **Check Supervisor-caller verification** (area 2) on a real add-on install, and the per-topic MQTT
   reach (area 3) with a second authenticated client.
5. ~~Stop returning the Bluetooth pairing `secret` in accessory list responses~~ (area 5): done; the panel shows "set / not set" and still accepts a new value on write.
6. **Verify file modes** of `petkit.db`, captures and uploaded media, and tighten to `0600`/`0700` where
   nothing needs more.
7. Review the live log and activity ring for credential content (area 6).

Nothing here recommends breaking existing device communication; every change above is additive or off
by default.
