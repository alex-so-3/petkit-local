# ADR-0003 — Namespaced device identity

Status: accepted (2026-12-04; seeded in 2.7.0 by `events/history.py::DeviceIdentity`)

**Decision.** A device is identified internally by `(manufacturer, native_id)`. Relationships
(parent/hub, children/accessories, channels such as hoppers) are explicit fields, not encoded in
the id. External identifiers — PetKit numeric ids, HA unique ids, MQTT topics — are unchanged.

**Why.** Serial numbers are not unique across manufacturers, and a PetKit BLE fountain behind a
feeder, a K3 bound to a T4, a dual-hopper feeder and a future hub with children all need the same
relationship model. Pets are never merged across manufacturers by name.
