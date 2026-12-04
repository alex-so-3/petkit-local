# ADR-0002 — Thin adapter around existing PetKit code

Status: accepted (2026-12-04; `manufacturers/petkit/adapter.py`, P2.5)

**Decision.** `petkit_local/manufacturers/petkit/adapter.py` implements the shared adapter
contract by delegating to the existing modules (`devices/`, `events/`, `http/`, `mqtt/`). PetKit
modules are not moved wholesale; a module moves only when it is the boundary violation itself
(PetKit command builders in `ha/`), and then with a re-export shim.

**Why.** The invariants in `AGENTS.md` are encoded in those modules and their tests. Wrapping keeps
every regression test meaningful; moving files for symmetry would churn imports without changing
behaviour. The adapter must start and stop PetKit services in exactly the order
`main/lifecycle.py` uses today.

**As built (P2.5).** The adapter owns the device-facing MQTT transport (broker, bridge, upstream
supervisor), started at the same point and in the same order as before. The HTTP device API, the
bucket and the registries stay in `main/lifecycle.py`: they are interleaved with the panel and
the shared store, and moving them would change startup order for no functional gain.
