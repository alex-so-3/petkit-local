# Reference projects

What other projects do about PetKit, what each one tells us, and what we do with it. Compiled
2026-12-05 from the public repositories and the localkit.io documentation, **read only**: nothing was
run, cloned or downloaded, and no code was copied. Licences matter: MIT projects may be studied and
credited; projects with **no licence** are design references only.

Findings here are graded the way `events/codes.py` grades protocol rows: **documented** means a
project or its docs state it, **observed** means our own capture shows it, **inferred** is ours.

## At a glance

| Project | Language | Licence | Last push | What it is | Talks to a device? |
|---|---|---|---|---|---|
| [alex-so-3/petkit-local](https://github.com/alex-so-3/petkit-local) | Python | GPL-3.0 | 2026-08-12 | Our upstream; a local stand-in for PetKit's cloud | yes (HTTP, MQTT) |
| [dwyschka/localkit](https://github.com/dwyschka/localkit) + [docs](https://localkit.io) | PHP (Laravel, Filament) | none | 2026-12-03 | Cloud stand-in with web UI, Home Assistant over MQTT | yes |
| [dwyschka/localkit-broker](https://github.com/dwyschka/localkit-broker) | JavaScript (Aedes) | none | 2026-07-19 | Its separate device-facing MQTT broker | yes |
| [dwyschka/localkit-watchdog](https://github.com/dwyschka/localkit-watchdog) | Go | none | 2026-08-08 | On-device process supervisor for rooted Linux devices | on device |
| [dwyschka/petkit-fw-dump](https://github.com/dwyschka/petkit-fw-dump) | n/a | none | 2025-08-20 | One 16 MB flash dump of a YumShare Solo (D4H family) | n/a |
| [Jezza34000/homeassistant_petkit](https://github.com/Jezza34000/homeassistant_petkit) | Python | MIT | 2026-12-03 | HA integration over PetKit's cloud API, plus a cloud MQTT listener | no |
| [Jezza34000/py-petkit-api](https://github.com/Jezza34000/py-petkit-api) | Python | MIT | 2026-12-03 | The client library behind it (`pypetkitapi`) | no |
| [RobertD502/home-assistant-petkit](https://github.com/RobertD502/home-assistant-petkit) | Python | MIT | 2026-09-22 | HA integration that polls the cloud API; no MQTT | no |
| [aavdberg/ha-petkit](https://github.com/aavdberg/ha-petkit) | Python | MIT | 2026-10-22 | HA integration for BLE fountains through HA Bluetooth / ESPHome proxies | BLE only |
| [slespersen/PetkitW5BLEMQTT](https://github.com/slespersen/PetkitW5BLEMQTT) | Python | MIT | 2026-04-03 | BLE to MQTT bridge for a W5 | BLE only |
| [mr-ransel/petkit-ble-reverse-engineering](https://github.com/mr-ransel/petkit-ble-reverse-engineering) | docs | n/a | not checked | Origin of the W5/CTW2 BLE protocol document ha-petkit reproduces | BLE only |

Three groups: **cloud clients** (Jezza34000, RobertD502) read PetKit's servers and need the cloud;
**BLE clients** (aavdberg, slespersen) talk to fountains directly and need no PetKit server at all;
**cloud replacements** (us, upstream, localkit) answer the device themselves.

## The MQTT question (why our ESP32 devices never reach our broker)

This is the finding that matters most for the current investigation.

1. **documented (localkit.io, Requirements and FAQ):** "Petkit only allows MQTT connections secured
   with SSL/TLS using their own Certificate Authority (CA). Since we cannot obtain a valid certificate
   signed by their CA, the firmware needs to be modified to trust a custom CA."
2. **documented (localkit.io, device pages):** for the ESP32 T4 ("Pura Max") and the ESP32 D4 ("Fresh
   Element Solo") localkit flashes a **modified firmware over the air**, served by localkit itself:
   start the "Check OTA" action, reboot, and flash **twice** because the ESP32 has a fallback
   partition. "Reverting to the original stock firmware is currently not implemented." Embedded
   Linux devices are patched over telnet or serial instead.
3. **documented (localkit.io, DNS):** the devices are pointed at it by DNS, not by what the API tells
   them: `api.eu-pet.com` and `api-eu.petkt.com` go to the main container and
   `*.iot-as-mqtt.eu-central-1.aliyuncs.com` goes to a **separate broker container with its own IP**,
   because "the devices connect on fixed, well-known ports (e.g. 443 for MQTT)". Each device gets its
   own subdomain. An OTA mode points the MQTT name at `127.0.0.1` so the device falls back to HTTP.
4. **documented (localkit source):** it hands the device a **hostname** in `mqttHost`
   (`<instance>.mqtt.iothub.aliyuncs.com` for the flat answer, `<productKey>.iot-as-mqtt.<region>.aliyuncs.com`
   for the `ali`-wrapped one). We hand out an **IP address**.
5. **observed (our captures, 2026-11-29 to 2026-12-05):** the T4, D4S and D4 never appear on our MQTT
   broker; they report `err=-2319` on every heartbeat and keep polling HTTP.
6. **inferred:** the user's reading is probably right. The stock ESP32 firmware most likely refuses a
   broker certificate not chained to PetKit's CA, so an unpatched device cannot be brought onto ANY
   local broker, ours or localkit's, without modifying its firmware. `-2319` is probably that refusal;
   its meaning is not confirmed.

**What this means for LocalPaw.** AGENTS.md says a T5 reached our broker after the `mqtt` patcher
trusted our certificate, which is the Ingenic case. For ESP32 devices the equivalent is a firmware
modification served over the air. That is a different class of action from anything we ship:
`proxy_*` rules **never hand a device firmware**, and the patchers run on a rooted device on request.
Serving modified firmware to an ESP32 can brick it and cannot easily be undone (localkit itself has no
revert), so it is **not planned**. Until a decision says otherwise, an unpatched ESP32 device (T4, D4,
D4S) stays on HTTP, and anything that needs the device on MQTT does not work for it.

Consequence for Bluetooth accessories: the relay commands `thing.service.connect` and
`ble_relay_update` are MQTT-only in our code, so a CTW3/W5 behind an HTTP-only ESP32 parent cannot be
polled (TODO.md). localkit lists "Bluetooth Proxy" for the T4 and D4, but only after the modified
firmware puts them on its broker.

## Per project

### dwyschka/localkit and localkit.io (no licence)
- Laravel app with a Filament web UI: devices, pets, activity log, media, per-device pages, a
  Bluetooth-device resource. One handler class per PetKit endpoint (`dev_signup`, `dev_serverinfo`,
  `dev_iot_device_info`, `dev_only_iot_device_info`, `dev_ble_device`, `dev_k3_device_info`,
  `dev_oss_sts_info_new_v2`, `dev_upload_file_info_v2`, OTA endpoints and more), a Home Assistant
  entity layer for MQTT discovery, and a bundled Garage S3 for device uploads.
- Supports T4, T7, D3, D4, D4H, D4SH, W7H and Bluetooth K3 and W5. **D4S and T3 are not listed.**
- `dev_serverinfo`: ESP32 gets `http://api.eu-pet.com/6/`, next-gen gets `https://api-eu.petkt.com/6/`,
  plus `ipServers` with the local address, `nextTick: 3600`, `linked: 1`.
- Needs a DNS server (AdGuard Home or Pi-hole), Docker with a macvlan IP per container, and does not
  support adding a new device itself: "register new devices via the original Petkit app. Afterwards
  the device will be added to Localkit automatically."
- Bluetooth credentials come from a **hosted page, `tool.localkit.io/cloud`, where the user logs in
  with their PetKit account**. Our own approach (`http/cloud_fetch.py`, signed as the device, pressed
  by a button, never scheduled) keeps credentials on the user's machine.
- Retention defaults: activity log 30 days, media 7 days.
- The docs' example compose file includes sample S3 keys; they are not ours to use.

### dwyschka/localkit-broker (no licence)
- Aedes over Node TLS on 443. It accepts every CONNECT, asks the main app for each device's topics over
  HTTP (`/api/topics/<serial>`), and relays publishes between clients. Same server-side subscription
  idea as our `mqtt/auth.py::_server_subscribe`.
- It presents a certificate for PetKit's API name signed by its own CA. **Its private key is in the
  repository. It must never be reused.** Design idea worth an ADR: a broker as its own container, sharing
  nothing with the API process.

### dwyschka/localkit-watchdog and petkit-fw-dump (no licence)
- The watchdog reimplements PetKit's on-device `watchdog_arm` (keeps `media`, `tserver`, `pktool`,
  `agora`, `cloud`, `logUpload`, `ctrl` alive). Only relevant to rooted Linux devices, not the ESP32s.
- The "firmware dump" is a YumShare Solo (D4H family) image, not the ESP32 Fresh Element Solo. It is
  unlicensed proprietary firmware and may contain the dumper's secrets, so **we did not open it**. It
  cannot settle the ESP32 D4's `a` versus `a1`/`a2` schedule key.

### Jezza34000/homeassistant_petkit and py-petkit-api (MIT)
- Both authenticate against PetKit's cloud with the user's account; no device traffic.
- `iot_mqtt.py` is the **app's** MQTT, not the device's: it fetches `user/iotDeviceInfo` (v2, then v1),
  signs in as an Aliyun client (client id `…|securemode=2,signmethod=hmacsha256|`, username
  `deviceName&productKey`, HMAC-SHA256 password) and uses incoming messages only as a trigger to refresh
  from the REST API. This is the "MQTT for faster updates" the other projects describe.
- It ships the **Aliyun IoT Root CA** (valid to 2053) as PEM, because port 8883 chains to a private root
  absent from public stores. Our `mqtt/upstream.py` currently does not verify that chain; this root
  would let it (security review area 7). The certificate is public.
- The library's constants list the model codenames: litter `t3 t4 t5 t6 t7`; feeders `feeder feedermini
  d3 d4 d4s d4h d4sh`; fountains `w4 w5 ctw2 ctw3 w7h`; purifiers `k2 k3`. Its README points users who
  want fully local control to localkit.
- Features worth comparing for parity: media browser, live stream, notifications, a "Bluetooth Relay"
  option that uses another PetKit device as the relay for a fountain.

### RobertD502/home-assistant-petkit (MIT)
- Polls the cloud API; no MQTT. Lists Fresh Element Infinity, Solo, Mini Pro, Gemini, Fresh Element,
  Pura X, Pura MAX/MAX 2, Air Magicube, Eversweet Solo 2 and Eversweet 3 Pro. States YumShare feeders
  are not yet supported. The project the other HA integration migrates users from.

### aavdberg/ha-petkit (MIT)
- BLE only, via HA Bluetooth (local adapter or ESPHome proxy) and `bleak-retry-connector`. Domain
  `petkit_ble`. Fountains: CTW3 (Eversweet Max 2 Cordless), CTW2 (Solo 2), W5C/W5N/W5 (Eversweet 3
  Pro/3/original), W4X, W4X UVC. The CTW3 has a 26-byte payload with battery, pet detection and UV-C;
  the others 12 bytes.
- Its protocol document is reproduced from mr-ransel's reverse engineering. Framing is
  `FA FC FD <cmd> <type> <seq> <len lo> <len hi> [data] FB`, GATT service `0xAAA0` (write `0xAAA2`,
  notify `0xAAA1`). **Authentication: an uninitialised device (deviceId 0) accepts a zero 8-byte secret
  for command 86; an initialised one needs the 8-byte secret written by command 73, which the official
  app obtains from the cloud.** This is the basis of the "account-free pairing" roadmap item.
- Useful as evidence and as a model for an optional HA Bluetooth companion; not a drop-in backend for a
  standalone container (TODO.md, BLE section).

### slespersen/PetkitW5BLEMQTT (MIT)
- BLE to MQTT bridge for a W5. Already used to cross-check the W5 frame format and `cmd 220`
  (`TODO.md`, `devices/ble/w5.py`).

## What we take, and what we do not

- **Take, as evidence:** the model codenames, the W5/CTW protocol and its zero-secret behaviour, the
  localkit endpoint list (a checklist against our handlers), and the flat versus wrapped IoT answers
  (the D4 flat-credential fix came from our own capture, consistent with localkit's two resources).
- **Take, as ideas needing an ADR:** a separate device broker; DNS-based redirection with per-device
  names; HTTP topic lookup for a broker.
- **Do not take:** any code from an unlicensed project, any certificate or key, any firmware, and no
  hosted service that receives a PetKit login.
- **Do not do, for now:** modify ESP32 firmware or serve it over the air.

## Open questions this research raises

- What does `err=-2319` mean on the stock ESP32 firmware? A TLS or certificate refusal is the leading
  guess; the add-on log at the moment a T4 signs up (a connection on 443 with a handshake alert, or no
  connection at all) would distinguish them.
- Would handing out the Aliyun-shaped hostname (our `esp32_aliyun_mqtt_host` option) change anything
  for an unpatched device? Probably not if the CA is the obstacle, but it is cheap to observe.
- Which of localkit's endpoints do we not answer yet (for example `dev_sandtray_auth`, `dev_sound_get`,
  `dev_attire_over`, `dev_sync_time`, `dev_video_device_info`)? They fall through to the catch-all today.
