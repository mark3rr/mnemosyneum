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

| Bereich | Dienste |
|---|---|
| KI & Wissen | Ollama (lokale Sprachmodelle, z. B. qwen3), Open WebUI, Qdrant, n8n-Wissenspipeline, eigene Suche (RAG) mit mehrsprachigem Embedding, lokaler Coding-Assistent, optional externes Modell per API-Key |
| Bilder, Logos & SVG | Lokale Bilderzeugung (Qwen-Image über ComfyUI): Fotos im Chat per Text bearbeiten („im Stil der 90er“), Logos aus Beschreibung oder Skizze, per Text änderbar, mit Verlauf aller Stände, als saubere Vektorgrafik (SVG) mit Farb- und Detailregler |
| Sprachen | Versteht, schreibt und spricht weitere Sprachen: nachinstallierbare Sprachpakete mit eigener Stimme und Sprachassistent je Sprache |
| Websites | Webflyer-Agent: kleine Website aus einem Flyer (Produkte, Karte, Impressum, Datenschutz), geschützter Testmodus, Veröffentlichen auf den Webspace, Pflege im WYSIWYG-Editor mit eigenem Logo, Bildern und Codeblöcken |
| Medien | Immich (Fotos/Videos), Navidrome (Musik), Jellyfin (Videos), Music Assistant, 3D-Modelle aus Fotos |
| [3D & Konstruktion](docs/wiki/02-dienste/forma-cad.md) | Forma CAD (3D-Konstruktion im Browser, ohne Cloud · STEP/STL/3DM), Slicer (PrusaSlicer auf dem Server, STL → G-Code; startet keinen Druck), OctoPrint-Theme im Mnemosyneum-Look |
| [Kreativstudio](docs/wiki/04-betrieb/kreativstudio.md) | Lade eigene Videos bis 6 GiB im Browser, in der Web-App, am Mac oder auf dem iPhone direkt auf deinen Server. Dateien bis 8 GiB kannst du nach `Archive/Kreativstudio` kopieren. Auf Knopfdruck oder in der [Nachtschicht](docs/wiki/04-betrieb/nachtschicht.md) erhältst du drei JPG-Titelbilder mit optionalem Text, eine CSV-Datei mit Tonpausen ab 1,2 Sekunden und einen 9:16-Clip von bis zu 30 Sekunden Länge. Das Studio sendet keine Dateien automatisch an Dritte. |
| [Forma CAD und Slicer](docs/wiki/02-dienste/forma-cad.md) | Konstruiere Bauteile im Browser mit Forma CAD aus dem öffentlichen Paket. Übergib ein Modell oder eine eigene STL-Datei an PrusaSlicer auf deinem Server, sieh dir die Schichten an und lade den G-Code zur Prüfung herunter. Es startet kein Druck. |
| Sicherheit | Vaultwarden (Passwörter), lokale TLS-Zertifizierungsstelle (Caddy), Daten Dritter strikt abgekapselt, Netzwerk-Scan des eigenen Netzes (Geräte finden, nicht zerstörende Schwachstellenprüfung) |
| Smart Home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, lokale Sprachsteuerung mit eigenem Weckwort, ESP-Geräte erst nach Freigabe geflasht |
| Dokumentation | MediaWiki, automatisch aus `docs/wiki/` veröffentlicht (deutsch und englisch) |
| Apps & Werkzeuge | Dashboard mit lokaler Dienstesuche, bearbeitbaren Kachelgruppen und Live-Auslastung (auch als Handy-App mit Push), native Apps für iPhone, Apple Watch und Mac (Mac-Agent mit eigenem Fenster und [optionalen MCP-Statusabfragen mit Lesezugriff](docs/wiki/04-betrieb/mac-mcp.md)), Projektwerkstatt (Claude plant, das lokale Coding-Modell baut gegen Abnahmetests), Chat-Import, Backup-Manager, iCloud-Sync, CSR-Editor im Browser (openssl-req-Befehl zerlegen, CSR und Schlüssel erzeugen), [OctoPrint-Theme im Mnemosyneum-Look](apps/octoprint-theme/dist/octoprint-mnemosyneum-theme.zip) (Zip für den Plugin-Manager) |

## So hängt alles zusammen

<p align="center">
  <img src="docs/assets/schaubild.png" alt="Schaubild: iPhone, Mac, Apple Watch und ein Sprach-Satellit erreichen den Mnemosyneum-Server auf zwei Wegen – zuhause direkt über WLAN/LAN, unterwegs über ein dauerhaft aktives VPN – jeweils über den Router; dort verteilt ein HTTPS-Proxy auf KI & Chat, Wissen & Wiki, Fotos & Medien, Smart Home, Persönliches und System & Netz; Daten auf eigenen Platten, optional verschlüsseltes Backup auf einen Webspace." width="420">
</p>

Zu Hause verbinden sich die Geräte direkt über das WLAN, unterwegs hält ein
dauerhaft aktives VPN die Verbindung. Aus dem Internet ist der Server nicht
erreichbar.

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
