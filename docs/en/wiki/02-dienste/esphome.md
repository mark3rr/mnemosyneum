# ESPHome

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/esphome.md)

**Not implemented yet.** This article documents the planned, not yet existing
state – no service to try out.

---

## Goal

After this article you know that ESPHome is planned but not installed, and
where the current planning stands.

---

## Requirements

Not applicable – there is nothing to set up yet.

---

## Status

ESPHome is intended as a future extension for self-built/flashed ESP32/ESP8266
devices (firmware management + Home Assistant integration), but **deliberately
postponed** – not for technical reasons but by prioritization behind the
knowledge system work. No Compose file, no container and no configuration exist
at the moment.

---

## Service reference

### Purpose (planned)

Firmware management and flashing for ESP32/ESP8266-based DIY devices, with
native Home Assistant integration.

### Architecture

Not designed yet. Would probably follow the same pattern as Zigbee2MQTT (host
network or its own bridge network, decided at implementation time).

### Fact sheet, backup, users, proxy, health check, updates

Not applicable – no running service, no ports, no Compose file, no container.

### Dependencies

Probably [Home Assistant](home-assistant.md) for device integration.

### Known limitations

The service doesn't exist. Priority: low, planned effort: large (own sprint for
the Compose service, flashing the first device, documentation); no fixed date
at the moment.

---

## Further reading

- [Home Assistant](home-assistant.md) – the intended integration point
