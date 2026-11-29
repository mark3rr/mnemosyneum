# MQTT (Mosquitto)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/mqtt.md)

The message hub between Zigbee2MQTT and Home Assistant – not a service you use
directly, but one without which home automation doesn't work.

---

## Goal

After this article you understand Mosquitto's role and know where to look when
Zigbee devices stop responding.

---

## Requirements

None – this service is not operated directly, only used in the background.

---

## What does Mosquitto do?

Mosquitto is an MQTT broker: a kind of digital notice board on which
Zigbee2MQTT posts messages about the state of each Zigbee device ("lamp X is
on") and which Home Assistant reads to trigger automations. Without Mosquitto,
Zigbee2MQTT and Home Assistant could not talk to each other.

---

## Common problems

- **Zigbee devices don't respond, Home Assistant shows them as "unavailable":**
  usually a problem with Zigbee2MQTT or the Zigbee bridge itself, not with
  Mosquitto – see [Zigbee2MQTT](zigbee2mqtt.md), [Home Assistant](home-assistant.md).
- **The Mosquitto container isn't running:** check `docker ps --filter
  name=mosquitto`, then `docker logs mosquitto`.

---

## Undo

Not applicable – Mosquitto runs in the background without user interaction.

---

## Service reference

### Purpose

MQTT broker (message relay) between Zigbee2MQTT and Home Assistant.

### Architecture

Runs in Docker's host network like Home Assistant and Zigbee2MQTT – all three
talk directly via `localhost`, no Docker bridge network in between.

### Fact sheet

| Field | Value |
|---|---|
| URL | no web UI – pure messaging protocol |
| Ports | `:1883` (host network, standard MQTT port) |
| Compose file | `compose/smarthome/mosquitto.yml` |
| Container name | `mosquitto` |
| Image | `eclipse-mosquitto:2` |
| Network | host network (`network_mode: host`) |
| Data directories | `services/smarthome/mosquitto/{config,data,log}` |

### Backup and restore

The configuration is in Git (`services/smarthome/mosquitto/config`) – after a
loss, simply restart; no valuable persistent state (pure message relay, no
history that could be lost).

### Users

**Login required** – one user per service: `homeassistant` and `zigbee2mqtt`.
Anonymous connections on port 1883 are rejected. The health check uses a second
listener only on `127.0.0.1:1884`: anonymous, but allowed to write only the
topic `healthcheck`.

### Passwords

`sudo bash scripts/mqtt-zugang.sh` creates users with random passwords (existing
ones are kept). Plain text only in `config/mnemo/mqtt-zugang.secret` (0600, not
in Git), hashed in `services/smarthome/mosquitto/config/passwd`. Zigbee2MQTT
reads its credentials from `data/secret.yaml` (`!secret`). Home Assistant:
Settings → Devices & services → MQTT → reconfigure with user `homeassistant` –
or `sudo bash scripts/mqtt-zugang.sh --home-assistant` (switches the existing
entry automatically; HA restarts briefly).

**New device** (e.g. an ESP with MQTT): add a user to `BENUTZER=(…)` in the
script, run the script, `docker restart mosquitto`.

### Reverse proxy and TLS

Not behind the Mnemosyneum proxy – purely internal protocol between services on
the same host, no browser access.

### Dependencies

Used by [Zigbee2MQTT](zigbee2mqtt.md) and [Home Assistant](home-assistant.md);
has no dependencies itself.

### Health check

`mosquitto_pub` to `127.0.0.1:1884` (local listener, see above) every 30 s.

### Update process

```bash
docker compose -p smarthome -f compose/smarthome/mosquitto.yml pull
docker compose -p smarthome -f compose/smarthome/mosquitto.yml up -d
```

### Maintenance

No regular manual tasks.

### Known limitations

Earlier versions ran the broker with `allow_anonymous true`. The former reason
("reachable only in the host network") was wrong: `network_mode: host` means
port 1883 is open on the whole home network – any device on the Wi-Fi could have
switched Zigbee devices (found by a security check). No per-user ACLs: both
services need almost all topics anyway.

---

## Further reading

- [Zigbee2MQTT](zigbee2mqtt.md) – the main user of this broker
- [Home Assistant](home-assistant.md) – the second user
