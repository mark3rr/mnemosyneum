# Zigbee2MQTT

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/zigbee2mqtt.md)

The bridge between your Zigbee radio devices (lamps, sensors, switches) and
Home Assistant.

---

## Goal

After this article you know where to find Zigbee2MQTT's own web interface and
what to do when a device stops responding.

---

## Requirements

The server runs and is reachable on your home network. A Zigbee USB stick is
plugged in (without one the installer skips Zigbee2MQTT).

---

## Step by step

1. Open in a browser: `http://<server-ip>:8080/` (Zigbee2MQTT's own interface,
   no HTTPS).
2. Under "Devices" you see all paired Zigbee devices and their status.
3. Pair new devices: enable "Permit join", put the device into pairing mode
   (see the device's manual).

---

## Verification

Your Zigbee devices appear both here and in Home Assistant with their current
status.

---

## Common problems

- **Device "unreachable":** the radio network rebuilds after a restart – usually
  resolves itself within a minute or two.
- **A new device won't pair:** "Permit join" must be active while the device
  itself is put into pairing mode (timing).
- **Stick unplugged or briefly disconnected:** Zigbee2MQTT exits when that
  happens. As soon as the stick is back, a udev rule restarts the container
  automatically (`99-mnemosyneum-zigbee.rules` →
  `mnemosyneum-zigbee-reconnect`). Docker alone can't do this: its restart
  attempt comes while the stick is still missing, and then it gives up. Check
  with `journalctl -u mnemosyneum-zigbee-reconnect`.

---

## Undo

Remove a device under "Devices" → select device → "Remove".

---

## Service reference

### Purpose

Zigbee radio bridge – translates between the Zigbee radio protocol (via a USB
dongle) and MQTT so Home Assistant can control the devices.

### Architecture

Runs in Docker's host network with direct USB passthrough of the Zigbee dongle –
no Docker bridge network, because USB device access requires it.

### Fact sheet

| Field | Value |
|---|---|
| URL | `http://<server-ip>:8080/` (no TLS) |
| Ports | `:8080` (host network, web frontend) |
| Compose file | `compose/smarthome/zigbee2mqtt.yml` |
| Container name | `zigbee2mqtt` |
| Image | `koenkk/zigbee2mqtt` |
| Network | host network (`network_mode: host`) |
| Data directory | `services/smarthome/zigbee2mqtt/data` |
| Mounts | USB passthrough: `/dev/serial/by-id/<your stick>` → `/dev/ttyUSB0` |

### Backup and restore

`services/smarthome/zigbee2mqtt/data` (pairing database, network key) is kept,
with two exceptions: `database.db` and `state.json` are deliberately excluded via
`.gitignore` (runtime data). If these two files are lost, all Zigbee devices must
be paired again.

### Users, passwords, API keys

No login on the web interface. Its MQTT credentials come from `data/secret.yaml`
(see [MQTT](mqtt.md)).

### Reverse proxy and TLS

Not behind the Mnemosyneum proxy – reachable directly on `:8080`, no TLS.

### Dependencies

[MQTT/Mosquitto](mqtt.md) (message relay to Home Assistant), a physical Zigbee
USB dongle (e.g. Sonoff Zigbee 3.0 USB Dongle Plus).

### Health check

No Docker health check defined.

### Update process

```bash
docker compose -p smarthome -f compose/smarthome/zigbee2mqtt.yml pull
docker compose -p smarthome -f compose/smarthome/zigbee2mqtt.yml up -d
```

### Troubleshooting

For persistent problems: check `docker logs zigbee2mqtt` for radio protocol
errors; check the USB dongle connection physically.

### Known limitations

No TLS (LAN only). No Docker health check.

---

## Further reading

- [MQTT/Mosquitto](mqtt.md) – the message relay behind it
- [Home Assistant](home-assistant.md) – where devices are actually controlled
