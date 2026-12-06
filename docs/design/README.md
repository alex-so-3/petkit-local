# UI design prototype

`prototype.html` is a static, offline, clickable prototype of the planned LocalPaw interface. It is
**not** the application: the data is invented and nothing is wired up. Open it in a browser; the
Theme button switches light and dark (the real panel will follow Home Assistant's theme variables
first, see [DESIGN.md](../../DESIGN.md)).

Structure under review:
- **Devices**: one card per device (image, connection badge, key facts, quick actions, settings
  gear) plus an "Add a device" card.
- **Add a device**: Bluetooth set-up, add through a relay, through a Bluetooth proxy, or Wi-Fi.
- **Device drawer**: Overview, Settings, Advanced (everything that can break a device), Timeline.
- **Activity**: Timeline and Logs as one view with a switch.
- **Settings**: everything about LocalPaw itself (what Setup, Capture and Patchers hold today).

Open questions to settle in review: where AI/Pets lives (a Devices-level tab or under Activity), where
capture and patchers live (Settings > Diagnostics, and the device's Advanced tab), and device
illustrations (the prototype uses line icons; real product images need rights).
