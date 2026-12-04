# ADR-0005 — Additive persistence evolution

Status: accepted (2026-12-04)

**Decision.** Schema changes are additive: new tables via `create_all`, new nullable columns via
`events/store.py::_ADDED_COLUMNS`, derived data via named, resumable backfills recorded in
`history_migrations`. No destructive migration during alpha. Native stores (`devices.json`,
`ble_devices.json`, SQLite) stay authoritative; a unified registry is a read model over them.

**Why.** Users upgrade in place under HA backups and standalone volumes. An additive change can be
rolled back by running the previous image against the same data; a destructive one cannot.
