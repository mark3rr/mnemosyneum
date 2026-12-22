# Mnemote

Ein minimalistisches Touch-Bedienpanel für Home Assistant, gebaut auf dem
**Waveshare ESP32-C6-Touch-LCD-1.47**.

Home Assistant ist die zentrale Instanz für alle Geräte, Zustände und
Automationen. Der ESP32 ist bewusst "dumm" gehalten: er zeigt Zustände an
und sendet Befehle an Home Assistant. Die eigentliche Smart-Home-Logik lebt
ausschließlich in Home Assistant.

> Englische Dokumentation: [README.en.md](README.en.md)

## Warum dieses Projekt

Handelsübliche Smart-Home-Panels sind oft überladen, bunt und langsam.
Mnemote soll das Gegenteil sein: schnell, ruhig, schwarz-weiß,
mit wenigen, großen Touchflächen und ohne unnötigen Schnickschnack.

## Funktionsumfang (geplant/aktuell)

Siehe [PROJECT.md](PROJECT.md) für den aktuellen Umsetzungsstand.

- Licht ein/aus, Helligkeit
- Steckdosen
- Szenen auslösen
- Klima (Temperatur anzeigen/einstellen)
- Rollläden (öffnen/schließen/stopp)
- Media Player / Fernseher (abhängig von der jeweiligen HA-Integration)
- Akku-, Wi-Fi- und Verbindungsstatus

Die Firmware ist nicht auf ein einzelnes Gerät zugeschnitten, sondern
bedient eine kleine, konfigurierbare Auswahl an Home-Assistant-Entities.

## Hardware

Waveshare ESP32-C6-Touch-LCD-1.47 — Details siehe
[hardware/](hardware/) und [docs/de/hardware.md](docs/de/hardware.md).

## Entwicklung

Dieses Projekt wird mit **ESP-IDF** (nicht Arduino) und **LVGL** entwickelt.
Siehe [docs/de/installation.md](docs/de/installation.md) für Build- und
Flash-Anleitung, sowie [CLAUDE.md](CLAUDE.md) für die technische
Projektübersicht für zukünftige Entwicklungssessions.

## Dokumentation

| Thema | Deutsch | English |
|---|---|---|
| Hardware | [docs/de/hardware.md](docs/de/hardware.md) | [docs/en/hardware.md](docs/en/hardware.md) |
| Installation | [docs/de/installation.md](docs/de/installation.md) | [docs/en/installation.md](docs/en/installation.md) |
| Home Assistant | [docs/de/home-assistant.md](docs/de/home-assistant.md) | [docs/en/home-assistant.md](docs/en/home-assistant.md) |
| UI | [docs/de/ui.md](docs/de/ui.md) | [docs/en/ui.md](docs/en/ui.md) |
| Updates (OTA) | [docs/de/ota.md](docs/de/ota.md) | [docs/en/ota.md](docs/en/ota.md) |
| Fehlerbehebung | [docs/de/troubleshooting.md](docs/de/troubleshooting.md) | [docs/en/troubleshooting.md](docs/en/troubleshooting.md) |
| Entscheidungen | [docs/de/decisions.md](docs/de/decisions.md) | [docs/en/decisions.md](docs/en/decisions.md) |

## Status

Aktiv in Entwicklung. Siehe [CHANGELOG.md](CHANGELOG.md) und
[docs/session-report.md](docs/session-report.md).

## Bezug zu Mnemosyneum

Mnemote ist Teil des größeren, persönlichen Mnemosyneum-Projekts,
wird aber bewusst als eigenständiger, einfacher Home-Assistant-Controller
gebaut — ohne eigenes Backend, ohne KI-Agent, ohne Cloud.
