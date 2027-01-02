<p align="center">
  <img src="docs/assets/banner.png" alt="Mnemosyneum – dein eigener Heimserver: lokale KI, Medien und Smart Home" width="100%">
</p>

<p align="center">
  <img alt="License AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-48e0ff?style=flat-square&labelColor=060912">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-ohne%20Cloud-9b7bff?style=flat-square&labelColor=060912">
  <img alt="Debian 12/13" src="https://img.shields.io/badge/Debian-12%20%7C%2013-7aa6ff?style=flat-square&labelColor=060912">
  <img alt="Vibe-Coding mit Claude Code, GPT und Codex" src="https://img.shields.io/badge/vibe--coded-Claude%20Code%20%2B%20GPT%20%2B%20Codex-48e0ff?style=flat-square&labelColor=060912">
</p>

# Mnemosyneum

🇬🇧 [English](README.md) · 🇩🇪 **Deutsch**

**Dein Heimserver für Fotos, Musik, Smart Home und lokale KI.**
Stell Fragen zu deinen Dokumenten und lies in den verlinkten Quellen nach.
Du entscheidest, welche Dienste auf deiner Hardware laufen.

[Installation](#installation) · [Erste Schritte](docs/wiki/00-einstieg/erste-schritte.md) · [Benutzer-Wiki](docs/wiki/README.md)

> *Mnemosyne* ist in der griechischen Mythologie die Göttin der Erinnerung.

**Vibe-Coding mit Claude Code, GPT und Codex.** Ich entwickle Mnemosyneum
mit [Claude Code](https://claude.com/claude-code) von Anthropic sowie
GPT und [Codex](https://openai.com/codex/) von OpenAI. Gemeinsam arbeiten
wir an Code, Tests und Dokumentation. Ich entscheide, was ins Projekt
kommt, und teste die Änderungen im Alltag auf meinem Heimserver.

---

## Was drin ist

| Bereich | Was drin ist |
|---|---|
| KI & Wissen | Lokale Sprachmodelle (Ollama, Open WebUI), eigene Suche (RAG) mit mehrsprachigem Embedding (Qdrant), n8n-Wissenspipeline, lokaler Coding-Assistent, optional externes Modell per API-Key |
| Bilder & SVG | Lokale Bilderzeugung (ComfyUI · Qwen-Image): Fotos per Text bearbeiten, Logos aus Beschreibung oder Skizze, saubere Vektorgrafik mit Farb- und Detailregler |
| Medien | Immich (Fotos/Videos), Navidrome (Musik), Jellyfin (Filme), Music Assistant, 3D-Modelle aus Fotos, Karte von Orten & Routen (OSM/Satellit, GPX- & Foto-Import), [Tonbibliothek](docs/wiki/02-dienste/tonbibliothek.md): Töne und Wörter aus Podcasts & Videos schneiden, per Sprache abspielen, [Spiele](docs/wiki/02-dienste/spiele.md) für den Retro-Handheld Mnemo-Boy |
| Werkstatt | Im Browser: [Forma CAD + Slicer](docs/wiki/02-dienste/forma-cad.md) (Konstruktion → PrusaSlicer → G-Code, kein Druckstart), [Fritzing](docs/wiki/02-dienste/fritzing.md) (Schaltungen, Steckbretter, Platinen), [TidalCycles/Strudel](docs/wiki/02-dienste/tidalcycles.md) (Musik als Code) |
| [Kreativstudio](docs/wiki/04-betrieb/kreativstudio.md) | Aus eigenem Video (bis 6 GiB): drei Titelbilder, eine Liste der Tonpausen und ein 9:16-Clip bis 30 s — auf Knopfdruck oder in der Nachtschicht, nichts geht automatisch an Dritte |
| Smart Home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, lokale Sprachsteuerung mit eigenem Weckwort; ESP-Geräte erst nach Freigabe geflasht |
| Sprachen | Nachinstallierbare Sprachpakete, je mit eigener Stimme und Sprachassistent |
| Websites | Webflyer-Agent: kleine Website aus einem Flyer (Produkte, Karte, Impressum, Datenschutz), geschützter Testmodus, Veröffentlichen auf den Webspace, WYSIWYG-Editor |
| Sicherheit & Datenschutz | Vaultwarden (Passwörter), lokale TLS-Zertifizierungsstelle (Caddy), Daten Dritter strikt abgekapselt, nicht zerstörender Scan des eigenen Netzes |
| Apps & Werkzeuge | Dashboard (Dienstesuche, Kachelgruppen, Live-Auslastung, Mitteilungen je Dienst und Gerät, [Kommandozeile](docs/wiki/04-betrieb/kommandozeile.md)), [Mnemo-Terminal](docs/wiki/11-extra-projekte/mnemo-terminal.md) (Taschengerät: Fragen tippen oder sprechen, unterwegs mit Internet ohne VPN), native Apps für iPhone/Watch/Mac ([MCP-Status mit Lesezugriff](docs/wiki/04-betrieb/mac-mcp.md)), Projektwerkstatt, Chat-Import, Backup-Manager, iCloud-Sync, CSR-Editor, [OctoPrint-Theme](apps/octoprint-theme/dist/octoprint-mnemosyneum-theme.zip) |
| Dokumentation | MediaWiki, automatisch aus `docs/wiki/` veröffentlicht (deutsch & englisch) |

## So hängt alles zusammen

<p align="center">
  <img src="docs/assets/schaubild.png" alt="Schaubild: iPhone, Mac, Mnemo-Terminal, Apple Watch und ein Sprach-Satellit erreichen den Mnemosyneum-Server – zuhause direkt über WLAN/LAN, unterwegs über ein dauerhaft aktives VPN, das Mnemo-Terminal auch ohne VPN übers Internet – jeweils über den Router; dort verteilt ein HTTPS-Proxy auf KI & Chat, Wissen & Wiki, Fotos & Medien, Smart Home, Persönliches und System & Netz; Daten auf eigenen Platten, optional verschlüsseltes Backup auf einen Webspace." width="420">
</p>

Zu Hause verbinden sich die Geräte direkt über das WLAN, unterwegs hält ein
dauerhaft aktives VPN die Verbindung. Aus dem Internet ist der Server nicht
erreichbar. Das Mnemo-Terminal kommt auch ohne VPN aus: über ein verschlüsseltes
Relais auf dem eigenen Webspace, das der Server selbst abfragt.

---

## Mnemo-Terminal: das Taschengerät

<p align="center"><img src="apps/mnemo-terminal/docs/bilder/uebersicht.png" alt="Neun Seiten des Mnemo-Terminals: Status, Fragen, Kalender, Notizen, Listen, Wecker, Podcast und Einrichtung" width="640"></p>

Fertige Firmware für den **M5Stack Cardputer ADV**: fragen und sprechen, Kalender, Notizen, Todo-Listen, Wecker und Podcasts. Sie läuft
mit deinem Mnemosyneum-Server, mit eigenen Diensten oder ganz ohne Server.

**[Herunterladen und loslegen](apps/mnemo-terminal/README.de.md)** · [Handbuch](apps/mnemo-terminal/docs/handbuch.de.md) ·
[Technik](apps/mnemo-terminal/docs/technik.de.md)

---

## Installation

Du brauchst einen frisch installierten Rechner mit **Debian 12 oder 13**
(x86-64) und Internetzugang. Plane rund 60 GB für Programme und KI-Modelle
ein, dazu Platz für deine Daten. Wir empfehlen 16 GB RAM. Eine NVIDIA-GPU
und OpenMediaVault sind optional.

**1. Projekt holen und Rechner prüfen.** Nutze die Git-Adresse des Projekts.
Wenn du das Paket bereits nach `/Mnemosyneum` entpackt hast, starte bei `cd`.

```bash
sudo apt install -y git
sudo git clone 'https://github.com/Mark3rr/mnemosyneum' /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check
```

**2. Probelauf starten.** Ersetze die drei Beispielpfade durch Verzeichnisse
auf deinen eingebundenen Datenplatten. Alle drei können auf einer Platte liegen.

```bash
sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
     --archive /srv/disk1/Archive \
     --private /srv/disk2/Private \
     --public  /srv/disk2/Public
```

**3. Installieren.** Prüfe die Pfade und die Ausgabe. Führe dann denselben
Befehl ohne `--dry-run` aus. Wähle im Installer deine Dienste aus.
Später kannst du die Auswahl mit `mnemo bausteine` ändern.

[Zur Anleitung mit OpenMediaVault, erster Anmeldung und Fehlerhilfe](docs/wiki/00-einstieg/installation.md)

---

## Dokumentation

- **Benutzer-Wiki:** [Deutsch](docs/wiki/README.md) · [Englisch](docs/en/wiki/README.md) –
  Bedienung, Betrieb, Anleitungen (auch als MediaWiki auf dem Server)
- **Für Entwickler und KI-Assistenten:** [AGENTS.md](AGENTS.md),
  [developer-kit/](developer-kit/)

---

## Grundsätze

Lokal zuerst · Open Source bevorzugt · Dokumentation ist Teil der
Implementierung · jede Änderung ein nachvollziehbarer, geprüfter Stand
(„Known Good State").

## Lizenz

[AGPL-3.0](LICENSE) – frei nutzen, ändern und weitergeben; wer es weitergibt oder als Dienst anbietet, muss seine Änderungen offenlegen.

---

## Unterstützen

Mnemosyneum ist kostenlos und quelloffen (AGPL-3.0). Wenn es dir nützt, freue ich mich über eine Spende:

- **GitHub Sponsors:** https://github.com/sponsors/Mark3rr
- **PayPal:** https://paypal.me/MarkusHerr462
