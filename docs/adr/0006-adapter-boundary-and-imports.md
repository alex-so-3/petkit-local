# ADR-0006 — Adapter boundary and import rules

Status: accepted (2026-12-04; `core/` enforced by `tests/test_core_boundaries.py`, the `ha.*` allowlist by `tests/test_ha_contract.py`)

**Decision.**
- `core/` imports only the standard library and `utils/`; never `devices`, `events`, `ha`,
  `http`, `mqtt`, `media`, `web`, `patchers` or `manufacturers`.
- `manufacturers/<name>/` may import `core/` and its own protocol modules.
- Integrations (`ha/`, future generic MQTT/REST) consume `core` contracts; transports (`mqtt/`,
  `http/`) and `web/api/` do not import `ha.*` (target of P2.6).
- Existing rule kept: `devices` depends only on `events` and `utils`.

**As built (P2.6).** The PetKit command builders moved out of `ha/commands.py` into
`manufacturers/petkit/commands.py`; `ha/commands.py` keeps only the HA-payload coercion and
`handle_ha_command`. Transports and the panel API still import the HA entity catalogue
(`ha.categories`, `ha.learn`, `ha.entities.ble`) because it is where a device's settings are
defined; `tests/test_ha_contract.py` pins that list so it can only shrink.

**Why.** Today `ha/commands.py` is the PetKit command builder and `mqtt/`, `http/` and `web/api/`
import from `ha/`, so Home Assistant is load-bearing for device communication. A test that scans
imports keeps the boundary from eroding once established.
