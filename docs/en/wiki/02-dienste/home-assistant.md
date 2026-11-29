# Home Assistant

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/home-assistant.md)

Home automation: show, control and automate devices.

---

## Goal

After this article you can open Home Assistant, control a device and know which
background programs belong to it.

---

## Requirements

The server is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Step by step

1. Open in a browser: `http://<server-ip>:8123`
2. Log in with your existing account (on the very first visit: create an
   account).
3. The overview dashboard shows your devices as tiles – tap/click for details;
   a slider or switch controls the device directly.
4. **Two background programs belong to it, without you operating them
   directly:**
   - **Zigbee2MQTT** – connects Zigbee radio devices (lamps, sensors, plugs) to
     Home Assistant. Own interface at `http://<server-ip>:8080`, useful for
     pairing a new Zigbee device.
   - **Mosquitto** – pure message broker between Zigbee2MQTT and Home
     Assistant; no interface of its own, never needs direct operation.

---

## Verification

The dashboard shows your devices, and switching (e.g. a lamp on/off) takes
effect on the real device within a few seconds.

---

## Common problems

- **A device doesn't react although Home Assistant shows it as "online":**
  usually a radio problem (device too far away, battery empty) rather than a
  software problem – check the device itself first.
- **A new Zigbee device won't pair:** start pairing mode in Zigbee2MQTT
  (`http://<server-ip>:8080`) **before** putting the device into pairing mode –
  not the other way round.
- **After a server restart a Zigbee device is briefly unreachable:** normal; the
  radio network rebuilds after the Zigbee2MQTT bridge restarts and the device
  should reconnect by itself within a minute or two.

---

## Undo

Changes to automations or devices can be traced in Home Assistant itself via
the history/logbook view (clock icon in the menu) and reverted step by step.
For a complete state before a larger change, see
[Restore](../04-betrieb/wiederherstellung.md).

---

## Service reference

### Purpose

Central home automation – devices, automations, dashboards; talks via MQTT to
Zigbee2MQTT and through it to the Zigbee devices.

### Architecture

Runs in Docker's host network (not in a bridge) because device discovery
(mDNS/SSDP) needs direct network access – same reason as Mosquitto and
Zigbee2MQTT.

### Fact sheet

| Field | Value |
|---|---|
| URL | `http://<server-ip>:8123/` (no TLS, host network) |
| Ports | `:8123` (host network, no separate Docker port mapping) |
| Compose file | `compose/smarthome/homeassistant.yml` |
| Container name | `homeassistant` |
| Image | `ghcr.io/home-assistant/home-assistant` with fixed release tag **and** digest (deliberate updates only) |
| Network | host network (`network_mode: host`) |
| Data directory | `services/smarthome/homeassistant/config` |
| Mounts | `/etc/localtime` (read-only), `config/mnemo/api-key.secret` (read-only, for the Mnemosyneum voice integration) |
| Installation type | **Home Assistant Container** (deliberately no HAOS/Supervisor – see "Known limitations") |

### Backup and restore

The `.storage/` directory (accounts, device registry, dashboards),
`secrets.yaml` and the recorder database are **not** restorable from Git
(deliberately excluded).

**Cold backup before a larger change** (e.g. a core update):

```bash
docker stop homeassistant
tar czf /root/ha-config-$(date -u +%Y%m%d-%H%M%S).tar.gz \
    -C services/smarthome/homeassistant/config .
docker start homeassistant
```

About 15 s downtime. **Rollback:** stop the container, restore the `config/`
content from the tar, set `image:` in `compose/smarthome/homeassistant.yml`
back to the previous digest (the old image stays local after a
`docker compose pull`), then `docker compose … up -d`.

After a **total loss without backup**: set up again, create the account again,
re-pair integrations.

### Users and passwords

Your own Home Assistant account, created during initial setup; can also be kept
in [Vaultwarden](vaultwarden.md).

**Reset a forgotten password:**

```bash
docker exec homeassistant python3 -m homeassistant --script auth -c /config list
docker exec homeassistant python3 -m homeassistant --script auth -c /config change_password <username> <new-password>
docker restart homeassistant
```

**Important – the restart is mandatory:** Home Assistant loads its credentials
into memory once at startup and checks logins against that in-memory copy.
`change_password` writes the new hash to the file immediately, but logins keep
failing with the **old** password until the next restart (verified: `invalid_auth`
despite the changed file, fixed only after `docker restart homeassistant`).
Back up `.storage/auth` and `.storage/auth_provider.homeassistant` first.

### API keys

- **Token "Alexa-Brücke"** (Alexa bridge): long-lived access token the
  [Alexa bridge](../07-sprache-ueberall/sprache-alexa.md) uses to send home
  questions to Assist. Stored only in `config/mnemo/alexa.json` (not in Git).
  Revoke: Profile → Security → Long-lived access tokens → delete it.
- `config/mnemo/api-key.secret` (mounted read-only) for the voice integration
  with Mnemosyneum – never the value itself in documentation.

### Local voice control

Speech recognition (Whisper) and speech output (Piper) run as separate
containers (`compose/smarthome/sprache.yml`, 127.0.0.1 only) and are connected
via the **Wyoming** integration; the Assist pipeline **"Mnemosyneum"** is the
default (agent `conversation.mnemosyneum`, routing between home commands and
knowledge questions). Setup: `scripts/sprache-einrichten.py`, details:
[Voice via Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

### Custom voice commands: heating

Out of the box, Assist does not map "heating" to any device when switching on/off,
and "to 22 degrees" only sets the target temperature (in "fan only" mode the
device then doesn't heat). Custom sentences
(`config/custom_sentences/de/mnemo_heizung.yaml`) and intents
(`config/intent_script.yaml`) control all heaters (`climate.*`) in the named
area. The sentences are German, for example:

- "(Kannst du) die Heizung im Badezimmer einschalten" → heating mode on
- "Schalte die Heizung im Badezimmer aus" → off
- "Stelle die Heizung im Badezimmer auf 22 Grad" → heating mode **and** target temperature
- "Stelle die Heizung im Badezimmer auf Lüften" → fan only
- **Timed ventilation:** "Lüfte das Badezimmer für 30 Minuten" – afterwards
  everything returns to the previous state (mode and target). A new timed
  command replaces the running one. Implemented by the script
  `script.mnemo_lueften_zeitweise` in the package
  `config/packages/mnemo_lueften.yaml`. Limits: restarting Home Assistant during
  the wait aborts it (heater stays in fan mode); manual changes during that time
  are overwritten at the end.
- Without a heater in the area: "… keine Heizung gefunden", no action.

Numbers work best as digits (Alexa and Whisper deliver them that way); whether
spelled-out numbers are converted is not tested.

### Custom voice commands: room climate

Out of the box, Assist only answers "how warm is it in …?" using thermostats.
Custom sentences in `config/custom_sentences/de/mnemo_raumklima.yaml` and the
intent `MnemoRaumKlima` read the **temperature and humidity sensors of the named
area** instead (including sensors assigned via their device; several are
averaged). Without a sensor or with the sensor offline you get an honest answer
instead of a guess.

Requirement: sensors are assigned to an **area** (device → area). After
changing the files: Developer tools → YAML → reload "Intent scripts" (Assist
loads the sentences on the next restart). The sentences apply to all voice
paths (Assist, Alexa bridge).

### Calendar: iCloud via CalDAV

The **CalDAV** integration adds calendars and tasks from a CalDAV server as
entities (`calendar.*`, `todo.*`) – usable in automations, announcements via
the voice satellite and on dashboards.

For **iCloud**: Settings → Devices & services → Add integration → **CalDAV**:

- **URL:** `https://caldav.icloud.com`
- **User:** your Apple ID (email)
- **Password:** an **app-specific password** (create it in your Apple account
  under "Sign-In and Security" → "App-Specific Passwords" – **not** your normal
  Apple password)
- **Verify SSL:** on

Other providers (Nextcloud `…/remote.php/dav`, Posteo, mailbox.org,
self-hosted) work the same with their CalDAV URL.

### Reverse proxy and TLS

**Not** behind the Mnemosyneum proxy – host network, direct access, no TLS.
Home Assistant also reaches the Mnemosyneum voice API directly via the host.

### Dependencies

[MQTT/Mosquitto](mqtt.md) (device communication),
[Zigbee2MQTT](zigbee2mqtt.md) (Zigbee bridge).

### Health check

Compose health check: `curl -f http://localhost:8123/manifest.json` every 30 s
(`start_period` 120 s because of recorder replay/HACS load time). A
deliberately weak but honest signal – "web server answers", not proof that all
integrations are loaded.

### Update process

Home Assistant is pinned to a fixed digest, so an update is always a
**deliberate** action:

1. Read the release notes of the skipped versions –
   `https://www.home-assistant.io/blog/` → "Breaking changes" of each monthly
   release. Does any affect an integration or `custom_component` used here?
2. Create a **cold backup** (see above).
3. Update HACS components that have updates first, restart HA once.
4. Pull the target version and read its digest:
   ```bash
   docker pull ghcr.io/home-assistant/home-assistant:<version>
   docker image inspect ghcr.io/home-assistant/home-assistant:<version> \
       --format '{{index .RepoDigests 0}}'
   ```
5. Set `image:` in `compose/smarthome/homeassistant.yml` to
   `:<version>@sha256:<digest>`, then
   ```bash
   docker compose -p smarthome \
       -f compose/smarthome/homeassistant.yml \
       -f compose/smarthome/mosquitto.yml \
       -f compose/smarthome/zigbee2mqtt.yml up -d homeassistant
   ```
6. Watch the start log (`docker logs -f homeassistant`) – recorder migration,
   setup errors. Then run `docker exec homeassistant python3 -m homeassistant
   --script check_config -c /config`, check the frontend, compare the number of
   entities/config entries with before, check MQTT/Zigbee.
7. Commit, with the breaking changes you read and the verification in the body.

### Known limitations

- **Home Assistant Container, no HAOS/Supervisor.** HAOS was evaluated
  (bare metal, KVM VM, Supervised) and rejected: Mnemosyneum is not a dedicated
  HA device – Home Assistant is one of many containers. No path to HAOS works
  without breaking the rest of the platform, and **no capability used here
  needs the Supervisor** – custom integrations, HACS and automations all run in
  the container; "add-ons" would only be another way of managing
  Zigbee2MQTT/Mosquitto/n8n, which already run as Git-tracked Compose services.
- No TLS (host network, reachable only on the LAN).
- The Mnemosyneum voice agent is set up as an integration
  (`conversation.mnemosyneum`) and is the default of the Assist pipeline; see
  [Voice via Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

---

## Further reading

- [Backups](../04-betrieb/backups.md) – what of Home Assistant is backed up
- [MQTT/Mosquitto](mqtt.md), [Zigbee2MQTT](zigbee2mqtt.md)
- [Music Assistant](music-assistant.md) – speakers as media players, music from Navidrome
