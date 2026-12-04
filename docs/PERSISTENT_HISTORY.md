# Durable local history and statistics

## Shared history implementation (released in 2.7.0)

The existing SQLite database also holds `history_events` and `history_readings`.
Event reports are copied transactionally when received. At startup a versioned,
restart-safe backfill copies retained `events` rows before the retention sweep;
previously pruned or unreported activity cannot be recovered. The PetKit
identity is the pair `manufacturer=petkit` and the existing native device ID;
existing device and Home Assistant IDs are unchanged. Report IDs are scoped to
that identity and retain the device's event type, keeping separate reports in a
single session distinct. Reports without a usable ID cannot be deduplicated
across pruning. Later retries with a matching ID update the retained report.

PetKit's existing normalizers timestamp reports on receipt, so the shared
record exposes `received_at` and `time_source=receipt`, with `occurred_at`
unknown. A late report is not silently assigned a fabricated occurrence time.
The history stores decoded report content, which can contain personal data; it
does not store state snapshots or MQTT transport envelopes. Existing Timeline,
media and D4S feeding APIs remain separate and retain their prior behavior.

Fresh HTTP state reports, MQTT property reports and event snapshots sample
supported readings when they change and at least once per 24 hours while
reports continue. Samples carry receipt time, source, unit and `reported` or
`estimated` provenance. N50 and N60 countdowns are estimates; filter days are
device-reported when present. Missing values are not stored as zero. Which PetKit fields become readings is defined in `manufacturers/petkit/readings.py`; the store only receives finished readings keyed by `(manufacturer, native_id)`, and episodes carry the same identity (filled in for 2.7.0 rows at startup). These are
observations, not evidence that no change occurred between reports. Older
snapshots are not backfilled as readings and offline gaps remain unknown.
The initial backfill runs before services start in committed batches; large
existing databases can therefore take longer to start. A retry without a
device-provided revision is treated as the latest report received, so an old
replay cannot always be distinguished from a newer correction. Shared history
does not yet build general daily/monthly aggregates or prove completeness.

The next history increment projects confirmed, model-specific numeric HTTP
toilet-visit summaries and cleaning-completion reports into durable episode
contributions.
It groups by device, activity and the device's session ID, and retains them
independently of raw Timeline events under the shared-history age cap. It does
not treat an appearance or a queued action as a completed activity. Existing
D4S feeding contributions and `/api/feeding-history` are unchanged. Reports
without an occurrence time use receipt time and identify that choice; MQTT
semantic event topics remain in raw history but do not contribute to these
counts until their meanings are hardware-verified.

`GET /api/history-summary?device=<id>&start=YYYY-MM-DD&end=YYYY-MM-DD&group=day`
returns observed visit and cleaning counts; `group=month` groups by local
month. Empty periods are not generated. Counts reflect reports received, not
proof of all activity. Coverage is always `unknown`, with the first and last
retained event/reading observations and latest known pruned observations per
device. These bounds cannot prove continuity, reveal earlier data lost before
the feature existed, or reconstruct missing device reports. The shared-history
retention sweep records its pruning evidence transactionally; a late report may
still predate a known pruned observation.

`GET /api/history/events` and `/api/history/readings` accept `device`, `start`,
`end` (inclusive local calendar dates, YYYY-MM-DD), `type`, `limit` (1–500),
and `offset`. Event dates filter receipt time, reading dates filter observation
time, and local-day bounds account for DST. Responses contain `items`,
`next_offset`, and `coverage: "unknown"`; this does not assert completeness.
Offset pages may shift as new reports arrive. The endpoints have the same
access controls as the existing panel API; do not expose that API to an
untrusted network. The existing `/api/timeline` remains unchanged.

In the Timeline tab, **Device history** browses retained events or readings by
device, local date range and exact event code or reading type. It pages through
results independently of the original session view and its media. Selecting
one device and a date range also displays daily or monthly observed visit and
cleaning counts; those totals currently use confirmed numeric HTTP report
definitions, not MQTT semantic names. The view labels estimated readings and
keeps incomplete coverage visible.

Setup's **Shared event and reading history** age limit is independent of the
raw Timeline events limit. Its default is 365 days; an empty or zero value
disables expiry. Existing retention overrides are preserved. D4S feeding
contributions remain governed by their existing policy and are not deleted by
this new cap. Back up the entire persistent data directory with a consistent
SQLite backup (including WAL state), and back up separately mounted media and
face files as applicable. Restore into a separate test environment before
relying on a backup; this change does not add an automated backup mechanism.

For a stopped installation, back up the complete persistent data directory,
including `petkit.db`, its `-wal` and `-shm` files if present, device registry,
settings and pet photos, plus any separately mounted media directory. HA add-on
users should verify those paths are included in their Supervisor backup;
standalone users should back up the actual bind mounts or volumes. For a live
SQLite database, use SQLite's backup API or `.backup` command rather than
copying only `petkit.db`. Restore to a separate data directory with compatible
software and confirm devices, history and media before relying on the backup.
The automated SQLite backup test does not validate a full HA Supervisor or
container-volume restore.

Status: design and code audit, 2026-12-01; based on PetKit Home 2.4.2. This describes existing behavior separately from work still to implement. It does not claim that a particular installation has retained data: check its actual storage and retention settings. Product direction: local history is a core feature, for both Home Assistant and standalone deployments, and can provide richer statistics without relying on the PetKit cloud.

## What the current implementation actually persists

| Data | Current implementation | Limits and restart behavior |
|---|---|---|
| Device events and pet records | SQLite `{data_dir}/petkit.db`, wired in [main/wiring.py](../addon/petkit_local/main/wiring.py); the HTTP and MQTT event paths upsert event rows. | On HA add-on the data dir is `/data`; Compose binds `./data:/data`. With the same persistent mount, a normal process/container restart or image update preserves the DB. The default event retention is **180 days**, configurable in Setup; pruned events cannot be reconstructed locally. Verify actual settings. |
| Latest device telemetry | `devices.json` checkpoint under the same data dir; selected live-only transport state is not restored. | Since 2.3.0, saved state and today's feed accumulator/retry ledger survive a restart and are marked cached until fresh telemetry. This is a latest snapshot, not an audit trail; checkpoint writes can be lost on abrupt failure before flush. Confirm actual behavior on the installation if readings disappear. |
| Feeding and visit history | Device reports are stored as events with content/state JSON and session keys. | Available history is only what arrived, parsed and survived retention. Current `feedState` accumulator is a checkpointed **current-day** projection; older day completions are deliberately rejected by that accumulator and it has no monthly or planned/manual series. Event DB is the source to investigate and backfill, not proof that all devices sent all facts. |
| Traffic capture | `{data_dir}/capture/*.jsonl` when capture is explicitly enabled. | It persists with the data directory and currently has no automatic retention sweep. It is raw and may contain device/account secrets and network details; it is not safe to publish without redaction. |
| Uploaded device diagnostic logs | `{data_dir}/devicelogs` with a retention sweep. | Default is **18 MB and one day**; at high upload rates the size cap can remove them sooner. Configurable in Setup. |
| Panel live log and diagnostic counters | [EventHub](../addon/petkit_local/web/hub.py) is a bounded in-memory ring and counters. | Lost on process restart, and entries can be dropped for slow subscribers. It is not the event database. |
| Service/application logging | Python logs go to stdout in [main/__init__.py](../addon/petkit_local/main/__init__.py). | Persistence/rotation depends on Supervisor or the Docker logging driver; the application does not currently provide its own durable searchable diagnostic history. Do not promise host retention without checking deployment configuration. |
| Media | `/media/petkit` by default on HA/add-on `/data`; standalone Compose binds `./media:/media/petkit`. Media index is in SQLite. | Each media category has separate size/age retention. Backing up the database alone does not back up media, captures, settings, or face files. |

These paths are backed by the host only if configured appropriately. A custom Docker deployment without a persistent `/data` mount can lose all files there on replacement; a changed mount, uninstall, deletion, restore, disk-full condition or separate media volume has different consequences. Check Home Assistant backup settings and actual Compose/bind paths; do not assume a restart deleted a database. Capture is optional, but the normal event database does not require capture mode.

A device may buffer and later resend reports, but recovery of events that occurred while the server was offline depends on the device and transport. No server can reconstruct unreported events from nothing. Track availability/coverage and incorporate genuinely delayed/retried reports; do not fabricate continuity or zero values.

## Design requirements

1. **Persistence and visibility.** SQLite remains the local event/history store on the persistent data mount; device identity/settings, media, capture and logs each have documented paths. Surface storage health, last successful event/telemetry/checkpoint writes, free-space and configured retention. Provide actionable failures and protect the device-facing request path when diagnostics fail.
2. **History over retention.** Keep aggregates independently of raw event/media retention. Make retention explicit and configurable, with clear defaults, no silent deletion of historical summaries, and a migration that leaves existing settings and data intact. Compaction/pruning must never delete source events until their contributions are durably reflected in the same recoverable transaction. Corrections arriving after compaction need a defined reprocessing policy, not blind increments.
3. **Backups and restore.** Document and test HA add-on backup/restore and Compose bind mounts separately; include DB, WAL-consistent snapshots, registry, photos, captures and separately mounted media. Avoid copying a live SQLite database without a consistent backup mechanism. Verify restore into a fresh environment before declaring backups reliable. Do not alter HA Recorder as a dependency for core history.
4. **Trustworthy time series.** Provide daily and monthly queries for feeding portions, dispense count and each hopper; eating count/duration when complete episodes can be paired; litter visits, cleaning counts and attributable weights/durations where supported. Preserve raw units and expose grams only when actually measured or explicitly labelled estimates. Record device/source, timestamp, timezone and provenance; use local-midnight/DST bounds and define how device-reported `day` is reconciled with reliable event timestamps. Missing history is unknown/incomplete, not zero.
5. **Planned versus manual.** Store separate `scheduled`, `manual` and `unknown` source categories using model-specific, verified evidence. A plan or button press alone is not proof a feed occurred; associate completion with a plan/command only when a reliable identifier or verified device field establishes it. Unmatched, interrupted, zero-amount and failed feeds remain visible, without counting nonexistent portions. Do not assume the numeric meaning of `manual` before confirming it for a model.

   The owner's D4S 1.198 capture `event_report(5).jsonl` contains 15 feed-completion reports with `manual=0`, including manually triggered hopper tests. This field alone therefore cannot distinguish the observed manual feeds from scheduled ones. Keep their origin unknown unless reliable correlation supplies independent evidence; do not copy captured identifiers or credentials into fixtures.
6. **Idempotency and corrections.** HTTP and MQTT event/session keys, duplicate retries, partial reports, corrected completions, late arrival, reboot and concurrent delivery must produce one correct episode. Persist/rebuild projections from authoritative rows and process updates transactionally or by deterministic recomputation; never add a duplicate event twice. Existing event upserts are update-in-place, so a change requires subtract/rebuild, not insert-only counters. Keep same-day and older-day arrivals valid for their actual period.
7. **Pet and litter history.** Keep unresolved `pet_ref` separate from known `pet_id`; allow later rebinding to update projections. Derive visits only from toilet events, never pet appearance alone. Preserve per-event weights as measured and keep health findings unverified unless the physical protocol supports them. Period totals must respect retention and distinguish missing history.
8. **Diagnostics.** Add durable application lifecycle/errors/warnings and key configuration/command outcomes, with structured timestamps, severity and device where useful. Persist enough context for failures, updates, state transitions and recovery, without storing credentials, signed headers or raw sensitive payloads by default. Raw capture stays explicitly enabled and separate. Use bounded rotation and clear retention settings, non-blocking/guarded writes, no recursive logging on disk errors, and disclose dropped records. Logging failure must not stop commands or device traffic. Distinguish application logs, device-uploaded logs, captures and normal timeline events in UI/export.
9. **HA and UI.** Build a paginated, filterable history API usable without HA, then a responsive timeline/dashboard with per-day/month charts, model and hopper filters, coverage/unknown markers and planned/manual breakdown. Expose appropriate MQTT discovery sensors while preserving existing entity keys and HA availability semantics; do not publish measured grams for portion counters. Follow system/HA themes with standalone fallback.
10. **Deployment and compatibility.** Support HAOS, HA Container/Core and Docker; retain `/data` and existing DB instead of silently relocating user data. Upgrades and migrations must be reversible from a verified backup, idempotent and preserve device identity, raw events, pets and media paths. Any historical backfill must be resumable and not block startup or double count on restart.

## Proposed delivery milestones

- **A — storage audit and verification:** expose and document storage paths, retention and write health; create upgrade/restart/restore tests on a real persistent mount. Verify the owner's installation and capture what disappears before changing it.
- **B — durable event projections:** design a versioned per-episode contribution ledger and daily aggregates in SQLite; backfill existing retained rows, cover retries/corrections/late and out-of-order reports, and preserve daily data independently from raw retention. Make migration and backfill resumable. Define incomplete-history markers before emitting totals.
- **C — feeding and litter reports:** add per-hopper portion totals, scheduled/manual/unknown split, eating and litter metrics only where evidence exists, monthly aggregation from daily data, API and HA publication. Test DST, partial periods, device-specific semantics and retention boundaries.
- **D — persistent diagnostics:** implement redacted and bounded service logging and browse/export, with explicit capture handling and failure visibility. Respect existing user-defined retention overrides and test disk-full behavior and restart.
- **E — UI and operational polish:** history charts and filters, storage/retention management, backups/restore verification, theme and accessible responsive interaction. Deliver independently in small PRs; no backend-generated values should be labelled more certain than their source.

All milestones require migration and restart tests; test HTTP and MQTT, 23/25-hour local days, corrections, partial/retried events, timezone changes, outages and existing installations. Hardware validation on the owner's D4S/T4 should compare known manual and scheduled feeds before and after add-on restart and a later historical query. Full recovery during downtime requires device replay evidence and cannot be guaranteed in advance.
