# ESPHome

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/esphome.md)

Flash ESP32 and ESP8266 devices with ESPHome. The local agent can prepare
the job, but nothing is flashed until you approve it (ADR-0144).

---

## Goal

After this article you can review, approve or reject a flash request, and you
know why the agent cannot flash by itself.

---

## Requirements

- The installer has run (creates `/var/lib/mnemo-esphome`, pulls the ESPHome
  image and creates the secrets file).
- `/etc/mnemosyneum/esphome-secrets.yaml` holds your Wi-Fi details
  (`wifi_ssid`, `wifi_password`). The file is owned by root and not in Git.
- The target is one of:
  - **over Wi-Fi (OTA):** the device already runs ESPHome. The target is its
    IP address.
  - **over USB cable:** first flash. The device is plugged into the server,
    the target is `usb:<name>` (list: `mnemo esp geraete`).

---

## Step by step

1. **A request is created.** Either by the local agent, e.g.
   `MNEMO_AGENT_STUFE=netz MNEMO_AGENT=lokal mnemo task "Find my ESP32 and
   write an ESPHome config with a temperature sensor, then flash it"`,
   or by hand: `sudo scripts/esphome/flash.py neu device.yaml 192.168.178.50`.
2. **You get a push message** "ESP flashen?".
3. **Open the "ESP flashing" page** (dashboard tile, address `/esphome`) or
   use `mnemo esp liste`.
4. **Read the configuration** and tap **Validate**: ESPHome checks it,
   passwords are hidden in the output (terminal: `mnemo esp zeigen <id>`).
5. **Approve and flash** (terminal: `mnemo esp freigeben <id>`). The first
   compile takes about a minute, later ones are faster. At the end a push
   message says "ESP geflasht" or "Flashen fehlgeschlagen".
6. If the request is wrong: **Reject** (`mnemo esp ablehnen <id>`). The
   request is deleted.

---

## Verification

The request shows "flashed". The device then joins the Wi-Fi and appears in
Home Assistant under *Devices & services* as an ESPHome device.

---

## Common problems

- **"wird von einem anderen Dienst benutzt (Zigbee) – gesperrt":** that is
  the Zigbee stick. It also sits on a USB serial port and is never flashed.
  Plug the ESP board into another USB port and use the right name from
  `mnemo esp geraete`.
- **"Failed to upload" with an IP address:** the device is not reachable or
  does not run ESPHome yet. Flash it once over USB.
- **Configuration invalid, "secret … not defined":** the entry is missing in
  the secrets file.
- **The agent writes Wi-Fi passwords into the file:** the tool refuses that.
  Only `!secret wifi_ssid` / `!secret wifi_password` are allowed.

---

## Undo

A flashed device can only be changed by flashing again (a different
configuration as a new request). Finished requests are removed after 30 days;
open ones stay until you decide.

---

## Service reference

### Purpose

Build and install firmware for DIY devices (sensors, switches), prepared by
the local agent, triggered only by you.

### Architecture

- **Agent** (`scripts/agents/lokal_agent.py`, tool `flash_anfordern`): only
  leaves a request (YAML + target) in its sandbox. It has no Docker, no USB
  and no Wi-Fi details.
- **`scripts/agents/lokal.sh`** passes the request to
  `scripts/esphome/flash.py einreihen` after the run.
- **`scripts/esphome/flash.py`** (root only): queue under
  `/var/lib/mnemo-esphome/anfragen`, target check, push message, compile and
  flash in the ESPHome container.
- **Page `/esphome`** of the Job API and **`mnemo esp`** for approval.

### Fact sheet

| | |
|---|---|
| Image | `ghcr.io/esphome/esphome` 2026.11.2, pinned by digest |
| Runs | only during a validation or a flash (`docker run --rm`) |
| Network | host (OTA in the home network, one-time toolchain download) |
| Data | `/var/lib/mnemo-esphome` (requests, build cache ~1–2 GB) |
| Secrets | `/etc/mnemosyneum/esphome-secrets.yaml` (root, 0600) |
| Page | `/esphome` (admins only) |

### Backup and restore

Not needed: requests are short-lived and the build cache is rebuilt. The
secrets file is private and does not belong in the repository.

### Users and passwords

The page needs a Job API key with admin rights. The Wi-Fi details live only
in the secrets file and exist in the build folder only during a run.

### Reverse proxy and TLS

`/esphome` is listed in the `@jobapi` matcher of `services/system/proxy/Caddyfile`.

### Dependencies

Docker, [Local agent](../06-mnemo/lokaler-agent.md) (optional, for requests),
push (optional), [Home Assistant](home-assistant.md) to integrate the devices
later.

### Health check

No permanent service. Function test: `mnemo esp geraete` and a request with
**Validate**.

### Update process

New ESPHome version: set `ESPHOME_IMAGE` in `scripts/esphome/flash.py` to the
new digest, test once with **Validate**, commit.

### Known limitations

- No ESPHome dashboard. Configurations are written by the agent or by you.
- USB block list: the port from the Zigbee2MQTT configuration and anything
  that calls itself a Zigbee/Thread radio stick.

---

## Further reading

- [Local agent](../06-mnemo/lokaler-agent.md) – prepares requests
- [Home Assistant](home-assistant.md) – integrates the devices
- [Service overview](../../../wiki/01-systemueberblick/service-uebersicht.md)
