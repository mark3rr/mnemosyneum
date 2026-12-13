<p align="center">
  <img src="docs/assets/banner.png" alt="Mnemosyneum – dein eigener Heimserver: lokale KI, Medien und Smart Home" width="100%">
</p>

<p align="center">
  <img alt="License AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-48e0ff?style=flat-square&labelColor=060912">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-ohne%20Cloud-9b7bff?style=flat-square&labelColor=060912">
  <img alt="Debian 12/13" src="https://img.shields.io/badge/Debian-12%20%7C%2013-7aa6ff?style=flat-square&labelColor=060912">
  <img alt="Vibe-coded with Claude" src="https://img.shields.io/badge/vibe--coded-Claude-48e0ff?style=flat-square&labelColor=060912">
</p>

# Mnemosyneum

🇬🇧 [English](README.md) · 🇩🇪 **Deutsch**

**Eine lokale, dokumentierte und portable Wissens- und Heimserver-Plattform.**
Fotos, Musik, Videos, Passwörter, Smart Home und eine eigene KI mit
Wissensdatenbank – alles auf eigener Hardware, ohne Cloud-Zwang, jeder
Schritt nachvollziehbar dokumentiert.

> *Mnemosyne* ist in der griechischen Mythologie die Göttin der Erinnerung.

**Vibe-coded mit Claude:** Mnemosyneum entsteht im Vibe-Coding mit
[Claude Code](https://claude.com/claude-code) von Anthropic. Code,
Dokumentation und Tests schreibt größtenteils die KI; Richtung, Entscheidungen
und der Test im eigenen täglichen Betrieb kommen vom Menschen. Jede Änderung
ist mit Begründung dokumentiert.

---

## Was drin ist

| Bereich | Dienste |
|---|---|
| KI & Wissen | Ollama (lokale Sprachmodelle, z. B. qwen3), Open WebUI, Qdrant, n8n-Wissenspipeline, eigene Suche (RAG) mit mehrsprachigem Embedding, lokaler Coding-Assistent, optional externes Modell per API-Key |
| Bilder, Logos & SVG | Lokale Bilderzeugung (Qwen-Image über ComfyUI): Fotos im Chat per Text bearbeiten („im Stil der 90er“), Logos aus Beschreibung oder Skizze, per Text änderbar, mit Verlauf aller Stände, als saubere Vektorgrafik (SVG) mit Farb- und Detailregler |
| Sprachen | Versteht, schreibt und spricht weitere Sprachen: nachinstallierbare Sprachpakete mit eigener Stimme und Sprachassistent je Sprache |
| Websites | Webflyer-Agent: kleine Website aus einem Flyer (Produkte, Karte, Impressum, Datenschutz), geschützter Testmodus, Veröffentlichen auf den Webspace, Pflege im WYSIWYG-Editor mit eigenem Logo, Bildern und Codeblöcken |
| Medien | Immich (Fotos/Videos), Navidrome (Musik), Jellyfin (Videos), Music Assistant, 3D-Modelle aus Fotos |
| Sicherheit | Vaultwarden (Passwörter), lokale TLS-Zertifizierungsstelle (Caddy), Daten Dritter strikt abgekapselt, Netzwerk-Scan des eigenen Netzes (Geräte finden, nicht zerstörende Schwachstellenprüfung) |
| Smart Home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, lokale Sprachsteuerung mit eigenem Weckwort, ESP-Geräte erst nach Freigabe geflasht |
| Dokumentation | MediaWiki, automatisch aus `docs/wiki/` veröffentlicht (deutsch und englisch) |
| Apps & Werkzeuge | Dashboard mit Live-Auslastung und aufklappbaren Kachel-Gruppen (auch als Handy-App mit Push), native Apps für iPhone, Apple Watch und Mac (Mac-Agent mit eigenem Fenster), Projektwerkstatt (Claude plant, das lokale Coding-Modell baut gegen Abnahmetests), Chat-Import, Backup-Manager, iCloud-Sync, CSR-Editor im Browser (openssl-req-Befehl zerlegen, CSR und Schlüssel erzeugen), [OctoPrint-Theme im Mnemosyneum-Look](https://github.com/Mark3rr/mnemosyneum/raw/main/apps/octoprint-theme/dist/octoprint-mnemosyneum-theme.zip) (Zip für den Plugin-Manager) |

## So hängt alles zusammen

<p align="center">
  <img src="docs/assets/schaubild.png" alt="Schaubild: iPhone, Mac, Apple Watch und Sprach-Satelliten verbinden sich zu Hause direkt und unterwegs über ein dauerhaft aktives VPN über den Router mit dem Mnemosyneum-Server; dort verteilt ein HTTPS-Proxy auf KI-Chat, Wissen, Fotos und Medien, Smart Home, Passwörter und Wiki; Daten auf eigenen Platten, optional verschlüsseltes Backup auf einen Webspace." width="420">
</p>

Zu Hause verbinden sich die Geräte direkt über das WLAN, unterwegs hält ein
dauerhaft aktives VPN die Verbindung. Aus dem Internet ist der Server nicht
erreichbar.

---

## Installation

Voraussetzungen: ein x86-64-Rechner mit **Debian 12 oder 13**, 16 GB RAM
empfohlen, Datenplatten für Fotos/Medien; eine NVIDIA-Grafikkarte ist
optional (ohne läuft die KI auf dem Prozessor, langsamer).
OpenMediaVault für die Plattenverwaltung ist empfohlen, aber nicht nötig.

```bash
sudo apt install -y git
sudo git clone https://github.com/Mark3rr/mnemosyneum /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check          # prüft nur
sudo scripts/install/mnemosyneum-install.sh --all --dry-run  # zeigt, was passieren würde
sudo scripts/install/mnemosyneum-install.sh --all \
     --archive /srv/<platte1>/Archive \
     --private /srv/<platte2>/Private \
     --public  /srv/<platte2>/Public
```

Der Installer arbeitet in Phasen (Pakete, Docker, GPU, Speicher,
Geheimnisse, Wiki, Dienste, KI-Modelle, Prüfung), fragt, welche Bausteine du
möchtest, lässt sich jederzeit erneut ausführen und überschreibt nie vorhandene
Daten oder Passwörter. Bausteine später ändern: `mnemo bausteine`.
Schritt für Schritt erklärt:
[docs/wiki/00-einstieg/installation.md](docs/wiki/00-einstieg/installation.md).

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
