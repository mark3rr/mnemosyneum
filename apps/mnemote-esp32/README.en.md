# Mnemote

A minimalist touch control panel for Home Assistant, built on the
**Waveshare ESP32-C6-Touch-LCD-1.47**.

Home Assistant is the central instance for all devices, states, and
automations. The ESP32 is deliberately kept "dumb": it displays state and
sends commands to Home Assistant. All actual smart-home logic lives in
Home Assistant.

> German documentation: [README.de.md](README.de.md)

## Why this project

Off-the-shelf smart-home panels are often cluttered, colorful, and slow.
Mnemote aims for the opposite: fast, calm, black-and-white, with
few large touch targets and no unnecessary frills.

## Feature scope (planned/current)

See [PROJECT.md](PROJECT.md) for the current implementation status.

- Lights on/off, brightness
- Switches / outlets
- Trigger scenes
- Climate (show/set temperature)
- Covers (open/close/stop)
- Media player / TV (depending on the specific HA integration)
- Battery, Wi-Fi, and connection status

The firmware is not tailored to a single device — it drives a small,
configurable selection of Home Assistant entities.

## Hardware

Waveshare ESP32-C6-Touch-LCD-1.47 — see [hardware/](hardware/) and
[docs/en/hardware.md](docs/en/hardware.md) for details.

## Development

This project is built with **ESP-IDF** (not Arduino) and **LVGL**. See
[docs/en/installation.md](docs/en/installation.md) for build/flash
instructions, and [CLAUDE.md](CLAUDE.md) for the technical project
overview for future development sessions.

## Documentation

| Topic | Deutsch | English |
|---|---|---|
| Hardware | [docs/de/hardware.md](docs/de/hardware.md) | [docs/en/hardware.md](docs/en/hardware.md) |
| Installation | [docs/de/installation.md](docs/de/installation.md) | [docs/en/installation.md](docs/en/installation.md) |
| Home Assistant | [docs/de/home-assistant.md](docs/de/home-assistant.md) | [docs/en/home-assistant.md](docs/en/home-assistant.md) |
| UI | [docs/de/ui.md](docs/de/ui.md) | [docs/en/ui.md](docs/en/ui.md) |
| Updates (OTA) | [docs/de/ota.md](docs/de/ota.md) | [docs/en/ota.md](docs/en/ota.md) |
| Troubleshooting | [docs/de/troubleshooting.md](docs/de/troubleshooting.md) | [docs/en/troubleshooting.md](docs/en/troubleshooting.md) |
| Decisions | [docs/de/decisions.md](docs/de/decisions.md) | [docs/en/decisions.md](docs/en/decisions.md) |

## Status

Actively in development. See [CHANGELOG.md](CHANGELOG.md) and
[docs/session-report.md](docs/session-report.md).

## Relation to Mnemosyneum

Mnemote is part of the larger, personal Mnemosyneum project, but is
deliberately built as a standalone, simple Home Assistant controller —
no custom backend, no AI agent, no cloud.
