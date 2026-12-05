# Public contracts

What other software may rely on, what it may not, and how it changes. Written for LocalPaw 2.13;
[ADR-0009](adr/0009-backward-compatible-identifiers.md) is the compatibility decision behind it and
`tests/test_public_contracts.py` plus the golden discovery snapshot (`tests/fixtures/ha_discovery_golden.json`)
pin what is listed here.

## What is a contract and what is not

| Surface | Status |
|---|---|
| `/api/v2/*` on the panel port | **Contract**, read-only, described below |
| Home Assistant MQTT discovery, state, availability, command and event topics | **Contract**; entity keys and unique ids are user state |
| The device-facing HTTP API (port 80) and device MQTT topics (`/sys/{pk}/{dn}/...`) | **Not ours**: PetKit's own wire protocol, answered as the firmware expects. Pinned by captures and `events/codes.py`, never versioned by us |
| The panel's other `/api/*` routes and its JavaScript | **Internal**. They may change in any release; scripts should use `/api/v2` |
| Data files (`devices.json`, `ble_devices.json`, `petkit.db`) | **Internal** formats; migrations are additive and automatic |

When `panel_auth` is `token` (see `DOCS.md`), every `/api/v2` call needs `Authorization: Bearer <token>`.

## Versioning policy

- **Compatible changes** (a minor or patch release): adding a response key, adding an endpoint, adding a
  value to an open vocabulary (capability ids, categories, models), adding an entity. Clients must ignore
  keys they do not know.
- **Breaking changes** need a new version prefix (`/api/v3`) and the old one stays for at least two minor
  releases after the announcement in the changelog. Removing or renaming a key, changing a type, or
  changing a **closed** vocabulary (the command states, the access kinds and the support grades below) is
  breaking.
- **Never renamed without a migration:** Home Assistant `unique_id`s and entity keys, topic names, device
  identifiers and data paths (`docs/MIGRATION.md`).
- A key whose value is not known is present and `null`, never absent, so a client can tell "unknown" from
  "not supported by this version".

## `/api/v2`

All responses are JSON. Errors are `{"error": "..."}` with 404 (unknown id), 405 (any write: nothing
here changes state) or 503 (adapters not started yet).

### `GET /api/v2/devices` and `GET /api/v2/devices/{id}`

The list is `{"items": [device, ...]}`; the single form is one `device`. `{id}` is the device `id`
(`manufacturer:native_id`, for example `petkit:471029368`).

| Key | Type | Meaning |
|---|---|---|
| `id` | string | `{manufacturer}:{native_id}`, stable |
| `manufacturer` | string | for example `petkit` |
| `native_id` | string | the manufacturer's own identifier |
| `model` | string or null | device codename, for example `d4s` |
| `category` | string or null | `feeder`, `litter_box`, `fountain`, ... (open vocabulary) |
| `name` | string or null | display name |
| `firmware`, `hardware` | string or null | as last reported |
| `parent` | string or null | the `id` of the relaying device, for a Bluetooth accessory |
| `children` | array of string | `id`s relayed through this device |
| `channels` | array of string | sub-units (for example hoppers) |
| `online` | boolean or null | null when liveness is unknown (an accessory has none of its own) |
| `last_seen` | number or null | Unix seconds |
| `capabilities` | array of capability | see below |

### `GET /api/v2/devices/{id}/capabilities`

`{"items": [capability, ...]}`. A capability is:

| Key | Type | Meaning |
|---|---|---|
| `id` | string | neutral capability id, for example `food.dispense` (open vocabulary) |
| `access` | array of string | any of `read`, `write`, `execute`, `event` (closed) |
| `unit` | string or null | |
| `minimum`, `maximum` | number or null | for a writable numeric capability |
| `channel` | string or null | which sub-unit it applies to |
| `options` | array | the allowed values of an enumerated capability |
| `support` | string | evidence grade, one of `unknown`, `fixture-tested`, `hardware-tested`, `regression-tested` (closed) |
| `evidence` | string | where the grade comes from |

`support` is per device model and firmware. Treat `unknown` and `fixture-tested` as "may not work on
real hardware".

### `GET /api/v2/commands/{request_id}`

The receipt of a command, as recorded in memory (a restart forgets them):

| Key | Type | Meaning |
|---|---|---|
| `request_id` | string | the id returned when the command was issued |
| `device` | string | the device `id` |
| `state` | string | one of the states below (closed) |
| `updated_at` | number | Unix seconds |
| `transport` | string or null | `mqtt`, `heartbeat-queue` (queued for the next HTTP poll) or `heartbeat` (delivered on one), once chosen |
| `detail` | string | human-readable reason, never a secret |
| `history` | array | `{"state", "at", "detail"}` in order |

States: `requested` (accepted, nothing sent), `rejected` (refused before sending), `queued` (waiting for
the device to poll), `sent` (handed to the transport, no device evidence), `acknowledged` (the device
replied; effect unproven), `confirmed` (a device report shows the effect), `failed`, `expired` (dropped
undelivered after its deadline) and `unknown`. Terminal: `rejected`, `confirmed`, `failed`, `expired`.
Over MQTT a receipt stops at `sent`, because the broker reports nothing back.

## Home Assistant MQTT

All HA-facing topics start with `petkit-local/`. The prefix is historical and frozen even though the
project is now called LocalPaw.

| Topic | Payload | Retained |
|---|---|---|
| `homeassistant/{component}/petkit_{id}_{key}/config` | HA discovery JSON | yes |
| `petkit-local/{id}/state` | JSON object with `state`, `settings` and, where present, `schedule` and other groups | yes |
| `petkit-local/{id}/availability` | `online` or `offline` | yes |
| `petkit-local/{id}/event/{entity}` | JSON for an HA `event` entity | no |
| `petkit-local/{id}/cmd/...` | command from an HA button, switch, number, select or text | no |
| `petkit-local/pet/{pet_id}/...` | pet state and availability | yes |

- `{id}` is the device's numeric id; an accessory has its own id (for example 900001).
- Every discovery config carries `unique_id` = `object_id` = `petkit_{id}_{key}`, a `device` block with
  `identifiers: ["petkit_{id}"]`, `manufacturer` and `model`, and an `availability` block on the topic
  above. **`{key}` is the entity key and is user state: it never changes without a migration.**
- The exact set of entities per model is pinned by `tests/fixtures/ha_discovery_golden.json` (a hash of each
  rendered config), so an unintended change fails the suite.

## Device-facing topics (reference)

These belong to PetKit's firmware and are only documented here so contributors can find them.

| Topic | Direction |
|---|---|
| `/sys/{productKey}/{deviceName}/thing/event/{event}/post` | device to server (`property`, `ble_response`, ...) |
| `/sys/{productKey}/{deviceName}/thing/event/{event}/post_reply` | server to device |
| `/sys/{productKey}/{deviceName}/thing/service/{service}` | server to device (`property/set`, `connect`, ...) |
| `/sys/{productKey}/{deviceName}/thing/service/{service}_reply` | device to server |
| `/ota/device/inform/{pk}/{dn}`, `/ota/device/upgrade/{pk}/{dn}` | OTA, never forwarded in proxy mode |

A device on HTTP uses the same events as numeric `event_type` codes in `dev_event_report`; the codes
differ per device category (`events/codes.py`).

## Changing this document

A change to a pinned key, vocabulary or topic needs: the test updated in the same pull request, a
changelog line saying whether it is compatible, and, if it is breaking, a new version prefix.
