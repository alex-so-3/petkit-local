# ADR-0009 — Backward-compatible identifiers

Status: accepted (2026-12-04)

**Decision.** HA entity keys and unique ids, MQTT discovery and state topics, the add-on slug,
the `petkit_local` package name, storage paths and existing `/api/*` routes do not change without a
documented migration. New public interfaces are additive and versioned (`/api/v2/...`). Phase 2
adds a golden discovery snapshot test so any change to the HA contract fails CI.

**Why.** Entity keys are user state: renaming one orphans live entities, history and automations.
Branding (LocalPaw) is a documentation and UI change first; identifiers follow only with migration.
