# ADR-0012 — Direct Bluetooth transport for accessories

Status: proposed (2026-12-06). Nothing here is implemented or hardware-tested.

**Decision.** Add a manufacturer-neutral *BLE transport* that LocalPaw can use to reach a
Bluetooth accessory (CTW3, W5 family) **without** a PetKit parent relaying it, and choose per
accessory which path it uses: `relay` (today, through the parent) or `direct`. `relay` stays the
default, so nothing changes for anyone who does not opt in. Two backends, built in this order:

1. **ESPHome Bluetooth proxy**, over the LAN with `aioesphomeapi` (the proxy's native API; Home
   Assistant is one client of it, LocalPaw can be another). This is the only backend that works
   from inside the HA add-on container.
2. **Host adapter** with `bleak`, for a standalone host with a Bluetooth adapter in range. On
   HAOS it needs DBus access, so it is the harder path and comes second.

Both sit behind one small interface (`connect`, `write`, `notify`, `disconnect`, `scan`) so the
code above it does not know which one it is using. A fake backend backs the tests.

**`aioesphomeapi` is the primary backend, `bleak` is optional.** A proxy needs no adapter on the
LocalPaw host, so it works for every deployment (HAOS, HA Container, a NAS, a VM). `bleak` needs
an adapter on that host and is offered only where one exists; LocalPaw never requires it, and a
host with neither simply has no direct path. Several proxies may be configured, and the nearest
one that can connect is used.

**Principle: one place for every pet device.** LocalPaw exists so an owner can drop the cloud
integrations and the companion add-ons (a PetKit cloud integration, localkit, a separate BLE
integration beside petkit-local) and run everything from one local bridge. A Bluetooth accessory
that still needs another integration beside LocalPaw is a gap in LocalPaw, not a setup to design
around.

**Built for everyone, graded by evidence.** LocalPaw's goal is cloud-free control of pet devices
for any owner, not for the hardware the maintainer happens to have. A backend is therefore built
and shipped even when the maintainer cannot test it: it is labelled `fixture-tested` (or
`unverified`) in the panel, the docs and TODO until someone with the hardware confirms it, and the
default stays `relay`. Missing test hardware is a reason to say so, not to leave a path out.

**What is reused, what is new.** Reused unchanged: the frame builders and parsers in
`devices/ble/` (`framing.py`, `ctw3.py`, `w5.py`), the registry, the entities and the command
router. New: the transport interface, the two backends, a link session that holds one connection
per accessory, the authentication step (command 86 with the stored 8-byte secret; the GATT
service `0xAAA0`, write `0xAAA2`, notify `0xAAA1`, facts from the MIT reference projects in
[REFERENCE_PROJECTS.md](../REFERENCE_PROJECTS.md)), and a per-accessory `transport` setting.

**Constraints that are part of the decision.**
- An accessory accepts **one** BLE client at a time. A `direct` accessory must not also be polled
  by its parent: switching to `direct` stops our `connect`/`ble_relay_update` for it, and the panel
  says that a parent that still has the accessory in its list may keep trying (the HTTP parent
  relays by its own schedule, see TODO). Whether the parent can be told to stop is unverified.
- Never silently re-pair. Commands 73/86 can overwrite the accessory's stored secret; only the
  existing secret is used, and any initialisation stays an explicit, confirmed user action.
- The pairing secret keeps its current handling (stored, never returned by the API, never logged).
- The command path stays ADR-0008's: one delivery function, receipts, actuator expiry. `direct`
  is another transport value on the receipt, not a second command path.
- No new unauthenticated mutating surface; settings changes follow ADR-0011.
- Bluetooth is optional. No proxy and no adapter means the feature is simply absent.
- Another BLE client (a phone app, another integration) may hold the accessory. `direct` must
  tolerate failing to connect or losing the link, report it, and never assume it is the only
  client. Whoever tests it should disconnect other controllers first.
- It does not depend on why the ESP32 parents never reach our MQTT broker (open, see TODO).

**Why.** The owner's D4, T4 and D4S speak HTTP only in practice, and a fountain behind an HTTP
parent can be read (event 53) but not written. A direct path fixes writes, gives fresher readings
than the parent's 4-hour relay, and is the same infrastructure any later BLE brand needs. It needs
no firmware change, so it respects the rule against modifying or serving ESP32 firmware.

**Open questions (settle on hardware before any release).**
- Does a CTW3 answer all reads and accept all writes over a direct link? The reference notes
  command 211 is silent to a direct client on firmware 111.
- Does the accessory reject a second client while the parent holds it, and for how long does a
  parent keep it after its relay?
- How do reconnects, range and the proxy's connection slots behave over days?

**Consequences.** Two optional dependencies (`aioesphomeapi`, `bleak`) kept out of the required
set and imported lazily; new add-on options for the proxy address and encryption key (a secret,
handled like the panel token); a connection lifecycle to test (reconnect, contention, timeouts)
with the fake backend; the panel and API gain a read-only transport/link status first.

**Delivery order.** (1) this ADR; (2) the interface, the fake backend and the link session, with
tests and no user-visible change; (3) the ESPHome proxy backend and the per-accessory setting,
off by default; (4) the optional `bleak` backend; (5) hardware verification on the owner's CTW3 through their proxy, and community reports for the rest.
