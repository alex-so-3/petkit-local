# LocalPaw — Master architecture and implementation specification
Technical design and coding-agent handover | v2.2 | 2026-12-04 | Phases 1 and 2 released (2.7.0, 2.9.0)
with recorded limitations; Phase 3 in progress (see TODO.md and docs/adr/). Public name chosen: LocalPaw

## 1. Mission and scope
**Open devices. Open homes.** LocalPaw (formerly PetKit Home) is a local-first, manufacturer-independent interoperability platform for smart pet devices. LocalPaw owns connectivity, provisioning, protocol translation, capabilities, safety and diagnostics; the user's smart home platform owns the experience. Home Assistant is first-class but optional; generic MQTT, REST and WebSocket interfaces should enable other consumers, including openHAB and Node-RED, subject to validation.

Preserve the existing Python application and all PetKit behaviour. The immediate milestone is shared durable device history, not Petlibro integration. The first multi-brand milestone adds selected Petlibro devices. Sure Petcare and Tuya follow; open hardware and evidence-based Rust evaluation are future work. No consumer mobile app, competing automation engine or proprietary remote cloud. The existing web interface is an administration, provisioning, history and diagnostics console. Initial Petlibro Wi-Fi setup currently requires the official app/account; distinguish local runtime from local provisioning.

This revision supersedes v1.0 and aligns with the master coding-agent brief. Shared event/reading
history, limited episode projections and a Timeline history browser have been implemented for the
2.7.0 release candidate. The manufacturer-adapter architecture, additional manufacturers and later
release numbers remain proposals, not implemented facts. Preserve AGENTS.md protocol constraints;
reconcile conflicts against actual code and evidence before edits.

## 2. Source baseline and provenance
- Primary: https://github.com/eduardoribeiro/petkit-home (GPL-3.0).
- Secondary: https://github.com/smcneece/petlibro-local (MIT, copyright 2026 Shawn McNeece).
- PetKit upstream: https://github.com/alex-so-3/petkit-local.
- Petlibro references: https://github.com/smcneece/petlibro-local/blob/HEAD/docs/networking.md ; https://github.com/smcneece/petlibro-local/blob/HEAD/docs/devices.md ; https://github.com/smcneece/petlibro-local/blob/HEAD/docs/mqtt-protocol.md .

Original planning baseline: `main` at commit `3fb38923a445eec0ef577b95fe4187293260dbe0`
(2026-12-03), which still declared version 2.6.0 but was newer than the v2.6.0 release tag.
The 2.7.0 release candidate includes the shared-history work in PRs #16–#18; consult the actual
release tag and current repository state rather than treating that planning SHA as current. Read
AGENTS.md, README.md, ARCHITECTURE.md, TODO.md, docs/PERSISTENT_HISTORY.md and relevant docs before
editing. Resolve exact commit SHAs and inspect tests, licences and deployment files for new work.
This specification is based on inspected repository snapshots, not pinned builds. Reconcile drift
explicitly. Preserve MIT copyright and permission notice in imported files/distribution; retain GPL
obligations and existing notices. Record source path, SHA, modifications and licence in THIRD_PARTY.md
when reuse occurs. Verify rights to bundled images/audio separately; omit unverified assets. Never
import credentials or personal telemetry from upstream examples.

## 3. Existing architecture and invariants
PetKit uses asyncio/aiohttp, embedded aMQTT, outbound aiomqtt to HA, JSON registry, SQLite event history, Jinja/JS UI, media processing via FFmpeg/go2rtc and device patchers. HTTP registration precedes MQTT or HTTP heartbeat; MQTT-active and HTTP heartbeat command paths must not be conflated. Preserve Aliyun HMAC authentication, automatic subscriptions, exact cloud payloads, seven distinct event-code namespaces, BLE parent relay, media and NPU photo behaviour. A stale mqtt_connected flag can swallow commands: test transport freshness rather than treating it as proof of delivery. Preserve existing HTTP command queue semantics but do not extend unsafe replay to Petlibro. Preserve T4 calibration and stale occupancy handling; D4S hopper 2 empty/feed result 4 semantics remain unverified. Read actual code and tests for definitive behaviour.

Petlibro uses aiohttp, model-specific Python handlers, Mosquitto, MQTT discovery, JSON/state persistence and JS UI. Its temporary credential capture listener binds TCP 1883 after stopping Mosquitto. Broker restarts have caused tested devices to reboot and feeders to lose clock accuracy. Do not copy this disruption into the normal onboarding path. Standalone support exists in code/docs despite older README wording; verify deployment contract at pinned SHA.

## 4. Architecture decision records
| ID | Proposed decision | Alternative / gate |
|---|---|---|
| ADR-01 | Retain Python modular monolith | No Rust or frontend framework rewrite |
| ADR-02 | Wrap existing PetKit code with thin adapter | Avoid wholesale file moves |
| ADR-03 | Choose device broker topology by evidence | Shared only if isolation/auth/session parity proven; otherwise separate |
| ADR-04 | Keep HA broker separate and optional | No Supervisor dependency in core |
| ADR-05 | Shared durable history first; gradual registry migration | Preserve native stores initially |
| ADR-06 | Local adoption first | App-free provisioning separate research |
| ADR-07 | Capability-driven administration console | Keep model-specific controls |

Additional proposed ADRs: stable namespaced identity with hub/child/channel relationships; shared event and reading contracts; smart-home-facing integration independent of manufacturers; backward-compatible branding; protocol reuse only after evidence.

Architecture: PetKit HTTP/BLE/MQTT and Petlibro MQTT → manufacturer-specific authentication and protocol adapters → shared registry, command service, event normalization and safety → existing web UI/API and optional HA publisher. Device media routes remain separate from management API. Broker topology is an experiment, not an approved implementation fact.

## 5. Device compatibility matrix
| Manufacturer / model | Upstream status | Initial release policy |
|---|---|---|
| PetKit T4 Pura Max, T5 Max Pro 2, T6 Ultra | Existing supported | Regression parity |
| PetKit W7H, CTW3 fountains | Existing supported | Regression parity |
| PetKit D4SH, D4S feeders | Existing supported | Regression parity |
| Petlibro Dockstream 2 PLWF106 | Supported | First hardware target |
| Petlibro One RFID PLAF301 | Supported | First hardware target |
| Petlibro cordless PLWF116 | Beta | Opt-in after fixtures |
| Petlibro RFID fountain PLWF305 | Beta | Opt-in after fixtures |
| Petlibro Granary PLAF103 | Beta | Opt-in after fixtures |
| Petlibro camera feeder PLAF203 | Beta | No camera; opt-in |
| Petlibro Polar PLAF109 | Early beta | Disabled by default; no schedule claims |

MQTT model differs from retail SKU (One RFID may be sold as PLAF103). Identify by observed protocol model plus serial/hardware/firmware, not retail name alone. Upstream tested One RFID firmware 3.0.72/hw5 and 2.0.47/hw4, Dockstream 2 firmware 0.0.34/hw1. No model is validated in combined code yet. Track support per capability and firmware: unknown, fixture-tested, hardware-tested, regression-tested.

## 6. Proposed code boundaries and contracts
Discover actual package root first. Reuse existing abstractions first. Introduce minimal identity, events, readings and history contracts in Phase 1; adapter, capability, registry and command boundaries in Phase 2. Add manufacturer modules only when needed; retain existing PetKit modules. Shared core must not import manufacturer implementations; integrations consume shared contracts. No global package rename. Petlibro modules should separate auth, topics, protocol, onboarding, device handlers and storage bridge. Tests: existing suite plus petlibro and interoperability fixtures. No broad refactor in same PR as protocol changes.

Suggested typed Python contracts (adapt names to repository conventions):

```python
class ManufacturerAdapter(Protocol):
    manufacturer: str
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def list_devices(self) -> list[DeviceSnapshot]: ...
    async def execute(self, command: CommandRequest) -> CommandReceipt: ...
    def capabilities(self, device_id: str) -> list[Capability]: ...
```

DeviceSnapshot: stable internal ID (manufacturer + native ID), parent/hub identity, child/accessory relationships, channels/components, native model, firmware/hardware, display name, category, connection state, last_seen, capabilities and typed observations. Preserve legacy external identifiers. Observation: value (nullable), unit, observed_at, received_at, quality (fresh/stale/unknown), source and optional native event reference. Event: unique ID, manufacturer, device ID, native code namespace, normalized type, occurrence and receipt timestamps, timestamp confidence, channel, provenance, deduplication/correction information, payload and optional pet ID. Never infer pet identity from ambiguous RFID or convert missing readings to zero.

CommandRequest: request ID, device ID, capability, action, validated arguments, issued_at, expires_at. Receipt states: rejected, accepted, sent, acknowledged, confirmed, failed, expired, unknown. A transport ACK is not physical execution. Deduplicate request IDs; no blind retries of dispensing, lid or cleaning actions. Serialize conflicting commands per device. Preserve native protocol fields and retain sanitized diagnostic evidence.

Capability examples: food.dispense, feeding.schedule, food.level, water.level, water.pump, filter.life, pet.rfid, lid.control, litter.clean, battery.level, display.matrix, audio.custom. Expose read/write permissions, units, ranges, support status and freshness policy. Never expose unsupported controls as working.

## 7. MQTT and networking requirements
Petlibro targets mqtt.us.petlibro.com TCP 1883 (plaintext). Existing PetKit auth and TLS listeners must remain unchanged. Prototype broker plugin routing based on explicit enrolled identity and protocol; client-ID prefixes are hints, not authentication. Test CONNECT, CONNACK, subscription behavior, QoS, retained messages, reconnects, duplicate client IDs, keepalive and session handling. Use topic ACLs and prevent cross-device/cross-brand access. Separate device broker from HA publication. No unauthenticated public listener, no internet exposure, isolate plaintext devices on trusted IoT network.

Topology options: dedicated LAN IP on 1883; separate container LAN IP; source-specific router DNAT to a dedicated listener; optional existing Petlibro broker adapter for migration. DNS cannot change port. Do not stop HA Mosquitto. If shared broker fails, use dedicated Petlibro broker on separate IP or mapped port with explicit router redirection. Document HA OS limitations and Docker networking; no assumption that macvlan works everywhere.

Some Petlibro firmware caches cloud IPs or uses fallback DNS (8.8.4.4); One RFID hw4/fw2.0.47 reportedly bypasses DNS entirely. Wizard must explain device-specific DNAT and firewall isolation, not silently change router settings. Verify actual local connection before blocking WAN; test after reboot with WAN blocked. Avoid broad LAN-wide interception. Keep device schedules and manual fallback available during migration.

## 8. Onboarding and credential security
Unified wizard: manufacturer → model/automatic identification → connection method → diagnostics → explicit enrollment → verify telemetry → review local operation. PetKit path delegates to existing BLE/patch workflow. Petlibro path requires official Wi-Fi setup, DNS/DNAT or existing broker, then bounded credential capture. Support manual cancel, timeout, retry and rollback.

Enrollment must be explicitly initiated by authenticated admin, time-limited (suggest 60 seconds configurable), scoped to expected serial/source where possible, reject already enrolled clients and require confirmation before persistence. Never globally accept arbitrary clients. Capture only owner-authorized device credentials, redact logs/API, restrict file permissions, protect backups, use constant-time secret comparison where applicable. Do not echo credentials to browser. Avoid broker restart for adding/removing devices. Test fragmented and malformed MQTT packets, size limits, timeout and concurrent connections. Existing upstream capture parser is a reference, not production-ready by assumption.

Success: model identified, authenticated reconnect, fresh telemetry, correct registry identity, no duplicate HA entities, WAN-off validation. Failure: no partial trusted enrollment; clean up pending secrets, retain diagnostics without secrets and offer recovery instructions. Factory-reset/app-free provisioning is research only: document BLE/AP discovery, registration and credential origin using owned hardware, without promising success.

## 9. Petlibro feature import
Reuse model handlers under device_types/feeders and fountains; inspect devices.py for state and command routing, storage.py for persistence, ha_mqtt.py for discovery, water_cap.py for water calculations, display_matrix.py and animations.py for model-specific controls, polar_control.py for safety. Adapt mqtt_broker.py enrollment concept; replace mosquitto.py stop/start workflow. Extract relevant main.py API handlers and UI logic rather than importing a second web server wholesale. Preserve feeding calibration, units, RFID attribution, history, maintenance, clock handling, display/sounds where supported. Verify feature parity per model; explicitly document deferred controls. Camera feeder video is unsupported upstream. Polar plans are not implemented; existing dated plans may expire without cloud renewal. Do not enable unattended Polar feeding or claim schedule support. Preserve plate bounds, no offline commands, no retained commands, one feed at a time, and upstream timing safeguards.

## 10. Persistence, API and UI
Phase 1 extends existing SQLite persistence with durable manufacturer-independent events and timestamped readings; preserve D4S feeding history and native stores where appropriate. Separate raw-event retention from historical projections. Handle duplicate, late and corrected reports, restart, timezone/DST, coverage gaps and bounded retention. Backfill only observed data; preserve unknown values, units and measured/reported/derived/estimated provenance. Extend existing Timeline/API with device/date/type filters, pagination and coverage indicators. Phase 2 may introduce a unified registry read model without duplicating stores. Back up before migration; version schema; atomic writes and transactional migrations; preserve history, schedules and pet mappings. Explicitly map pet IDs across brands; never merge by name alone. Keep migration idempotent and rollback documented; no destructive migration in alpha. Protect credentials separately from normal exports.

Suggested additive API (verify existing routes first): GET /api/v2/devices, GET /api/v2/devices/{id}, GET /api/v2/devices/{id}/capabilities, POST /api/v2/devices/{id}/commands, GET /api/v2/commands/{id}, GET /api/v2/events, POST /api/v2/onboarding/sessions, GET/DELETE /api/v2/onboarding/sessions/{id}. Use existing UI stack; preserve legacy routes. Authenticated management API, CSRF protection for cookie-authenticated mutations, input validation, rate limits, no secrets in responses. Device-facing endpoints use protocol-specific auth and remain distinct. Standalone management auth is a release gate; HA ingress trust only in verified Supervisor mode.

Administration console: brand/category/status filters, capability cards, freshness indicators, device history, native device settings, provisioning and diagnostics. Pet identity mapping only with reliable evidence; no competing household dashboard or notification engine. Do not show unknown water as 0%. Show command pending/confirmed/unknown distinctly. HA: preserve PetKit discovery IDs, unique namespaced Petlibro IDs, availability and units; remove only owned discovery records; do not duplicate entities during migration. HA outage must not stop local device operation.

## 11. Safety and operational requirements
No blind command replay, no retained actuator commands, no offline Petlibro queue. Never disable native safety interlocks. Reject litter cleaning when occupancy unknown or stale; preserve device-native autonomous schedules. Do not rewrite schedules during migration without explicit consent. Verify clock correction cannot skip/repeat meals; preserve upstream guard windows and timezone/DST semantics. Distinguish stale from offline and unknown from zero. Do not restart brokers near feeding windows; document planned maintenance. Provide manual feeding/watering fallback and rollback instructions. No claims of veterinary diagnosis. Logs structured, redacted, bounded; health checks report broker/adapter/HA separately; graceful shutdown and reconnect with backoff.

## 12. Implementation backlog and release gates
Release labels are provisional. Each phase requires its own approved plan and acceptance gate; do not execute later phases automatically.

### Phase 0 — Discovery (start here)
- [x] P0.1 Record local branch, SHA, version, remotes, dirty state, licences and architecture; run safe baseline tests. (2026-12-04: `main` `f941eea`, 2.7.0, 1817 passed / 1 skipped.)
- [x] P0.2 Reconcile documentation and TODO, map files/symbols, propose ADRs, risks and small PRs; obtain approval before implementation. (ADRs in docs/adr/; PR sequence in TODO.md.)

### Phase 1 — Shared history (2.7.x)
Released in 2.7.0. Closed as implemented and fixture-tested; the open limits below are recorded
in TODO.md "Phase 1 follow-ups" and do not block Phase 2.
- [x] P1.1 Introduce a minimal namespaced history identity and event/reading contracts; preserve legacy IDs. This is not yet a unified multi-manufacturer registry.
- [x] P1.2 Durable history and D4S preservation are implemented, including retry/correction handling for supported reports. Open: broader episode coverage, old replay versus correction, outage gaps and hardware feedback.
- [x] P1.3 Device/date/type filtering, pagination and independent retention are implemented. Open: coverage stays unknown; outage intervals and richer coverage evidence.
- [x] P1.4 Automated migration, restart, DST, HTTP/MQTT ingestion and SQLite backup tests exist. Open: full deployment restore and physical-device validation; see TODO.md and docs/PERSISTENT_HISTORY.md.

### Phase 2 — Manufacturer abstraction (2.9.x)
Preceded by the upstream safety ports (W7H #39, single-hopper #29/#36, time/DST #30/#47, BLE relay
#60). PR-level detail and status live in TODO.md "Phase 2 delivery sequence".
Released in 2.9.0 (2026-12-04). The phase gate stays open until the owner's device test of 2.9.0 is recorded; see TODO.md.
- [x] P2.1 Core contracts in `petkit_local/core/`: identity and relationships, graded capabilities, command request/receipt/state, adapter Protocol and host; import-boundary test.
- [x] P2.2 Manufacturer-neutral history: PetKit reading map and identity literals move to `manufacturers/petkit/`; additive episode identity columns.
- [x] P2.3 One command-delivery path with receipts; actuator commands expire (ADR-0008); bounded command log, read-only API.
- [x] P2.4 Command evidence from `_reply`, D4S feed-id echo and `property/post` echo; W7H deep clean on top.
- [x] P2.5 Thin PetKit adapter wrapping existing lifecycle order; read-only `/api/v2` device, capability and command views.
- [x] P2.6 Separate smart home discovery from manufacturer logic: builders moved out of `ha/`, HA discovery pinned by a golden test. `IntegrationSink` and a `--no-ha` boot test deliberately not done (see TODO).
- [ ] P2.7 MCP server, Tier 1 (read-only diagnostics, local stdio). See section 19; needs no authentication change.

### Phase 3 — LocalPaw transition (2.10.x)
- [ ] P3.1 Reconcile vision, roadmap, ADRs, compatibility catalogue and contribution docs. Catalogue foundation: `docs/DEVICE_COMPATIBILITY.md`, kept in step with the code by a test.
- [ ] P3.2 Review standalone auth and public MQTT/API contracts; plan backward-compatible branding without changing package/add-on IDs or storage paths.
- [ ] P3.3 MCP server, Tier 2: local issue registry, protocol-gap detectors and coding-agent prompt generation, with injection and redaction fixtures; shares the redacted support bundle.
- [ ] P3.4 MCP server: authenticated HTTP transport and Tier 3 (allow-listed settings writes, out-of-band approval, audit, panel-only kill switch), per capability and only after hardware verification of its command path.

### Phase 4 — Petlibro (3.0.x)
- [ ] P4.1 Pin upstream and verify licences; synthetic broker/auth/port interoperability spike.
- [ ] P4.2 Implement bounded enrolment, credential protection, ACLs and network diagnostics.
- [ ] P4.3 Import Dockstream 2 handlers and fixtures; verify telemetry and supported controls.
- [ ] P4.4 Import One RFID handlers and fixtures; verify feed, schedules, clock, RFID, lid and safety.
- [ ] P4.5 Integrate shared history, command receipts, administration and HA discovery.
- [ ] P4.6 Run full regression, security, offline and hardware validation; document deployment and rollback.
- [ ] P4.7 Beta models opt-in only after capability tests; Polar disabled by default.

### Phase 5 — Sure Petcare
- [ ] P5.1 Review PetHubLocal, upstream collaboration, hub/child identity and cloud-assisted provisioning.
- [ ] P5.2 Implement initial hub-based devices only after separate approval and validation.

### Phase 6 — Tuya and generic protocols
- [ ] P6.1 Evaluate existing local libraries and model definitions; validate selected devices.

### Phase 7 — Open hardware and platform evolution
- [ ] P7.1 Specify ESPHome-compatible sensors and external measurement association.
- [ ] P7.2 Benchmark Python and evaluate incremental Rust migration only if justified.
- [ ] R1 Research app-free Petlibro provisioning separately; no release dependency.

No fixed delivery deadline. Suggested first approved branch: `feat/shared-device-history`; check existing branches and dirty worktree first.

## 13. Acceptance and test matrix
| ID | Scenario | Pass condition |
|---|---|---|
| H01 | History migration | Existing database and D4S summaries preserved; rollback tested |
| H02 | History integrity | Duplicate, late and corrected events handled; unknown remains unknown |
| H03 | History queries | Device/date/type filtering, pagination, coverage and retention verified |
| H04 | History restart | Durable readings and events survive restart and DST boundaries |
| A01 | Existing PetKit regression | No new failures; legacy API, IDs, protocol payloads and media unchanged |
| A02 | Mixed devices | Both brands connect concurrently; no cross-routing or topic leakage |
| A03 | Enroll new Petlibro | No HA broker restart or disconnect of existing devices; unauthorized clients rejected |
| A04 | WAN blocked | Priority devices reconnect after power cycle and report fresh telemetry locally |
| A05 | Feed command | Exactly one intended physical dispense; receipt reflects evidence; duplicate request does not dispense twice |
| A06 | Offline/expired command | No delayed dispense or retained actuator message |
| A07 | Clock/DST/reboot | No duplicate/skipped meal caused by correction; document observed limitations |
| A08 | HA outage | Local control and schedules remain available; discovery recovers without duplicates |
| A09 | Storage restart/migration | Stable IDs, history and schedules preserved; backup restore demonstrated |
| A10 | Security | ACL isolation, malformed packet handling, auth/CSRF tests, no credential leakage |
| A11 | UI freshness | Unknown/stale values distinct; unsupported controls absent; error recovery visible |
| A12 | Deployment/rollback | Standalone and supported HA mode install; documented rollback restores prior configuration |
| A13 | Polar/beta | Explicit opt-in; incomplete capabilities disabled; no unattended Polar schedule claims |

Unit: parsers, model detection, auth, capability validation, command transitions, normalization, clock boundaries. Integration: fake MQTT devices, HTTP heartbeat fallback, HA broker loss, simultaneous onboarding, packet fragmentation, reconnect storms, storage failure, migration. Hardware: record model, firmware, network topology, exact steps, observed behavior, logs redacted, result and date. Never substitute fixtures for physical safety validation. Run soak test (suggest 48–72 hours) with supervised feeding and WAN blocked; report actual duration and anomalies. Release status per test: not run/pass/fail/blocked. Hardware absence blocks hardware-validated release, not fixture-only development.

## 14. Coding-agent execution contract
Start by reading this document and repository AGENTS.md. Do not treat proposed paths or APIs as verified. Produce a baseline report, concrete file map, test results, dependency/licence inventory, and implementation plan before invasive changes. Work in small commits on feature branch; do not push, release, change router configuration or operate physical actuators without owner approval. Do not rewrite working PetKit logic merely for symmetry. Preserve upstream attribution. If broker spike fails, choose isolated topology with rationale rather than forcing shared broker. If tests fail, report and fix or stop; do not weaken assertions. Ask for hardware access only when needed. Use synthetic fixtures first. Never fabricate results or claim support without evidence.

For every phase return: changed files, design decisions, tests run and results, known regressions, security/safety concerns, unresolved questions, next steps and rollback. Maintain docs/compatibility.md, docs/adr/, docs/protocols/petlibro.md, THIRD_PARTY.md and migration guide (adapt to existing conventions). Phase 1 gate: H01–H04 and applicable A01/A09/A11 regression checks pass. Phase 4 definition of done: A01–A12 pass for priority scope, A13 enforced, licences preserved, documentation complete, owner approves release. If hardware unavailable label build experimental and explicitly list blocked tests.

## 15. Ready-to-paste agent kickoff
You are evolving the existing LocalPaw (formerly PetKit Home) repository into a local-first interoperability bridge, not a competing smart home application. Start with Phase 0 only. Inspect the local repository at /Users/eduardoribeiro/Developer/Personal/petkit-local, AGENTS.md, ARCHITECTURE.md, TODO.md, docs/PERSISTENT_HISTORY.md, all relevant docs and prior specifications. Verify actual HEAD, working tree, version and remotes; preserve user changes. Run safe automated baseline tests. Report executive summary, repository baseline, documentation reconciliation, actual architecture with file/symbol references, gap analysis, risk register, proposed ADRs, file-level Phase 1 plan, PR sequence, blockers and next action. Obtain approval before invasive implementation. First implementation is shared device history, not Petlibro. Preserve existing PetKit behaviour, data and HA identifiers. Do not migrate to Rust, rewrite frontend, rename packages, push, publish, change network settings or operate physical devices. Future Petlibro work must retain the detailed requirements in this specification. Report actual evidence and blockers; never invent successful tests.

## 16. Open decisions and limitations
Owner must confirm hardware availability, deployment topology, beta scope and branding. LocalPaw name availability is unverified. Shared broker, exact paths, schema, API and release numbers remain proposals. No repository modifications, benchmarks, test execution or physical validation were performed for this revision. Local Mac files beyond the supplied specifications were not inspected. Verify upstream drift and asset rights. Existing browser progress from v1 is not automatically migrated because task IDs and gates have changed.

## 17. Future ecosystem research and compatibility catalogue
Sure Petcare: https://github.com/PetHubLocal/pethublocal and https://pethublocal.github.io/ — investigate local cloud replacement, hub/child devices, credentials, firmware and cloud-assisted provisioning; verify licence at pinned SHA and collaborate upstream. Tuya: https://github.com/make-all/tuya-local and https://github.com/jasonacox/tinytuya — prefer existing local protocol support, distinguish commercial brand from underlying protocol, model and firmware. Research Whisker, CATLINK, Neakasa, PetSafe, Petivity, Xiaomi, Petoneer, Popur and other brands; cloud API access is not proof of local communication. No implementation commitment yet.

Catalogue per model/hardware/firmware/capability: protocol, authentication, setup, runtime, limitations, evidence, validation and safety. Proposed locality: L0 cloud runtime, L1 hybrid, L2 local runtime/cloud setup, L3 fully local; L4 open hardware/firmware is an additional openness dimension, not proof of local runtime. Track both separately. Do not insert LocalPaw as mandatory middleware for devices already working through Zigbee2MQTT or ESPHome.

Open hardware: ESPHome-compatible load cells, fountain/hopper/bowl scales, pet scales and leak sensors; preserve provenance and distinguish weight loss from consumption, internal food movement and evaporation. Rust: benchmark memory, throughput, latency, reliability and deployment constraints before deciding; retain protocol fixtures and rollback.

## 18. Documentation and governance
Maintain current ARCHITECTURE.md separately from proposed ARCHITECTURE_V2.md. Reconcile VISION.md, ROADMAP.md, MANUFACTURER_ADAPTERS.md, DEVICE_CAPABILITIES.md, DEVICE_COMPATIBILITY.md, SAFETY.md, SECURITY.md, MIGRATION.md, PERSISTENT_HISTORY.md, ADRs and research notes with existing files; avoid duplication. Preserve AGENTS.md and upstream attribution. Do not rename remote repository, add-on slug, Docker images, package namespace, MQTT topics or storage paths without approved migration. Do not create remote issues or releases without approval. Use small reviewable PRs and report actual test results, risks and rollback at every gate.

## 19. Agent access (MCP server)
Proposed, not implemented; see [MCP_SERVER.md](MCP_SERVER.md) and ADR-0010. An optional MCP server is an integration-layer consumer, like Home Assistant and `/api/v2`: it reads shared contracts, never PetKit payloads, and adds no way to send a device frame. Tier 1: read-only diagnostics over a local stdio process (devices, receipts, history, diagnostics, protocol-gap and stuck-command candidates). Tier 2: a local issue registry that links evidence and generates coding-agent prompts as local drafts. Tier 3: allow-listed settings writes through the existing command path, dry run first, approved out of band by a human, audited, with a panel-only kill switch; actuators off by default. Never exposed: proxy/capture toggles, patchers, firmware/OTA, provisioning, pairing, credentials, raw commands, cloud fetches. Device-originated text is untrusted input to the agent. Network-reachable MCP waits for the Phase 3 standalone authentication gate.
