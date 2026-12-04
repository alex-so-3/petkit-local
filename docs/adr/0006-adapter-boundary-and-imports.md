# ADR-0006 — Adapter boundary and import rules

Status: proposed (2026-12-04; enforced by tests from Phase 2 P2.1 and P2.6)

**Decision.**
- `core/` imports only the standard library and `utils/`; never `devices`, `events`, `ha`,
  `http`, `mqtt`, `media`, `web`, `patchers` or `manufacturers`.
- `manufacturers/<name>/` may import `core/` and its own protocol modules.
- Integrations (`ha/`, future generic MQTT/REST) consume `core` contracts; transports (`mqtt/`,
  `http/`) and `web/api/` do not import `ha.*` (target of P2.6).
- Existing rule kept: `devices` depends only on `events` and `utils`.

**Why.** Today `ha/commands.py` is the PetKit command builder and `mqtt/`, `http/` and `web/api/`
import from `ha/`, so Home Assistant is load-bearing for device communication. A test that scans
imports keeps the boundary from eroding once established.
