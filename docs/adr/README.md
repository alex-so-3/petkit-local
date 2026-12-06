# Architecture decision records

Short records of decisions behind the LocalPaw evolution of this repository. A record describes
the decision and its reason; the current implementation is described in `ARCHITECTURE.md`, and
work status lives in `TODO.md`. Status is `accepted` (in force), `proposed` (agreed direction,
not yet implemented) or `superseded`.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-python-modular-monolith.md) | Python modular monolith | accepted |
| [0002](0002-thin-petkit-adapter.md) | Thin adapter around existing PetKit code | accepted |
| [0003](0003-namespaced-device-identity.md) | Namespaced device identity | accepted |
| [0004](0004-event-and-reading-contracts.md) | Event and reading contracts | accepted |
| [0005](0005-additive-persistence-evolution.md) | Additive persistence evolution | accepted |
| [0006](0006-adapter-boundary-and-imports.md) | Adapter boundary and import rules | accepted |
| [0007](0007-three-mqtt-roles.md) | Three MQTT roles stay separate | accepted |
| [0008](0008-command-lifecycle-and-actuator-expiry.md) | Command lifecycle and actuator expiry | accepted |
| [0009](0009-backward-compatible-identifiers.md) | Backward-compatible identifiers | accepted |
| [0010](0010-mcp-server.md) | MCP server for agent diagnostics and issue registry | proposed |
| [0011](0011-optional-panel-authentication.md) | Optional panel authentication | proposed |
| [0012](0012-direct-ble-transport.md) | Direct Bluetooth transport for accessories | proposed |
