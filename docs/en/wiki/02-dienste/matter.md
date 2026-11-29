# Matter

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/matter.md)

Matter is a cross-vendor standard for smart home devices. With your own
**Matter server**, Matter devices – for example bulbs – can be added
**locally** to [Home Assistant](home-assistant.md), without a vendor cloud and
without Alexa.

---

## Purpose

- **Control lamps and more locally:** Matter devices appear as normal Home
  Assistant entities (light, switch, sensor).
- **Independent of Alexa:** control runs through your own server, not the
  Amazon cloud.

---

## Architecture

The Home Assistant "Matter" integration brings **no** controller of its own – it
needs a **Matter server** as its hub. That runs here as a separate service:

- **Server:** `ghcr.io/home-assistant-libs/python-matter-server`, host network
  (Matter needs mDNS and IPv6 on the LAN), port **5580** (WebSocket API).
- **Home Assistant** connects to it via `ws://127.0.0.1:5580/ws`.
- **Runtime data** (fabric certificates, device keys) lives under
  `services/smarthome/matter-server/data` – sensitive, so **gitignored and not
  in the installation package**.

Start:

```bash
docker compose -p smarthome -f compose/smarthome/matter.yml up -d
```

---

## Setup

Once, if not done yet (the installer points this out):

1. Start the Matter server (see above).
2. In Home Assistant choose **Settings → Devices & services → Add integration →
   "Matter (BETA)"**.
3. Enter **`ws://127.0.0.1:5580/ws`** as the server address. The config entry
   then shows as *loaded*.

---

## Pairing a device

Pairing needs the **Home Assistant app** on your phone (it does the initial
pairing via Bluetooth – the server itself needs no Bluetooth). Two cases:

**A) New device, not yet in any app:**

1. In the HA app: **Settings → Devices & services → Add device → Matter**.
2. Scan the **QR code** or enter the **11-digit code** on the device or
   packaging.
3. Follow the pairing flow (Wi-Fi credentials are handed over).

**B) Device already in the Alexa app (or another one):**

Matter allows **several controllers** at the same time. So you don't remove the
device from Alexa, you **share** it:

1. In the **Alexa app**, open the device → settings → "**Add as Matter device to
   another service**" (wording varies).
2. Alexa shows a **new one-time pairing code**.
3. Enter that code in the HA app under **Add device → Matter**.

The device then stays controllable in **both** systems.

---

## Amazon Basics bulbs

- Current Amazon Basics smart bulbs (e.g. A19/E26 colour, A60/E27, B22) are
  **Matter certified** and use **Matter over Wi-Fi** – **no Thread** needed, only
  this Matter server.
- Requirement: the bulb/packaging shows the **Matter logo** with a QR code.
  **Without** the Matter logo it's an older Alexa-only model – there is no local
  Home Assistant path for those.

---

## Thread (side note)

This server covers **Matter over Wi-Fi**. Some Matter devices use **Thread**
(a separate radio network) instead; those additionally need a **Thread border
router**. The Home Assistant Voice PE (see
[Voice PE "Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)) can do this in
principle but is not set up for it yet. Not needed for the Amazon Basics bulbs.

---

## Common problems

| Observation | Cause | Solution |
|---|---|---|
| Integration won't load | Matter server unreachable | is `matter-server` running? `docker ps`; check the address `ws://127.0.0.1:5580/ws` |
| Device not found while pairing | no Matter logo / Alexa-only device | only devices with Matter support work |
| "BETA" note / short switching delay | Matter in HA is still marked beta | normal; works reliably anyway |

---

## Further reading

- [Home Assistant](home-assistant.md) – the smart home hub
- [Zigbee2MQTT](zigbee2mqtt.md) – the other radio bridge (Zigbee)
