# ADR-0008 — Command lifecycle and actuator expiry

Status: accepted (2026-12-04; delivery, receipts and expiry in P2.3 — `manufacturers/petkit/delivery.py`; evidence upgrades in P2.4)

**Decision.**
- Every command becomes a `CommandRequest` with a request id and produces a `CommandReceipt` whose
  state is one of: requested, rejected, queued, sent, acknowledged, confirmed, failed, expired,
  unknown. A state is set only from evidence that exists for that device: a broker publish is
  `sent`; a matching `thing/service/{name}_reply` is `acknowledged`; a D4S feed-id echo or a
  `property/post` echo of the written key is `confirmed`. Nothing else is upgraded.
- **Actuator commands** (feed, cancel feed, clean, dump, deodorize, water change, start actions)
  queued for an HTTP heartbeat expire after `ACTUATOR_TTL_SECONDS` (60 s — the device's own limit
  for a heartbeat entry; a constant until an owner needs it configurable). Expired entries are
  dropped synchronously inside `pop_commands` — no await is added between pop and send, preserving
  the heartbeat at-most-once invariant — and recorded `expired`. Settings writes keep today's
  behaviour.
- No automatic retries of any command, with one bounded exception: a relayed BLE accessory
  write is an absolute-value settings frame (mode, power, config), so it is resent at most twice
  when the accessory sends no reply (`mqtt/ble_relay.py`, upstream PR #60). Resending it cannot
  repeat an action. Any future non-idempotent BLE command must opt out.

**Why.** Today a feed queued while a device is offline is delivered at its next heartbeat, possibly
hours later — a delayed dispense the spec (A06) forbids. And without receipts the panel cannot
distinguish queued, sent and done, so it implicitly presents an issued command as confirmed.
