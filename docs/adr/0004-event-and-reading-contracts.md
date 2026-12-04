# ADR-0004 — Event and reading contracts

Status: accepted (2026-12-04; history tables shipped in 2.7.0)

**Decision.** Shared events carry identity, native code namespace, normalised type, occurrence
and receipt times with a time source, transport, provenance and a dedup key. Readings carry
identity, reading id, value, unit, observed time, source and provenance
(`reported`/`measured`/`derived`/`estimated`). Missing values are absent, never zero.
Interpretation of native codes stays with the manufacturer (`events/codes.py` for PetKit).

**Why.** History, HA and future integrations need a manufacturer-independent shape, but meaning
is per manufacturer and per device category — merging namespaces is exactly the failure
`AGENTS.md` forbids. Phase 2 removes the remaining PetKit literals from the shared path (P2.2).
