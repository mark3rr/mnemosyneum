# Mnemo-Terminal

🇬🇧 [English](README.md) · 🇩🇪 **Deutsch**

Aus einem **M5Stack Cardputer ADV** wird ein Taschengerät mit Tastatur: fragen und sprechen, Kalender, Notizen,
Todo-Listen, Wecker und Podcasts. Mit einem Mnemosyneum-Server, mit eigenen Diensten oder ganz ohne beides.

<p align="center"><img src="docs/bilder/uebersicht.png" alt="Neun Seiten des Mnemo-Terminals: Status, Fragen, Kalender, Notizen, Listen, Wecker, Podcast, Folgenliste und Einrichtung" width="720"></p>

## Was es kann

| Seite | Inhalt | Ohne Server |
|---|---|---|
| **STATUS** | Uhrzeit und Zustand des Servers | Uhrzeit und eigene Dienste |
| **FRAGEN** | tippen oder Esc halten und sprechen, Antwort wird vorgelesen | ja, mit [eigener KI](docs/handbuch.de.md#6-eigene-dienste-statt-server) |
| **EINKAUF** | Einkaufsliste lesen, Artikel vorschlagen | nein |
| **KALENDER** | die nächsten 14 Tage | ja, direkt aus Home Assistant |
| **NOTIZEN** | tippen, Enter, fertig | ja, auf der SD-Karte |
| **LISTEN** | Todo-Listen mit Haken; dazu Listen aus Apple Erinnerungen (iCloud) | lokale Listen ja, iCloud nein |
| **WECKER** | Wecker, Timer, 5 Minuten schlummern | ja, auch ohne Netz |
| **PODCAST** | suchen, abonnieren, laden und im Hintergrund hören, Einschlaf-Timer | ja |
| **SETUP** | WLAN, Passwort, Akku | ja |

Dazu: Anheben weckt das Display, Leichtschlaf spart Akku, optionales Passwort, eigener Name, eigenes Logo und
eigener Startton.

## In fünf Minuten starten

1. **Laden:** [`firmware/mnemo-terminal-1.2.1.bin`](firmware/mnemo-terminal-1.2.1.bin) für den M5Launcher, oder
   [`firmware/mnemo-terminal-1.2.1-usb.bin`](firmware/mnemo-terminal-1.2.1-usb.bin) zum Aufspielen per USB.
2. **Aufspielen:** siehe [Handbuch, Kapitel 2](docs/handbuch.de.md#2-firmware-aufspielen).
3. **WLAN eintragen:** Fn + 9 öffnet SETUP, Taste **n**, Netzname, Enter, Passwort, Enter.
4. **Loslegen:** Wecker, Notizen, Listen und Podcasts gehen sofort. Eine microSD-Karte (FAT32) sollte stecken.

In der Firmware stecken keine Adressen, Schlüssel oder Namen. Prüfsummen: [`firmware/SHA256SUMS`](firmware/SHA256SUMS).

## Anleitungen

- **[Handbuch](docs/handbuch.de.md):** aufspielen, einrichten, jede Seite, alle Tasten, Strom sparen, Datenschutz, Fehlersuche
- **[Technik](docs/technik.de.md):** Wege zum Server, Relais-Protokoll, Passwort, Bauen
- **[Vorlage der Einrichtungsdatei](sd-card/mnemo-setup.example.txt)**
- Mit Mnemosyneum-Server: [Wiki-Artikel](../../docs/wiki/11-extra-projekte/mnemo-terminal.md)

## Stand

Version **1.2.1**, 30.12.2026, läuft auf dem Cardputer ADV. Am Gerät bestätigt sind Fragen, Status, Startton, Ladeanzeige, SETUP und
Podcasts (suchen, laden, im Hintergrund hören). Die übrigen neuen Seiten sind vor allem im Simulator geprüft, eigene Dienste und der
Kalender direkt aus Home Assistant nur dort.
Der erste Cardputer (ohne ADV) wird mitgebaut, ist aber nicht erprobt; ihm fehlt der Bewegungssensor.

Der MP3-Decoder ist [minimp3](https://github.com/lieff/minimp3) (CC0). Die Lizenz des Projekts steht im
[Hauptverzeichnis](../../README.de.md).
