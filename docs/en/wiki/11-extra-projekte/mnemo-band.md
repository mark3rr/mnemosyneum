# Mnemo-Band (wrist companion)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-band.md)

An M5StickC on a wrist strap as a small Mnemosyneum companion: clock, server
health, shopping list and focus timer in the Mnemosyneum look (black ground,
violet and cyan). **Extra project** (see the German
[overview](../../../wiki/11-extra-projekte/uebersicht.md)), **in active
development**.

---

## Goal

After this article you know what the band shows, how to use it, how it gets
new firmware and where the source code is.

---

## Prerequisites

- To use it: none. Set up Wi-Fi once (see below).
- To change the firmware: ESP-IDF 5.5 with the `esp32` toolchain
  (`install.sh esp32`) and LVGL 8, see `README.en.md` in the project archive.

---

## Step by step

1. **Set up Wi-Fi:** on first start (or hold the side button while switching
   on) the band opens the Wi-Fi `Mnemo-Band-Setup`. Join it with a phone,
   open `http://192.168.4.1`, enter Wi-Fi name and password. The band
   restarts.
2. **Change pages:** the big M5 button on the front turns the screen on and
   pages through **Clock → Server → Shopping → Focus → Settings**.
3. **Clock:** time, date, battery, and a dot for server health. A long press
   of the side button turns **offline mode** on or off (Wi-Fi fully off).
4. **Server:** CPU with temperature, RAM, services (healthy/total), night
   shift. Refreshes every 10 s on this page.
5. **Shopping:** the open items of the list "Einkaufen". Side button = next
   item, long press = tick. Ticks stay **on the band only**; the real list is
   not changed. The list is kept on the band and readable in the shop without
   Wi-Fi.
6. **Focus:** timer 25 / 15 / 5 / 50 min. Side button = start / pause, long
   press = other length or reset. At the end the screen pulses and the LED
   blinks.
7. **Raise the wrist** to turn the screen on (screen turns up within 2 s).
   It goes dark after 10 s. The power key turns it off at once.
8. **Settings:** side button = next item, long press = change value.
   **Orientation** auto / fixed 1 / fixed 2 (fixed picture direction for
   the wrist you wear it on), **raise** normal / sensitive / off, **Wi-Fi**
   on / off. The firmware version is shown top right.

---

## Check

- After start the clock page briefly shows `Mnemo-Band <version>`.
- The dot under the time is cyan with "Mnemosyneum ok" next to it.
- The server page shows data a few seconds old.

---

## Common problems

| Shown | Meaning | Fix |
|---|---|---|
| "unterwegs" | home Wi-Fi not found | normal away from home; the band searches less and less often (up to every 30 min), no alarm |
| "Offline-Modus" | Wi-Fi switched off by hand | long press the side button on the clock page |
| "Server offline" (red) | Wi-Fi there, server unreachable three times | check the server |
| "Update-Fehler ESP_ERR_…" | firmware update failed | read the log over USB |
| no shopping page | no list key set | write the key over USB (see below) |
| text upside down | band held too flat | hold it upright briefly; the picture follows the long edge on top |

---

## Undo

The original M5Stack firmware is backed up (`backup/original-firmware.bin` in
the local project folder, not in the archive) and can be written back with
`esptool.py write_flash 0 …`.

---

## Service reference

### Purpose

A glance at the wrist instead of the phone: the time, whether the server is
healthy, what is on the shopping list, and a focus timer without distraction.

### Architecture

**Does not run on Mnemosyneum**; a separate ESP32 (ESP-IDF + LVGL, no
Arduino). It only speaks HTTPS to the server, checked against its root CA:

- `GET /api/stats` (like the dashboard, no key) for server health
- `GET /v1/band/einkaufen` for the shopping list, with **a key of its own**
  for that route only (ADR-0204)
- firmware updates from `https://<server>/extra-projekte/mnemo-band-ota/`

**Battery:** the cell is small (80 mAh). Wi-Fi is only on when there is work
(time every 6 h, server data when you look, every 15 min in the background
for the warning LED). In between the CPU sleeps.

**Updates over Wi-Fi:** the band loads `version.txt` and `mnemo-band.bin`
from the OTA folder 20 s after start, every 6 h, or at once when the M5
button is held for 1 s. The image's version must match `version.txt`. If the
new firmware does not reach Wi-Fi, the bootloader goes back to the previous
one. While a focus timer runs, the restart waits.

### Fact sheet

| Field | Value |
|---|---|
| Hardware | M5StickC (ESP32-PICO-D4, 4 MB flash, ST7735S 80×160, AXP192, BM8563, MPU6886) on a strap |
| Firmware | ESP-IDF v5.5.5 (target `esp32`), LVGL 8.4; version shown briefly after start |
| Updates | over Wi-Fi from `extra-projekte/mnemo-band-ota/` (two OTA slots, rollback) |
| Network | Wi-Fi, outgoing HTTPS to the server only |
| Status | In development. Tested: display, Wi-Fi setup, time, Wi-Fi update, orientation. Shopping list fetch (1.1.0). Open: raise to wake from 1.1.2 (1.1.1 was too strict), offline mode, ticking, battery life. |
| Project archive | [`mnemo-band.zip`](https://mnemosyneum.fritz.box/extra-projekte/mnemo-band.zip) (source, docs DE/EN, no credentials) |

### Backup and restore

Build and flash from the project archive (`idf.py flash`, then over Wi-Fi).
Wi-Fi data, list key and the stored list live only in the band's flash (NVS).
After erasing, set up Wi-Fi and write the key again.

### Users / passwords / API keys

- **Wi-Fi password:** entered only on the setup page, kept only in NVS.
- **List key:** API client `band` with scope `band` (ADR-0204). Written over
  the USB console (`liste-schluessel <key>`, 115200 baud) and never printed.
  `liste-schluessel -` removes key and list. Never in files or git.

### Reverse proxy and TLS

None of its own. The band uses the existing Caddy addresses and carries the
server's root CA in the firmware (`main/mnemo_root.pem`, a public
certificate).

### Dependencies

Clock and focus timer work without the server. The server page and warning
LED need `/api/stats`; the shopping page needs `/v1/band/einkaufen` and the
iPhone app's list sync.

### Health check

The band listens on no port. State on the display: dot under the time, data
age on the server page, version after start.

### Known limitations

- **Firmware images are not signed.** Whoever can write to the OTA folder can
  update the band (admin access to the share).
- **No umlauts in the font:** the built-in font is ASCII only; ä/ö/ü/ß show as
  ae/oe/ue/ss.
- **Ticks are local only:** on purpose; only the iPhone app changes the real
  list.
- **Large dark colour areas** look blue on this LCD, so black ground with
  colour as accent only.
