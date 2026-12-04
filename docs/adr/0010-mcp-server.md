# ADR-0010 — MCP server for agent diagnostics and issue registry

Status: proposed (2026-12-04). Design: [../MCP_SERVER.md](../MCP_SERVER.md).

**Decision.** Provide an optional MCP server as another integration-layer consumer, in three tiers
delivered in order: (1) read-only diagnostics over a local stdio process, (2) a local issue registry
with coding-agent prompt generation, (3) allow-listed settings changes behind out-of-band human
approval. It uses `/api/v2`, command receipts, shared history and diagnostics; it adds no way to
send a device frame and imports no manufacturer module.

**Constraints that are part of the decision.**
- Tier 1 needs no authentication change because it is a local process reading the existing
  read-only API; any network-reachable MCP waits for standalone authentication (Phase 3).
- Proxy mode, capture, patchers, firmware/OTA, provisioning and cloud imports are never exposed;
  AGENTS.md keeps proxy and capture panel-only and forbids contacting PetKit unasked.
- Device-originated text is untrusted: results label it, generated prompts fence it, and no result
  is an instruction.
- Actuator commands are off by default and need per-call approval from a human, not the requesting
  agent.
- Issues and prompts are local drafts; nothing is posted to GitHub by a tool.

**Why.** Debugging this system means correlating receipts, history, transport state and protocol
grades that already exist and are tedious to gather by hand, and agents are good at that
correlation. An agent with write access to a feeder or litter box is a different risk, so reading
ships first and each later tier has its own gate. Building on `/api/v2` keeps the server
manufacturer-independent (ADR-0006) and keeps every change on the one audited command path
(ADR-0008).

**Consequences.** New optional dependency (the MCP SDK) kept out of the add-on's required
packages; a new additive table for the registry (ADR-0005); tool-level rate limiting and audit
logging; injection and redaction fixtures become part of the test suite.
