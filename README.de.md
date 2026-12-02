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
| KI & Wissen | Ollama (lokale Sprachmodelle, z. B. qwen3:8b), Open WebUI, Qdrant, n8n-Wissenspipeline, eigene Suche (RAG) mit mehrsprachigem Embedding |
| Medien | Immich (Fotos/Videos), Navidrome (Musik), Jellyfin (Videos) |
| Sicherheit | Vaultwarden (Passwörter), lokale TLS-Zertifizierungsstelle (Caddy) |
| Smart Home | Home Assistant, Zigbee2MQTT, Mosquitto |
| Dokumentation | MediaWiki, automatisch aus `docs/wiki/` veröffentlicht |
| Werkzeuge im Browser | Dashboard mit Live-Auslastung, Chat-Import (ChatGPT/Claude), Backup-Manager, „Wissen per URL", iCloud-Sync |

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
