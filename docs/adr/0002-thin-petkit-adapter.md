# ADR-0002 — Thin adapter around existing PetKit code

Status: proposed (2026-12-04; implemented by Phase 2 P2.5)

**Decision.** `petkit_local/manufacturers/petkit/adapter.py` implements the shared adapter
contract by delegating to the existing modules (`devices/`, `events/`, `http/`, `mqtt/`). PetKit
modules are not moved wholesale; a module moves only when it is the boundary violation itself
(PetKit command builders in `ha/`), and then with a re-export shim.

**Why.** The invariants in `AGENTS.md` are encoded in those modules and their tests. Wrapping keeps
every regression test meaningful; moving files for symmetry would churn imports without changing
behaviour. The adapter must start and stop PetKit services in exactly the order
`main/lifecycle.py` uses today.
