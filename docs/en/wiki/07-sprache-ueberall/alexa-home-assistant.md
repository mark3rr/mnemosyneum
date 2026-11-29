# Alexa and Home Assistant: controlling lamps in both (Matterbridge)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/alexa-home-assistant.md)

A Zigbee lamp can only be in **one** network – on the Hue bridge, on Zigbee2MQTT or on the Echo.
If it's on the Echo, Home Assistant (and with it Nemo, apps, automations) can't reach it. For a
lamp to work in **both**, it's connected to Home Assistant, and Alexa gets it via a bridge:

- **Hue lamps** on the Hue bridge: via the Hue skill in the Alexa app.
- **Wi-Fi/Matter lamps** (Govee, Tapo …): via the vendor skill or Matter directly in Alexa.
- **All others** (e.g. IKEA on Zigbee2MQTT): via **Matterbridge**. It passes selected Home
  Assistant lamps to Alexa as Matter devices – completely local, without cloud.

---

## Goal

A lamp from Home Assistant also appears in Alexa and can be switched there.

---

## Usage: releasing another lamp for Alexa

1. In Home Assistant, add the label **"Alexa"** to the lamp **entity** (Settings → Entities →
   lamp → Labels). Only the entity, not the whole device – otherwise extra switches (power-on
   behaviour, identify …) come along.
2. Restart Matterbridge: `docker restart matterbridge`
3. After a short while the lamp appears in the Alexa app (under the already paired
   "Matterbridge").

---

## One-time setup (administrator)

1. **Start:** `docker compose -p smarthome -f compose/smarthome/matterbridge.yml up -d`
   (optionally set the network interface for mDNS in `config/mnemo/matterbridge.env`:
   `MNEMO_LAN_IF=<interface>`).
2. **Install the HA plugin:**
   `docker exec matterbridge npm install -g matterbridge-hass@<version> --omit=dev` and
   `docker exec matterbridge matterbridge --add matterbridge-hass`.
3. Create **its own HA token** (Profile → Security → long-lived token) and set the plugin
   configuration
   `services/smarthome/matterbridge/data/matterbridge/matterbridge-hass.config.json`:
   `host` = `ws://127.0.0.1:8123`, `token`, `filterByLabel` = `Alexa`.
   `docker restart matterbridge`.
4. **Pair with Alexa:** the log shows the pairing code
   (`docker logs matterbridge | grep "Manual pairing code"`). Alexa app → Devices → "+" → Add
   device → Matter → "Enter code".

---

## Common problems

- **Alexa offers "Connect IKEA … lamp":** do **not** tap it – the Echo would take over the lamp
  via its own Zigbee hub, and it would drop out of Home Assistant.
- **Lamp missing in Alexa:** label on the entity? The log says "doesn't have the label …
  Skipping" for every lamp without the label.
- **Duplicate or dead entries in Alexa:** Hue rooms come along as separate "devices" via the Hue
  skill; empty Hue rooms lead to "device is unresponsive" – delete empty rooms on the Hue
  bridge.
- **Getting an IKEA lamp back from the Echo:** remove it in the Alexa app, open pairing in
  Zigbee2MQTT, switch the lamp off/on six times at one-second intervals, leave it on the last
  time.

---

## Security

- Matterbridge's web interface (port 8283) listens only on `127.0.0.1` – plugins can be
  installed through it.
- Token, Matter certificates and storage live under `services/smarthome/matterbridge/data/`
  (not in Git, not in the package).

---

## Undo

Remove "Matterbridge" in the Alexa app;
`docker compose -p smarthome -f compose/smarthome/matterbridge.yml down`; delete the HA token
"Matterbridge" in the HA profile.

---

## Further reading

- [Voice via Home Assistant](sprache-home-assistant.md)
- [Smart bulbs](../02-dienste/smarte-leuchtmittel.md)
- [Matter](../02-dienste/matter.md)
