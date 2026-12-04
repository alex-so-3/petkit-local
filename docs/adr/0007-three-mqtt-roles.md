# ADR-0007 — Three MQTT roles stay separate

Status: accepted (2026-12-04)

**Decision.** Device-facing brokers (PetKit's embedded amqtt with Aliyun HMAC and TLS; any future
manufacturer listener), internal event/command processing, and smart-home-facing MQTT (HA's broker,
reached as a client) are separate responsibilities. The PetKit broker is unchanged. Whether another
manufacturer can share a device-facing broker is decided by an interoperability spike (Phase 4),
defaulting to a separate listener if isolation, auth or session behaviour cannot be proven equal.

**Why.** PetKit devices depend on broker-side subscription (`_server_subscribe`), case-insensitive
signature handling and cipher settings. Sharing a broker with a plaintext manufacturer must not
weaken any of that, and HA's broker must never be stopped or restarted by this add-on.
