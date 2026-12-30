# Mnemo-Terminal

🇬🇧 **English** · 🇩🇪 [Deutsch](README.de.md)

Turns an **M5Stack Cardputer ADV** into a pocket device with a keyboard: ask and talk, calendar, notes, to-do lists,
alarm clock and podcasts. With a Mnemosyneum server, with services of your own, or without either. The device's
interface is German.

<p align="center"><img src="docs/bilder/uebersicht.png" alt="Nine pages of the Mnemo-Terminal: status, questions, calendar, notes, lists, alarm clock, podcast player, episode list and setup" width="720"></p>

## What it does

| Page | Content | Without a server |
|---|---|---|
| **STATUS** | time and state of the server | time and your own services |
| **FRAGEN** (ask) | type, or hold Esc and talk; the answer is read aloud | yes, with [an AI of your own](docs/handbook.en.md#6-services-of-your-own-instead-of-a-server) |
| **EINKAUF** (shopping) | read the shopping list, propose items | no |
| **KALENDER** (calendar) | the next 14 days | yes, straight from Home Assistant |
| **NOTIZEN** (notes) | type, Enter, done | yes, on the SD card |
| **LISTEN** (lists) | to-do lists with ticks; also lists of Apple Reminders (iCloud) | local lists yes, iCloud no |
| **WECKER** (alarm clock) | alarms, timers, five minutes of snooze | yes, also without a network |
| **PODCAST** | search, subscribe, download and listen in the background, sleep timer | yes |
| **SETUP** | Wi-Fi, password, battery | yes |

Also: picking it up wakes the screen, light sleep saves the battery, optional password, your own name, logo and start sound.

## Start in five minutes

1. **Download** [`firmware/mnemo-terminal-1.2.1.bin`](firmware/mnemo-terminal-1.2.1.bin) for the M5Launcher, or
   [`firmware/mnemo-terminal-1.2.1-usb.bin`](firmware/mnemo-terminal-1.2.1-usb.bin) for flashing over USB.
2. **Install it:** see [handbook, chapter 2](docs/handbook.en.md#2-installing-the-firmware).
3. **Enter your Wi-Fi:** Fn + 9 opens SETUP, key **n**, network name, Enter, password, Enter.
4. **Go:** alarms, notes, lists and podcasts work at once. A microSD card (FAT32) should be inserted.

The firmware contains no addresses, keys or names. Checksums: [`firmware/SHA256SUMS`](firmware/SHA256SUMS).

## Guides

- **[Handbook](docs/handbook.en.md):** installing, setting up, every page, all keys, saving power, privacy, troubleshooting
- **[Technical notes](docs/technical.en.md):** ways to the server, relay protocol, password, building
- **[Template of the setup file](sd-card/mnemo-setup.example.txt)**
- With a Mnemosyneum server: [wiki article](../../docs/en/wiki/11-extra-projekte/mnemo-terminal.md)

## State

Version **1.2.1**, 30 December 2026, runs on the Cardputer ADV. Confirmed on the device: questions, status, start sound, charging display,
SETUP and podcasts (searching, downloading, listening in the background). The other new pages were mostly tested in the simulator, services of
your own and the calendar straight from Home Assistant only there.
The first Cardputer (not the ADV) is supported by the build but untested; it has no motion sensor.

The MP3 decoder is [minimp3](https://github.com/lieff/minimp3) (CC0). The licence of the project is in the
[main directory](../../README.md).
