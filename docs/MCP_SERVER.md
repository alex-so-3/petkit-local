# MCP server: agent access, diagnostics and issue registry

Status: **proposed** (2026-12-04). Nothing here is implemented. Decision record:
[ADR-0010](adr/0010-mcp-server.md). Delivery order is in [TODO.md](../TODO.md).

## Purpose

Let a coding or operations agent (Claude Code, another MCP client) work with a running
petkit-local/LocalPaw installation to:

1. **Collect data** to understand why something misbehaves: device freshness, command receipts,
   history, diagnostics, protocol gaps.
2. **Register potential issues** locally, with links to the evidence, so a problem noticed once is
   not lost.
3. **Generate prompts for coding agents** that try to fix a registered issue, containing the
   evidence and the repository's own rules.
4. Eventually, **adjust settings** through the same command path everything else uses.

The MCP server is one more consumer of the integration layer, like Home Assistant and `/api/v2`. It
depends on shared contracts (device snapshots, capabilities, receipts, history), never on PetKit
payloads, and it is never a back door around them (ADR-0006, ADR-0009).

## Principles

- **Read before write.** Tiers ship in order and each has its own gate.
- **No new path to a device.** A change goes through `manufacturers/<name>/delivery.py` with capability
  checks, receipts and expiry (ADR-0008). The server adds no way to send a frame.
- **Nothing contacts PetKit.** No tool triggers a cloud fetch, an import, a proxy session or a
  poll. Cloud imports stay button-initiated in the panel.
- **Panel-only settings stay panel-only.** AGENTS.md: proxy mode and capture are configured only
  from the panel, with no option, flag or API. No tool toggles them, patchers, firmware or OTA.
- **Device data is untrusted input to an agent.** See the threat model.
- **Evidence over assertion.** A registered issue links to events, receipts and captures; an agent's
  hypothesis is labelled as a hypothesis.
- **Local by default.** Issues and prompts live on the user's machine. Posting anything to GitHub
  is always a human action.

## Threat model

| Threat | Why it is real here | Mitigation |
|---|---|---|
| **Prompt injection through device data** | Device names, SSIDs, `content` strings, pet names and MQTT payloads are attacker-influenced text on a LAN-facing service | Every tool result separates **structured fields** from **untrusted text**, and wraps the latter in a labelled block. No tool result is ever an instruction. Generated prompts quote evidence in fenced blocks headed `UNTRUSTED DEVICE DATA`. |
| **Secret leakage** | `XDevice` signatures, MQTT device secrets, `signing_secret`, Aliyun credentials, pairing secrets, STS tokens, face photo URLs | Allow-list output (only named fields leave), plus the existing content-keyed redaction (`http/redact`) as a second layer. Secret-bearing fields have no tool. |
| **Unauthenticated management API** | The panel API has no authentication in standalone installs (`web/panel.py`); HA Ingress is the only gate | Tier 1 runs as a **local stdio process** against the read-only API. Network-reachable MCP waits for Phase 3 standalone authentication. |
| **Unsafe actuation by an agent** | Feed, clean, dump and deep-clean affect animals | Actuator commands are not exposed by default. When enabled: explicit per-call human confirmation, expiry, rate limit, audit (Tier 3). |
| **Runaway or looping agent** | An agent can call tools in a loop | Per-tool and global rate limits, bounded result sizes, a kill switch setting that disables write tools immediately. |
| **Agent output reaching the world** | A prompt could be pasted into a public issue with evidence in it | Output is a local draft; redaction level recorded on each draft; no tool calls GitHub. |

## Tiers

### Tier 1: read-only diagnostics (first)

Local stdio MCP server. Reads the add-on's HTTP API; changes nothing. Every result carries
`source`, `retrieved_at`, `coverage` (`unknown` unless proven) and a `redaction` marker.

| Tool | Returns | Backed by |
|---|---|---|
| `list_devices` | identity, model, category, firmware, `online` (null = unknown), `last_seen`, parent/children, channels | `GET /api/v2/devices` |
| `get_device` | one snapshot plus graded capabilities | `/api/v2/devices/{id}`, `/capabilities` |
| `get_device_health` | transport (HTTP/MQTT), `mqtt_connected`, subscriptions, last contact per transport, queue length, delivery view | `/api/devices/{id}` (summary fields only) |
| `list_commands` / `get_command` | receipts and their evidence history (`sent` never read as done) | `/api/commands`, `/api/v2/commands/{id}` |
| `query_history` | events and readings with device/date/type filters, paginated, coverage always stated | `/api/history/events`, `/readings` |
| `get_history_summary` | observed daily/monthly counts and retained-data bounds | `/api/history-summary` |
| `get_diagnostics` | persistent service diagnostics, bounded and secret-safe | `/api/diagnostics` |
| `list_captures` / `read_capture` | redacted capture records the user chose to keep | `/api/capture` |
| `find_protocol_gaps` | event codes graded `unverified`/`conflicted`, reports classified `other`, codes the table does not know, entities that never received a value | `events/codes.py`, history, entity backing |
| `find_stuck_commands` | receipts left at `queued`/`sent` past a threshold, expired actuators | command log |
| `get_environment` | version, transports, retention, storage health | `/api/info` |

`find_*` tools produce **candidates with evidence**, never conclusions. A command stuck at `sent`
over MQTT is a fact; "the device ignored it" is a hypothesis the tool does not make.

### Tier 2: issue registry and coding-agent prompts

A local registry plus prompt generation, with no device access beyond Tier 1.

**Registry** (additive SQLite table per ADR-0005, behind the same read API):

| Field | Notes |
|---|---|
| `id`, `created_at`, `updated_at`, `status` | `open` / `investigating` / `fixed` / `wontfix` / `duplicate` |
| `source` | `agent`, `user` or `rule` (a detector), so provenance is visible |
| `title`, `summary`, `severity`, `category` | category from a small fixed list (protocol, delivery, history, ha, panel, provisioning) |
| `device`, `model`, `firmware`, `transport` | identity as `manufacturer:native_id` |
| `evidence` | references only: event keys, receipt ids, capture names, diagnostics ranges. Never raw payloads. |
| `hypothesis` | free text, always labelled as such |
| `upstream_refs` | linked GitHub issues/PRs, added by a human |
| `redaction_level` | what an exported draft may contain |

Tools: `register_issue`, `list_issues`, `get_issue`, `update_issue`, `link_evidence`,
`generate_fix_prompt`, `export_issue_draft`.

**Fix-prompt generation** (`generate_fix_prompt`) builds a markdown brief containing:

1. the issue, its evidence references, and the exact reports/receipts quoted in
   `UNTRUSTED DEVICE DATA` fences, redacted;
2. the relevant AGENTS.md invariants for the area (event-code namespaces are per category, the
   capture wins on shape and the firmware on meaning, never 404 a device, entity keys are user
   state, and so on), selected by issue category;
3. the files most likely involved and the tests that guard them, from a small maintained map;
4. an instruction to add a fixture from the capture, grade any new protocol row, and not weaken
   assertions;
5. an explicit "do not push, release or touch devices".

Prompts are local drafts. `export_issue_draft` writes markdown to a user-chosen path with the
redaction level applied; nothing is posted anywhere.

**Detectors** (rule-sourced issues, opt-in, never auto-filed): a registered issue from a rule has
`source: rule` and a candidate title; a human or agent confirms it. First rules, all from signals
that already exist: stuck receipts, MQTT/HTTP liveness disagreement, unknown or ungraded event
codes, entities with no backing value, timezone reported vs effective mismatch, repeated broker
authentication failures, storage-health warnings.

### Tier 3: adjusting things (last, heavily gated)

Only after the command lifecycle is verified on real hardware and standalone authentication exists.

- **Settings writes only**, from an allow-list of capabilities with ranges, through `deliver`. Each
  call is a **dry run first**: the tool returns the envelope it would send, the capability grade and
  the evidence, and a one-time confirmation token.
- **Human approval out of band.** Applying needs the token approved in the panel (or HA), not by
  the agent that asked. An agent cannot approve its own request.
- **Actuators are off by default** and, when enabled per capability, need approval on every call.
- **Audit:** every call (tool, argument hash, result, approver) goes to the persistent
  diagnostics, secret-safe.
- **Kill switch:** a setting, changeable only in the panel, disables all write tools at once.
- **Never exposed:** proxy/capture toggles, patchers, firmware/OTA, provisioning, pairing and
  re-pairing, pet deletion, credential access, raw `{suffix, payload}` commands.

## Transport, authentication and packaging

1. **Now (Tier 1):** a stdio server run by the user next to their agent, configured with the
   add-on's base URL. Optional dependency (the MCP SDK); it is **not** added to the add-on image's
   required packages, and the add-on works without it.
2. **After Phase 3 authentication:** an optional streamable-HTTP endpoint in the add-on behind a
   bearer token with scopes (`read`, `issues`, `write`), off by default.
3. Code lives in `petkit_local/integrations/mcp/` and imports only `core` contracts and the API
   client; `tests/test_core_boundaries.py`-style tests keep it from importing manufacturer modules.

## Dependencies on existing work

| Needs | Status |
|---|---|
| `/api/v2` device, capability and command views | done (2.9.0 candidate) |
| Command receipts with evidence | done |
| Shared history with coverage stated | done (2.7.0) |
| Persistent diagnostics | done (2.6.0), filtering/search still open in TODO |
| Redacted capture and support bundle | capture exists; **redacted bundle open in TODO** |
| Standalone management authentication | **Phase 3, open** |
| Tool-level rate limiting and audit | new |

## Testing

- Contract tests: every tool's output has the stated fields; unknown stays `null`, never `0`/`false`.
- **Injection fixtures:** device names, SSIDs and payload strings containing instructions, markup
  and fake tool-call text must come out inside labelled untrusted blocks and never alter a
  generated prompt's instructions.
- **Redaction fixtures:** a response and a generated prompt built from real captures (secrets
  planted) must contain none of them.
- Boundary tests: the package imports only `core` and its API client; no tool is registered for a
  forbidden operation (a test lists the registered tools and fails on an unexpected one).
- Tier 3: a write cannot apply without an out-of-band approval; the kill switch blocks it; every
  call is audited.

## Delivery order

1. Tier 1 read-only server and `find_*` candidates (after 2.9.0, no auth dependency).
2. Redacted support bundle and diagnostics filtering (shared with the existing TODO items).
3. Tier 2 registry and prompt generation, with the injection and redaction fixtures.
4. Standalone authentication (Phase 3), then the optional HTTP transport.
5. Tier 3, per capability, after hardware verification of its command path.

## Open questions

- Which MCP SDK and transport versions to target, and whether the stdio server ships in this
  repository or as a separate package.
- How far the registry should go before it duplicates GitHub issues; the default is local-only with
  explicit export.
- Whether the file-to-test map for prompts is maintained by hand or generated from the import graph.
- Whether HA users want approvals surfaced as an HA notification or only in the panel.
