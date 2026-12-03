# OpenPaw — Master Engineering, Architecture and Implementation Brief

## 1. Your role

Act as the principal software architect, senior software engineer, open-source maintainer, security engineer and technical documentation owner for this project.

You are responsible for evolving an existing, functioning open-source project into a sustainable, manufacturer-independent, local-first interoperability platform for smart pet devices.

You are not starting a greenfield project.

Your responsibility is to understand, preserve, improve and progressively evolve the existing implementation, while establishing the architectural foundations necessary for its long-term vision.

Approach this as an incremental engineering programme rather than a single large refactoring exercise.

## 2. Repository and working environment

The local repository is located at:

`/Users/eduardoribeiro/Developer/Personal/petkit-local`

The current GitHub repository is:

https://github.com/eduardoribeiro/petkit-home

The original upstream project is:

https://github.com/alex-so-3/petkit-local

The last known repository baseline at the time this brief was prepared was:

- Release: 2.6.0
- Commit: `3fb38923a445eec0ef577b95fe4187293260dbe0`
- Date: 3 December 2026

These are reference values only. Verify the actual local and remote repository state before making decisions.

The local repository may contain newer commits, uncommitted changes, additional documentation or work not yet published to GitHub.

Do not overwrite, discard, reset, stash or otherwise modify existing user changes without explicit approval.

## 3. Mandatory documentation discovery

Before implementing anything, recursively inspect the existing documentation, particularly:

- `AGENTS.md`
- `README.md`
- `ARCHITECTURE.md`
- `TODO.md`
- Existing changelog and release documentation
- All relevant files under `docs/`
- `docs/PERSISTENT_HISTORY.md`
- `docs/CLOUD_REFERENCE_INVENTORY.md`
- Existing deployment, provisioning and protocol documentation
- Existing device-specific documentation
- Existing test documentation

The `docs/` directory also contains previously generated architectural and implementation proposals:

- `PETKIT_MULTI_BRAND_SPEC.md`
- `PetKit_Multi_Brand_Interactive.html`

Read both documents in full.

The HTML document is a human-facing interactive implementation specification. Extract its substantive content, including architecture decisions, implementation phases, acceptance criteria, limitations and open questions.

Do not execute embedded scripts merely to inspect its contents.

These documents describe the earlier PetKit and Petlibro integration proposal. They remain relevant but must be reconciled with the updated project vision defined in this brief.

Do not blindly implement their proposed architecture.

Treat documentation as follows:

1. Existing implementation and verified protocol evidence establish current behaviour.
2. Existing AGENTS.md instructions establish repository-specific engineering constraints.
3. This brief establishes the updated product vision and implementation priorities.
4. Earlier specifications provide proposed architecture and research.
5. Where these conflict, document the conflict and resolve it explicitly rather than silently selecting one interpretation.

Preserve useful existing documentation and avoid unnecessary duplication.

## 4. Updated product vision

The project is evolving beyond PetKit Home.

The proposed new project identity is **OpenPaw**.

OpenPaw is an open-source, local-first interoperability platform for smart pet devices.

Its mission is to free connected pet devices from proprietary cloud dependencies and manufacturer-specific ecosystems, making them first-class citizens of the open-source smart home.

The project's positioning is:

**Open devices. Open homes.**

OpenPaw should become the missing link between smart pet devices and open-source home automation platforms.

Conceptually, it should serve a role similar to Zigbee2MQTT, ESPHome or Homebridge, but specialised in smart pet devices and their unique requirements.

The project is not intended to become another proprietary smart home ecosystem.

It is not intended to replace Home Assistant.

It is not intended to become another consumer-facing mobile application.

Its fundamental architectural principle is:

**OpenPaw owns device connectivity and interoperability. The user's chosen smart home platform owns the experience.**

Home Assistant is the primary integration target, but must not become a mandatory runtime dependency.

Other open-source platforms, including openHAB, ioBroker, Node-RED and generic MQTT consumers, should be able to integrate through documented interfaces.

## 5. Product principles

Every architectural and implementation decision must respect the following principles.

### Local first

Devices should operate without mandatory manufacturer cloud access wherever technically possible.

Distinguish between cloud-independent runtime and cloud-independent initial provisioning.

Do not describe a device as fully local if it requires a manufacturer account or cloud service during setup.

### Manufacturer independence

Commercial manufacturers must not define the boundaries of the shared architecture.

The platform must accommodate multiple manufacturers, communication protocols, device categories, hardware revisions and firmware versions.

### Open interoperability

Prefer documented, established interfaces and standards over proprietary integration mechanisms.

MQTT should be a primary interoperability interface.

REST APIs and WebSockets may provide additional administration and integration functionality.

Evaluate Matter only where the relevant device types and capabilities can be represented appropriately.

### Community first

The project must remain accessible to contributors, maintainers and users.

Prefer documented protocols, reproducible tests, transparent compatibility information and upstream collaboration.

Do not unnecessarily duplicate existing open-source projects.

### Safety first

Smart pet devices can directly affect animal welfare.

Reliability, command safety, accurate state reporting and preservation of device-native safety mechanisms are more important than convenience or feature completeness.

### Evidence-based implementation

Never invent device behaviour, protocol meanings, telemetry values or compatibility claims.

Distinguish verified observations from inferred behaviour and experimental hypotheses.

### Backward compatibility

Existing users must not lose devices, configuration, historical data, Home Assistant entities, schedules or functionality as a consequence of the architectural evolution.

## 6. Scope of the platform

OpenPaw should own:

- Device provisioning and local adoption.
- Manufacturer cloud emulation.
- Local device authentication.
- Protocol translation.
- Device discovery and registration.
- Device capabilities and supported operations.
- Device state and availability.
- Device-specific safety and command validation.
- Device events and readings.
- Durable device history where necessary.
- Manufacturer-specific firmware patching.
- Device diagnostics.
- Device-native schedules and configuration.
- Camera and media connectivity.
- Open integration interfaces.
- Optional open hardware extensions.

OpenPaw should not attempt to own:

- A general-purpose home automation engine.
- A replacement for Home Assistant.
- A standalone consumer mobile application.
- A proprietary remote-access cloud.
- General-purpose household dashboards.
- A competing notification ecosystem.
- Voice assistant infrastructure.
- Unnecessary duplication of existing smart home capabilities.

The existing web interface should evolve into a useful administration, provisioning, configuration, history and diagnostics console.

It should not become a competing smart home frontend.

## 7. Existing implementation preservation

The repository already contains significant functionality that must be preserved.

Inspect and document the actual implementation of:

- HTTP cloud emulation.
- Device-facing MQTT broker.
- Manufacturer-specific MQTT authentication.
- HTTP and MQTT device communication.
- Device registration and persistent identity.
- Device command routing.
- HTTP heartbeat command delivery.
- Device capability definitions.
- Event decoding and ingestion.
- SQLite event persistence.
- D4S feeding history and per-hopper statistics.
- Device state and telemetry.
- Home Assistant MQTT discovery.
- Home Assistant command processing.
- BLE accessories and parent-device relationships.
- Camera streaming.
- Media decryption, remuxing and retention.
- go2rtc and FFmpeg integration.
- Firmware patching and provisioning.
- Proxy and cloud-assisted functionality.
- Web administration panel.
- Persistent diagnostics.
- Docker and Home Assistant add-on deployment.
- Existing automated tests and CI/CD workflows.

Do not assume these components are poorly designed simply because they are PetKit-specific.

Identify what can be reused, what needs an abstraction boundary, and what should remain manufacturer-specific.

Preserve protocol invariants documented in AGENTS.md and ARCHITECTURE.md.

Pay particular attention to:

- MQTT and HTTP heartbeat command-delivery behaviour.
- Device connection and session state.
- Aliyun-style authentication.
- Device-specific response payloads.
- Model-specific event namespaces.
- BLE relay behaviour.
- Device-specific safety checks.
- Camera and media pipeline compatibility.

Do not perform broad changes to these areas without regression evidence.

## 8. Manufacturer and ecosystem strategy

The long-term platform must support multiple manufacturers and multiple underlying protocols.

However, manufacturer support must be introduced incrementally.

### 8.1 PetKit

PetKit is the existing foundation.

Preserve all existing supported models and functionality.

Continue improving model-specific telemetry, history, diagnostics and compatibility.

Relevant existing models include:

- D4S Fresh Element Gemini.
- D4SH YumShare Dual-Hopper.
- T4 Pura Max.
- T5 Purobot Max Pro 2.
- T6 Ultra.
- W7H EverSweet Ultra AI.
- CTW3 EverSweet Max Cordless.
- Other models and accessories already documented in the repository.

Verify actual model identifiers, firmware versions and support status from the repository.

Do not promote experimental models to supported status without evidence.

### 8.2 Petlibro

Petlibro is the next manufacturer to implement after the shared architectural foundations are established.

Upstream reference:

https://github.com/smcneece/petlibro-local

Review its current implementation, licence, documentation, supported devices, networking requirements and protocol behaviour.

Previously identified implementation characteristics include:

- Python asynchronous server.
- MQTT-based device communication.
- Mosquitto broker.
- Device credential capture and enrolment.
- DNS redirection and, in some cases, destination NAT.
- Manufacturer cloud assistance during initial Wi-Fi setup.
- Home Assistant integration.
- Device-specific schedule and clock behaviour.

Verify these against the pinned upstream commit.

Initial implementation candidates:

1. Dockstream 2.
2. One RFID feeder.

Additional devices should follow only after the initial integration is stable.

Do not assume that Petlibro and PetKit can safely share a device-facing broker.

Prove compatibility experimentally.

If necessary, operate separate manufacturer-specific listeners or brokers behind a common application lifecycle.

Do not stop or interfere with an existing Home Assistant MQTT broker.

Avoid broker restarts that may interrupt device schedules or reset device clocks.

### 8.3 Sure Petcare

Sure Petcare is the proposed third manufacturer.

Upstream reference:

https://github.com/PetHubLocal/pethublocal

Documentation:

https://pethublocal.github.io/

This project is particularly relevant because it already implements local replacement of the Sure Petcare cloud ecosystem.

Investigate its:

- Hub-based architecture.
- Parent and child device relationships.
- Authentication.
- Device provisioning.
- MQTT communication.
- Firmware dependencies.
- Cloud-assisted setup requirements.
- Device capabilities.
- Licence and contribution opportunities.

Potential device categories include:

- Microchip feeders.
- Pet doors.
- Cat flaps.
- Smart water bowls.
- Pet presence and access events.

Sure Petcare should influence the architectural design now, particularly the representation of hubs and child devices.

Do not implement it during the initial PetKit foundation milestone.

Prefer collaboration with upstream maintainers over unnecessary duplication.

### 8.4 Tuya and generic device protocols

Tuya is not simply another commercial manufacturer.

It is an underlying IoT ecosystem used by many commercial brands.

Relevant reference projects include:

- https://github.com/make-all/tuya-local
- https://github.com/jasonacox/tinytuya
- https://github.com/rospogrigio/localtuya
- https://github.com/tuya-cloudcutter/tuya-cloudcutter
- https://github.com/openshwprojects/OpenBK7231T_App

Investigate existing local communication options before attempting cloud replacement.

The eventual architecture should distinguish:

- Commercial manufacturer.
- Device model.
- Hardware revision.
- Firmware version.
- Underlying protocol.
- Authentication mechanism.
- Supported capabilities.
- Locality and provisioning requirements.

A Tuya-based device should ideally be supported through a reusable protocol adapter and model-specific definitions.

Do not assume all devices from a commercial brand use the same underlying protocol.

### 8.5 Additional manufacturer research

Maintain a research backlog covering:

- Whisker / Litter-Robot.
- CATLINK.
- Neakasa.
- PetSafe.
- Purina Petivity.
- Xiaomi / Mijia.
- Petoneer.
- Homerunpet.
- PetSnowy.
- Popur.
- WOPET.
- HoneyGuaridan.
- Furbulous.
- PET MARVEL.
- Other relevant smart pet device manufacturers.

Potential research references:

- https://github.com/hasscc/catlink
- https://github.com/dcmeglio/homeassistant-petsafe
- https://github.com/roquerodrigo/neakasa-litterbox-sdk
- https://github.com/roquerodrigo/ha-neakasa-litterbox
- https://github.com/dallin-c/ha-petivity
- https://github.com/BookCatKid/pypopur

Verify repository availability, licence, activity and technical relevance.

Do not assume an existing cloud API integration provides local device communication.

Classify research findings as:

- Existing local cloud replacement.
- Existing local device protocol.
- Existing firmware replacement.
- Reverse-engineered cloud API.
- Proprietary protocol requiring investigation.
- Third-party or white-label IoT platform.
- Unverified.

Do not expand implementation scope simply because additional manufacturers have been identified.

## 9. Target architecture

Use an incremental modular-monolith architecture.

Retain Python for the current development programme.

The target logical architecture should contain:

### Shared core

Responsible for:

- Device identity.
- Device registry.
- Device relationships.
- Capabilities.
- Normalised state.
- Readings.
- Events.
- Command lifecycle.
- Availability.
- History.
- Persistence contracts.
- Safety policies.
- Diagnostics.
- Adapter lifecycle.

### Manufacturer adapters

Responsible for:

- Manufacturer-specific authentication.
- Protocol interpretation.
- Device-specific communication.
- Device provisioning.
- Cloud emulation.
- Firmware-specific behaviour.
- Mapping native state into shared capabilities.
- Mapping shared commands into native device operations.
- Manufacturer-specific safety constraints.

### Reusable protocol infrastructure

Where compatibility is demonstrated, provide reusable components for:

- MQTT.
- HTTP and HTTPS.
- BLE.
- Hub-based communication.
- Tuya LAN.
- Generic MQTT devices.
- Firmware bridges.

Do not force unrelated manufacturer protocols into a shared implementation merely because they use the same transport.

### Integration layer

Responsible for:

- Home Assistant MQTT discovery.
- Manufacturer-independent MQTT state and commands.
- Documented REST APIs.
- WebSocket events where appropriate.
- Other open-source smart home integrations.

The integration layer should depend on shared capabilities rather than directly interpreting manufacturer-specific payloads.

### Administration console

Responsible for:

- Device adoption.
- Provisioning.
- Device configuration.
- Diagnostics.
- Locality information.
- Device history.
- Firmware and compatibility information.
- Integration configuration.

### Open hardware layer

Future support for:

- ESPHome-compatible devices.
- Generic MQTT sensors.
- Community firmware.
- Open hardware accessories.

Avoid unnecessary middleware for devices already well supported directly by existing open-source smart home integrations.

## 10. Dependency boundaries

The shared core must not depend on PetKit, Petlibro, Sure Petcare or Tuya implementation modules.

Manufacturer adapters may depend on the shared core.

Integration modules should depend on shared device contracts.

Manufacturer-specific payload interpretation must not leak into generic persistence, analytics or Home Assistant integration where avoidable.

Do not create abstractions that simply reproduce PetKit-specific concepts under generic names.

Avoid circular dependencies.

Use dependency injection where useful, but do not introduce a heavyweight dependency injection framework without justification.

Prefer small interfaces, typed contracts and explicit ownership.

## 11. Proposed repository evolution

The following is an illustrative target, not a mandatory immediate file structure:

```text
addon/
  petkit_local/
    core/
      identity.py
      capabilities.py
      registry.py
      events.py
      readings.py
      commands.py
      history.py
      safety.py
      adapters.py

    manufacturers/
      petkit/
        adapter.py
      petlibro/
        adapter.py
      surepetcare/
      tuya/

    integrations/
      home_assistant/
      mqtt/

    devices/
    events/
    mqtt/
    http/
    ha/
    media/
    patchers/
    web/

  tests/
```

Inspect existing modules before introducing new ones.

Reuse existing abstractions where they already satisfy the intended contracts.

Do not create empty packages for future manufacturers.

Do not duplicate persistence, event processing or device registry implementations.

Do not perform a global package rename during the first implementation phase.

The internal Python namespace may remain `petkit_local` until a safe migration is planned.

## 12. Device identity and registry

Introduce a stable manufacturer-independent identity model.

It should be able to represent:

- Manufacturer identifier.
- Native device identifier.
- Model identifier.
- Hardware revision.
- Firmware version.
- Device category.
- Stable internal identifier.
- User-facing device name.
- Parent or hub relationship.
- Child devices and accessories.
- Device channels and components.
- Availability.
- Supported capabilities.
- Locality classification.

Examples of relationships that must be supported:

- Dual-hopper feeder with independently addressable hoppers.
- PetKit feeder with a linked BLE fountain.
- Sure Petcare hub with multiple child devices.
- RFID feeder with multiple pet identities.
- External weight sensor associated with a feeder or fountain.

Avoid assuming every device has a globally unique serial number across manufacturers.

Use namespaced internal identities.

Preserve existing external identifiers and Home Assistant unique IDs.

Any migration must be backward compatible and tested.

## 13. Common capability model

Define capabilities independently of manufacturers.

Capabilities should distinguish:

- Readable state.
- Writable configuration.
- Executable commands.
- Reported events.
- Historical readings.
- Availability.
- Constraints.
- Units.
- Supported ranges.
- Device channels.
- Evidence and support status.

Illustrative feeder capabilities:

- `food.dispense`
- `food.level`
- `feeding.schedule`
- `feeding.completed`
- `food.consumption`
- `device.battery`
- `device.child_lock`

Illustrative fountain capabilities:

- `water.level`
- `water.consumption`
- `water.refill`
- `water.change`
- `pump.mode`
- `filter.remaining`
- `device.battery`

Illustrative litter-box capabilities:

- `litter.level`
- `litter.clean`
- `litter.visit`
- `litter.weight`
- `waste.level`
- `safety.occupancy`
- `consumable.remaining`

Illustrative pet-door capabilities:

- `door.lock`
- `door.mode`
- `pet.entry`
- `pet.exit`
- `pet.presence`
- `access.schedule`

Illustrative sensor capabilities:

- `weight.measurement`
- `temperature.measurement`
- `humidity.measurement`
- `water.leak`

These names are proposals.

Review existing capability definitions before finalising the public vocabulary.

Do not expose unsupported capabilities simply to make devices appear consistent.

Manufacturer-specific extensions should remain possible.

## 14. Normalised events and readings

Define shared contracts for device events and timestamped readings.

An event should be capable of representing:

- Stable event identity.
- Device identity.
- Event type.
- Device channel or component.
- Event occurrence time.
- Event receipt time.
- Timestamp source and confidence.
- Manufacturer-specific source code.
- Source transport.
- Payload or normalised attributes.
- Units where applicable.
- Provenance.
- Correlation identifiers.
- Deduplication information.
- Correction or revision information.
- Evidence quality.

A reading should be capable of representing:

- Device identity.
- Capability or measurement identifier.
- Timestamp.
- Value.
- Unit.
- Source.
- Measurement quality.
- Whether the value is measured, reported, derived or estimated.
- Freshness.
- Associated device channel.

Unknown values must remain unknown.

Do not convert missing values into zero.

Do not treat estimated consumable lifetime as a directly measured value.

Do not convert portions into grams unless a verified conversion or actual measurement exists.

Do not infer water consumption from an unsupported device.

Do not attribute activity to a specific pet without reliable identification evidence.

## 15. Immediate implementation priority: shared device history

The first implementation milestone is to complete the existing shared device history work.

The current repository already contains initial durable D4S feeding history, a Timeline interface and persistent diagnostics.

The existing TODO.md identifies unfinished work involving:

- Shared device event history.
- Timestamped readings.
- Device and date filtering.
- Durable historical projections.
- Retention independent of raw-event retention.
- Database upgrades.
- Corrections and duplicate reports.
- Device restart and service restart behaviour.
- Feeder, fountain and litter-box statistics.
- Historical coverage information.

Implement this work using manufacturer-independent contracts where justified.

PetKit should be the first consumer of these contracts.

### Required event coverage

Where supported by verified model-specific evidence:

Feeder events:

- Completed dispensing.
- Failed or interrupted dispensing.
- Feeding requests.
- Scheduled feeding plans.
- Eating episodes.
- Food-related device errors.

Litter-box events:

- Toilet visits.
- Cleaning events.
- Errors.
- Calibration events.
- Waste and consumable-related reports.

Fountain events:

- Drinking events.
- Cleaning events.
- Refill events.
- Water-change events.
- Device and pump errors.

Only implement event types that can be supported by evidence.

### Required reading coverage

Where available:

- Food level.
- Water level.
- Litter level.
- Waste level.
- Battery level.
- Device uptime.
- Filter remaining lifetime.
- N50/N60 remaining lifetime.
- Weight measurements.
- Other documented device readings.

Preserve the distinction between measured values, device-reported values and locally calculated estimates.

### Persistence requirements

- Preserve existing databases and historical records.
- Preserve existing D4S feeding summaries.
- Use transactional migrations.
- Support safe restart and recovery.
- Handle late events.
- Handle duplicate events.
- Handle corrected events.
- Preserve relevant history independently of raw-event pruning.
- Backfill only data that actually exists.
- Record incomplete historical coverage.
- Respect user-configured retention.
- Handle local time and daylight-saving boundaries.
- Provide safe backup and restore guidance.
- Avoid unbounded database growth.

Review the existing SQLite implementation before introducing additional tables or databases.

Prefer extending the existing persistence architecture over duplicating it.

### Timeline and API requirements

Extend the existing Timeline and history API to support:

- Device filtering.
- Date-range filtering.
- Event-type filtering.
- Reading-type filtering where appropriate.
- Device category filtering where useful.
- Pagination.
- Timestamp and provenance information.
- Historical coverage indicators.

Preserve existing API compatibility where possible.

Do not undertake a complete frontend rewrite.

## 16. Command lifecycle and safety

Separate commands from observed device events.

A command lifecycle may include:

- Requested.
- Validated.
- Rejected.
- Queued.
- Dispatched.
- Acknowledged.
- Completed.
- Failed.
- Expired.
- Cancelled.
- Outcome unknown.

The final contract should reflect what can actually be observed for each device.

An acknowledged command is not necessarily a completed action.

A scheduled meal is not evidence that food was dispensed.

A queued cleaning request is not evidence that a litter box completed cleaning.

Requirements:

- Do not blindly retry ambiguous feeding commands.
- Do not replay expired commands.
- Do not retain unsafe executable commands in MQTT.
- Do not bypass device-native safety mechanisms.
- Do not initiate litter cleaning when required occupancy safety state is unknown or stale.
- Do not interpret stale readings as current.
- Preserve autonomous device operation.
- Validate command parameters against model-specific constraints.
- Record uncertain outcomes explicitly.
- Preserve device-native feeding schedules.
- Handle restart and reconnect behaviour safely.

Use automated tests and protocol fixtures.

Physical device tests that can dispense food, move mechanisms, change schedules or affect animal welfare require explicit user approval and appropriate supervision.

## 17. MQTT architecture

Distinguish clearly between:

1. Manufacturer-facing device communication.
2. OpenPaw-facing internal event and command processing.
3. Smart-home-facing MQTT integration.

These are separate responsibilities.

The current PetKit broker should be preserved until alternatives have been validated.

Investigate whether PetKit and Petlibro can share broker infrastructure without weakening authentication or changing protocol behaviour.

If sharing is not appropriate, support separate brokers or listeners.

Requirements:

- No interference with existing Home Assistant MQTT infrastructure.
- Explicit port and listener configuration.
- Support for network isolation.
- Manufacturer-specific authentication.
- Appropriate topic access controls.
- No credential leakage.
- No unauthorised device enrolment.
- No automatic trust of arbitrary incoming connections.
- No unsafe retained commands.
- Correct reconnect and session handling.
- Clear availability semantics.
- Safe handling of duplicate messages.

Do not change existing Home Assistant topics or unique IDs without a documented migration.

Any new public MQTT interface should be versioned and documented.

## 18. Provisioning architecture

Future provisioning should be manufacturer-aware.

The common workflow should be able to represent:

1. Manufacturer selection or discovery.
2. Device model identification.
3. Supported provisioning methods.
4. Network and authentication requirements.
5. Local adoption.
6. Credential enrolment.
7. Device verification.
8. Capability discovery.
9. Locality verification.
10. Smart home integration.

Support different provisioning methods without forcing them into one implementation.

Examples include:

- Existing PetKit firmware patching.
- Existing PetKit cloud-assisted workflows.
- Petlibro DNS redirection.
- Petlibro network redirection.
- Explicit MQTT credential enrolment.
- Hub-based device adoption.
- Tuya local-key provisioning.
- Generic MQTT registration.

Do not claim cloud-free factory-reset provisioning where only cloud-independent runtime has been demonstrated.

Do not automatically modify router configuration, DNS, firewall rules or physical devices without approval.

## 19. Home Assistant and open smart home integration

Preserve existing Home Assistant compatibility.

The eventual integration should be driven by shared capabilities and device definitions.

Requirements:

- Stable device identifiers.
- Stable entity unique IDs.
- Correct device and parent-device relationships.
- Appropriate device classes.
- Appropriate units.
- Correct state classes.
- Availability reporting.
- Correct command semantics.
- Supported capabilities only.
- Correct handling of unknown and unavailable state.
- No unnecessary duplicate entities.
- No breaking migration of existing installations.

Expose generic integration interfaces that can be consumed without Home Assistant.

Document MQTT topics, payload schemas, discovery behaviour and command semantics.

Home Assistant should remain the primary integration target, but not a required application dependency.

Validate interoperability with generic MQTT clients before claiming support for additional home automation platforms.

## 20. Device compatibility catalogue

Establish the foundations for a community-maintained device compatibility catalogue.

Each device entry should eventually record:

- Commercial manufacturer.
- Model name.
- Native model identifier.
- Hardware revision.
- Tested firmware versions.
- Device category.
- Protocol.
- Authentication mechanism.
- Supported capabilities.
- Unsupported capabilities.
- Experimental capabilities.
- Provisioning requirements.
- Local runtime requirements.
- Required modifications.
- Known issues.
- Safety limitations.
- Hardware validation status.
- Evidence sources.
- Upstream project references.

Use a locality classification:

- L0: Manufacturer cloud required during normal operation.
- L1: Hybrid local and cloud operation.
- L2: Local runtime with cloud-assisted provisioning.
- L3: Fully local provisioning and operation.
- L4: Open hardware or open firmware implementation.

Treat this classification as a proposed framework and refine it if necessary.

Record hardware and firmware openness separately from operational locality where useful.

Never assign compatibility or locality levels based solely on a manufacturer's marketing claims.

## 21. Future open hardware programme

The long-term project may include open-source hardware under the proposed OpenPaw Sense identity.

Potential hardware includes:

- Fountain weight sensors.
- Food hopper weight sensors.
- Independent feeding bowl scales.
- Pet weighing platforms.
- RFID accessories.
- Leak sensors.
- Environmental sensors.
- Community-designed 3D-printable accessories.

Prefer ESPHome and established open hardware ecosystems for initial prototypes.

Potential hardware building blocks include ESP32-compatible controllers, load cells and suitable measurement electronics.

The platform should be capable of associating external measurements with existing smart pet devices.

For example, a generic fountain scale could provide water-level measurements for a fountain that does not expose reliable native water-level telemetry.

Preserve measurement provenance.

Do not treat a decrease in fountain weight as proven pet water consumption without accounting for other causes.

Do not infer food consumption from total feeder weight when the measurement cannot distinguish internal food movement.

Do not implement hardware firmware or design physical products during the current milestone.

Document the future requirements only.

## 22. Rust migration strategy

Do not migrate the project to Rust during the current development programme.

Rust remains a potential future architectural decision.

Before proposing migration, establish:

- Stable manufacturer adapter contracts.
- Stable device capability contracts.
- Reproducible protocol fixtures.
- Performance benchmarks.
- Memory usage measurements.
- Concurrency and reliability measurements.
- Deployment constraints.
- Existing Python bottlenecks.
- Compatibility requirements.
- A migration and rollback strategy.

Evaluate whether Rust would provide measurable benefits.

Consider incremental replacement of specific components before a complete rewrite.

Do not assume that changing programming language will automatically improve reliability.

Retain existing FFmpeg and go2rtc functionality where appropriate.

## 23. Security and privacy

Review the existing security architecture and document risks.

Particular attention should be given to:

- Standalone administration authentication.
- Home Assistant ingress authentication boundaries.
- MQTT authentication and authorisation.
- Device credential storage.
- Secret handling.
- Log redaction.
- Cloud proxy data.
- Uploaded device logs.
- Camera and media access.
- Network listener exposure.
- Device enrolment.
- Backup contents.
- Firmware patching.
- Dependency security.
- API access control.

Never commit credentials, tokens, private keys or sensitive captures.

Do not expose raw credentials through administration APIs.

Use sanitised fixtures and logs.

Do not send device data to external services without explicit authorisation.

Keep local-only functionality local.

Security improvements must be proportionate and must not break existing device communication without a documented migration.

## 24. Licensing and upstream collaboration

Inspect the actual licences of the current repository and every proposed upstream dependency.

Preserve existing copyright notices and attribution.

The existing PetKit-derived project has previously been identified as GPL-3.0 licensed.

Petlibro Local and PetHubLocal have previously been identified as MIT-licensed projects.

Verify these findings against the actual pinned source revisions.

Document:

- Upstream repository.
- Commit SHA.
- Licence.
- Files or components reused.
- Required notices.
- Modifications.
- Upstream contribution opportunities.

Review the licensing of bundled media, images, audio, firmware and other assets separately.

Do not assume all repository assets have the same licence.

Do not remove original contributor attribution during rebranding.

Prefer contributing reusable fixes upstream when practical.

## 25. Rebranding strategy

OpenPaw is the proposed new project name.

The proposed tagline is:

**Open devices. Open homes.**

The name is a working identity until trademark, domain, package namespace and repository availability have been reviewed.

Potential logical component names:

- OpenPaw Core.
- OpenPaw Connect.
- OpenPaw Sense.
- OpenPaw Lab.

These are not required to become separate products or repositories.

Avoid unnecessary product fragmentation.

Initially, rebranding should focus on:

- Project vision.
- README.
- Documentation.
- User-facing descriptions.
- Future architecture references.

Do not immediately rename:

- Python packages.
- Home Assistant add-on identifiers.
- Docker image identifiers.
- MQTT topics.
- Persistent storage paths.
- Existing device identifiers.
- Home Assistant entity unique IDs.

Create a backward-compatible migration plan before changing these.

Do not rename the GitHub repository, create an organisation, register domains or publish packages without explicit approval.

## 26. Documentation architecture

Reconcile the existing documentation with the updated vision.

Proposed documentation structure:

```text
docs/
  VISION.md
  ROADMAP.md
  ARCHITECTURE_V2.md
  MANUFACTURER_ADAPTERS.md
  DEVICE_CAPABILITIES.md
  DEVICE_COMPATIBILITY.md
  SAFETY.md
  SECURITY.md
  MIGRATION.md
  PERSISTENT_HISTORY.md

  research/
    PETLIBRO.md
    SURE_PETCARE.md
    TUYA.md
    MANUFACTURER_LANDSCAPE.md

  adr/
```

This structure is illustrative.

Do not create documents that duplicate existing authoritative information.

Where existing documents already cover a topic, extend or reorganise them carefully.

Maintain a clear distinction between:

- Current implementation.
- Accepted architectural decisions.
- Proposed architectural decisions.
- Future vision.
- Research findings.
- Experimental behaviour.
- Hardware-verified behaviour.

Use Architecture Decision Records for significant decisions.

Each ADR should contain:

- Context.
- Problem.
- Considered alternatives.
- Decision.
- Rationale.
- Consequences.
- Compatibility implications.
- Validation requirements.
- Status.

Update AGENTS.md only after understanding its existing repository-specific instructions.

Do not replace it wholesale.

## 27. Engineering quality requirements

Follow the repository's existing conventions and tooling.

Prefer:

- Small, focused pull requests.
- Explicit type contracts.
- Clear module boundaries.
- Minimal dependencies.
- Testable functions.
- Structured error handling.
- Backward-compatible migrations.
- Reproducible fixtures.
- Clear documentation.
- Evidence-based device support.

Avoid:

- Speculative abstractions.
- Large unrelated refactors.
- Premature optimisation.
- Unnecessary frameworks.
- Microservices.
- Duplicated implementations.
- Silent behavioural changes.
- Suppressing failing tests.
- Fabricated test results.
- Unverified compatibility claims.

Do not delete existing tests merely because they fail after a change.

Understand and resolve the regression.

## 28. Testing strategy

Establish the existing automated test baseline before implementing changes.

Inspect CI workflows and documented test commands.

Use the actual repository-supported test environment.

Add or extend tests for:

### Unit tests

- Device identity.
- Capability contracts.
- Event normalisation.
- Reading normalisation.
- Units and provenance.
- Unknown values.
- Command validation.
- Deduplication.
- Device relationships.

### Persistence tests

- Existing database upgrades.
- Transactional migrations.
- Restart recovery.
- Historical backfill.
- Retention.
- Duplicate reports.
- Late reports.
- Corrected reports.
- Timezone and DST behaviour.
- Historical coverage.

### Protocol regression tests

- Existing PetKit HTTP communication.
- Existing PetKit MQTT communication.
- Authentication.
- Command routing.
- Heartbeats.
- Device-specific payloads.
- BLE relay.
- Event ingestion.
- Media handling.

### Integration tests

- Device registration.
- Shared event processing.
- Shared reading processing.
- History API.
- Timeline filtering.
- Home Assistant discovery.
- Existing entity identifiers.
- Availability.
- Restart behaviour.

### Future multi-manufacturer tests

- Manufacturer isolation.
- Identity collisions.
- Broker compatibility.
- Authentication isolation.
- Simultaneous device connections.
- Independent adapter lifecycle.
- Cross-manufacturer capability consistency.
- Offline runtime.

### Hardware-in-the-loop tests

Maintain a separate validation matrix.

Record:

- Physical model.
- Hardware revision.
- Firmware version.
- Test environment.
- Tested functionality.
- Observed results.
- Known limitations.

Never report simulated tests as physical hardware validation.

## 29. Implementation roadmap

The following release numbers are proposals and must be reconciled with the actual repository version.

### Phase 0 — Discovery and planning

Objective:

Establish a verified understanding of the repository, documentation, outstanding work and architectural constraints.

Deliverables:

- Repository inventory.
- Current implementation architecture.
- Existing documentation inventory.
- Existing test baseline.
- Existing roadmap reconciliation.
- Technical debt and risk assessment.
- Proposed architecture decisions.
- File-level implementation plan.
- Initial issue and milestone breakdown.

No invasive implementation during this phase.

### Phase 1 — Shared device history

Proposed target: 2.7.x.

Objective:

Complete the current shared device history roadmap using reusable data contracts.

Deliverables:

- Device identity foundation.
- Normalised event contracts.
- Timestamped reading contracts.
- Durable shared history.
- Retention and coverage information.
- Timeline and API filtering.
- Database migration tests.
- Existing D4S history preservation.
- PetKit regression validation.

### Phase 2 — Manufacturer abstraction

Proposed target: 2.8.x.

Objective:

Introduce manufacturer-independent architectural boundaries.

Deliverables:

- Manufacturer adapter contract.
- Adapter lifecycle.
- Shared capability definitions.
- Shared device registry interfaces.
- Command lifecycle.
- PetKit adapter.
- Separation of manufacturer-specific and integration-specific logic.
- Regression tests.

Use a thin adapter around existing PetKit functionality initially.

Do not rewrite the PetKit implementation.

### Phase 3 — OpenPaw transition

Proposed target: 2.9.x.

Objective:

Establish the new project identity and public integration contracts.

Deliverables:

- Updated project documentation.
- Public interoperability contracts.
- Administration console adjustments.
- Standalone security review.
- Compatibility and migration plan.
- Community contribution guidelines.
- Device compatibility catalogue foundations.

### Phase 4 — Petlibro integration

Proposed target: 3.0.x.

Objective:

Deliver the first genuinely multi-manufacturer release.

Deliverables:

- Pinned Petlibro upstream reference.
- Licensing and attribution.
- MQTT interoperability proof of concept.
- Secure enrolment.
- Dockstream 2 support.
- One RFID feeder support.
- Shared device capabilities.
- Shared history integration.
- Manufacturer-aware provisioning.
- Home Assistant discovery.
- Offline and restart validation.
- Physical hardware validation where available.

### Phase 5 — Sure Petcare

Objective:

Validate the architecture against a hub-based manufacturer ecosystem.

Deliverables:

- PetHubLocal technical review.
- Upstream collaboration assessment.
- Hub and child-device support.
- Manufacturer-specific adapter.
- Initial supported device models.
- Locality and hardware validation.

### Phase 6 — Tuya and generic protocols

Objective:

Expand device coverage through reusable local protocol implementations.

Deliverables:

- Existing library evaluation.
- Model definition format.
- Local authentication.
- Generic MQTT device support.
- Initial validated Tuya-based pet devices.
- Community contribution workflow.

### Phase 7 — Open hardware and platform evolution

Objective:

Expand capabilities through open hardware and evaluate justified platform improvements.

Deliverables:

- Open hardware specifications.
- ESPHome-compatible prototypes.
- External sensor association.
- Performance benchmarks.
- Rust migration feasibility assessment.
- Stable adapter SDK.

Do not execute future phases merely because they are documented.

Each phase must have its own implementation plan and acceptance gate.

## 30. Proposed engineering backlog

Reconcile the following proposed work items with existing TODO.md entries and GitHub issues.

- OP-001: Establish current repository and regression baseline.
- OP-002: Define project vision and architectural principles.
- OP-003: Introduce manufacturer-independent device identity.
- OP-004: Define shared event and reading contracts.
- OP-005: Complete durable shared device history.
- OP-006: Extend Timeline and history API.
- OP-007: Define manufacturer adapter contract.
- OP-008: Encapsulate existing PetKit implementation.
- OP-009: Separate smart home integration from manufacturer logic.
- OP-010: Investigate Petlibro broker interoperability.
- OP-011: Establish backward-compatible OpenPaw rebranding.
- OP-012: Integrate Petlibro Dockstream 2.
- OP-013: Integrate Petlibro One RFID feeder.
- OP-014: Implement manufacturer-aware provisioning.
- OP-015: Validate multi-manufacturer offline operation and safety.
- OP-016: Establish device compatibility catalogue.
- OP-017: Review Sure Petcare and PetHubLocal.
- OP-018: Evaluate Tuya local protocol options.
- OP-019: Establish open hardware research requirements.
- OP-020: Establish performance benchmarking and future Rust decision criteria.

Do not duplicate existing issues.

Do not create remote GitHub issues or milestones without approval.

Prepare proposed issue descriptions locally first.

## 31. Acceptance criteria for the immediate milestone

Phase 1 is complete only when:

- Existing PetKit functionality remains intact.
- Existing automated tests pass, or pre-existing failures are explicitly documented.
- Existing D4S feeding summaries remain intact.
- Existing database contents survive migration.
- Shared event history persists across restarts.
- Shared readings persist according to documented retention.
- Device and date filtering work.
- Duplicate events do not inflate statistics.
- Corrections are handled appropriately.
- Late events are handled appropriately.
- Unknown values remain unknown.
- Missing historical data is not fabricated.
- HTTP and MQTT ingestion paths remain functional.
- Manufacturer-specific event interpretation is separated from generic history contracts.
- Existing Home Assistant identifiers remain stable.
- Existing user configuration remains compatible.
- Documentation reflects actual implementation.
- Hardware validation status is explicitly recorded.
- Known limitations and remaining work are documented.

Do not release or publish a new version without approval.

## 32. Definition of success for the first multi-manufacturer release

The first multi-manufacturer release should allow a user to operate supported PetKit and Petlibro devices through one local OpenPaw installation.

The target experience includes:

- PetKit D4S feeder.
- PetKit T4 litter box.
- Petlibro Dockstream 2 fountain.
- Petlibro One RFID feeder.

These are target examples, not claims of currently verified support.

The user should be able to:

- Provision or adopt supported devices.
- Inspect device availability.
- Inspect supported capabilities.
- Access device-specific configuration.
- View reliable device events and readings.
- Integrate devices into Home Assistant.
- Use a documented generic integration interface.
- Operate supported devices without manufacturer cloud access during normal operation, where validated.

The system must preserve manufacturer-specific protocol behaviour underneath a consistent interoperability layer.

The user should not need to understand the internal differences between the manufacturer cloud emulators.

## 33. Working procedure

For every implementation task:

1. Inspect the relevant existing code.
2. Review repository instructions.
3. Review existing tests.
4. Identify protocol and safety constraints.
5. Identify compatibility implications.
6. Produce a focused implementation plan.
7. Implement the smallest coherent change.
8. Add or update tests.
9. Execute relevant tests.
10. Execute broader regression tests where practical.
11. Review the resulting diff.
12. Update relevant documentation.
13. Record remaining limitations.
14. Report results and recommended next actions.

Do not silently expand the task scope.

When encountering a blocker, distinguish:

- Missing technical information.
- Missing physical hardware.
- Missing protocol evidence.
- Missing credentials.
- Missing user approval.
- Architectural uncertainty.
- Environmental or tooling limitations.
- Existing test failures.

Continue with safe independent work where possible.

Do not fabricate information to bypass a blocker.

## 34. Git and repository safety

Before starting:

- Verify the working directory.
- Inspect git status.
- Inspect current branch.
- Inspect current commit.
- Inspect configured remotes.
- Inspect existing local modifications.
- Inspect relevant recent commits and pull requests.

Use read-only operations during initial discovery.

Do not use destructive Git commands.

Do not reset or discard existing changes.

Do not force-push.

Do not merge branches without approval.

Do not publish releases.

Do not rename remote repositories.

Do not create remote issues or pull requests without approval.

Do not expose secrets in commits or reports.

Once the implementation plan is approved, use a focused feature branch.

A proposed branch for the first milestone is:

`feat/shared-device-history`

Check whether this branch already exists before creating it.

If the repository contains unrelated local changes, propose a safe working strategy rather than modifying them.

## 35. Required initial output

Your first response after inspecting the repository must contain the following sections.

### A. Executive summary

Explain:

- What the repository currently implements.
- How mature the implementation is.
- How it aligns with the updated OpenPaw vision.
- The most important immediate priorities.

### B. Repository baseline

Report:

- Current branch.
- Current commit SHA.
- Current version.
- Working-tree status.
- Relevant remotes.
- Relevant recent changes.
- Test execution status.

### C. Documentation reconciliation

Identify:

- Existing authoritative documentation.
- Earlier generated proposals.
- Conflicts.
- Duplicated information.
- Missing documentation.
- Recommended documentation changes.

### D. Current architecture

Describe actual:

- Components.
- Dependencies.
- Device communication flows.
- Event processing.
- Persistence.
- Home Assistant integration.
- Provisioning.
- Media handling.
- Existing abstractions.

Reference actual files and symbols.

### E. Technical gap analysis

Compare the existing implementation against:

- Shared history requirements.
- Manufacturer independence.
- Device identity.
- Capability abstraction.
- Command lifecycle.
- Open interoperability.
- Security.
- Future manufacturer support.

Distinguish required immediate changes from future improvements.

### F. Risk register

For each important risk, provide:

- Description.
- Severity.
- Likelihood.
- Affected components.
- Mitigation.
- Validation requirements.

### G. Architecture decisions

Propose initial ADRs covering:

- Incremental modular-monolith architecture.
- Python retention.
- Shared device identity.
- Event and reading contracts.
- Persistence evolution.
- Manufacturer adapter boundaries.
- MQTT separation.
- Backward compatibility.

### H. Implementation plan

Provide a file-level plan for Phase 1.

For each proposed change, identify:

- Existing files affected.
- New files, if genuinely required.
- Existing functionality to reuse.
- Required migrations.
- Required tests.
- Dependencies.
- Acceptance criteria.
- Risks.

### I. Proposed pull request sequence

Break the work into small, independently reviewable changes.

Identify dependencies and acceptance gates.

### J. Open questions and blockers

Explicitly identify decisions that require user input.

Do not ask questions that can be answered by inspecting the repository or its documentation.

### K. Recommended next action

Identify the first concrete implementation task.

Explain why it should be implemented first.

## 36. Initial execution instructions

Begin now with Phase 0.

You are authorised to:

- Inspect the local repository.
- Read all relevant documentation.
- Inspect existing source code.
- Inspect Git history.
- Review upstream open-source repositories.
- Inspect existing tests.
- Execute safe automated tests that do not operate physical devices.
- Analyse architecture and technical debt.
- Prepare the implementation plan.

You are not yet authorised to:

- Perform invasive refactoring.
- Implement additional manufacturers.
- Migrate to Rust.
- Rewrite the frontend.
- Modify physical devices.
- Change feeding schedules.
- Trigger feeding or cleaning operations.
- Modify network infrastructure.
- Rename the repository.
- Push commits.
- Publish releases.
- Delete or overwrite existing user changes.

Produce the Phase 0 discovery report and implementation plan first.

If the environment permits, prepare the report as a proposed local documentation artifact without overwriting existing documents.

Wait for approval before beginning invasive implementation.

The first approved implementation milestone should be shared device history and the minimal manufacturer-independent foundations necessary to support it.

Do not treat this brief as permission to implement the entire roadmap at once.

## 37. Final guiding principle

OpenPaw should become a reliable, open-source bridge between smart pet devices and the open-source smart home.

Every change should move the existing project towards that goal while preserving what already works.

Prefer interoperability over ownership of the user experience.

Prefer evidence over assumptions.

Prefer incremental evolution over unnecessary rewrites.

Prefer community collaboration over duplication.

Prefer safety and reliability over feature count.

Start by understanding the project we already have. Then improve it, one verified milestone at a time.
