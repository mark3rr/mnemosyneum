# Mnemosyneum

**Eine lokale, dokumentierte und portable Wissens- und Heimserver-Plattform.**
Fotos, Musik, Videos, Passwörter, Smart Home und eine eigene KI mit
Wissensdatenbank – alles auf eigener Hardware, ohne Cloud-Zwang, jeder
Schritt nachvollziehbar dokumentiert.

> *Mnemosyne* ist in der griechischen Mythologie die Göttin der Erinnerung.

**Vibe-coded mit Claude:** Mnemosyneum entsteht im Vibe-Coding mit
[Claude Code](https://claude.com/claude-code) von Anthropic. Code,
Dokumentation und Tests schreibt größtenteils die KI; Richtung, Entscheidungen
und der Test im eigenen täglichen Betrieb kommen vom Menschen. Jede Änderung
ist mit Begründung in `docs/DECISIONS.md` festgehalten.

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

Voraussetzungen: ein x86-64-Rechner mit **Debian 12**, 16 GB RAM
empfohlen, Datenplatten für Fotos/Medien; eine NVIDIA-Grafikkarte ist
optional (ohne läuft die KI auf dem Prozessor, langsamer).
OpenMediaVault für die Plattenverwaltung ist empfohlen, aber nicht nötig.

```bash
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
Geheimnisse, Wiki, Dienste, KI-Modelle, Prüfung), lässt sich jederzeit
erneut ausführen und überschreibt nie vorhandene Daten oder Passwörter.
Schritt für Schritt erklärt:
[docs/wiki/00-einstieg/installation.md](docs/wiki/00-einstieg/installation.md).

---

## Dokumentation

- **Benutzer-Wiki:** [docs/wiki/README.md](docs/wiki/README.md) – Bedienung,
  Betrieb, Anleitungen (auch als MediaWiki auf dem Server)
- **Systemstand:** [docs/SYSTEM.md](docs/SYSTEM.md),
  [docs/architecture/SYSTEM_ATLAS.md](docs/architecture/SYSTEM_ATLAS.md)
- **Entscheidungen:** [docs/DECISIONS.md](docs/DECISIONS.md) (ADRs)
- **Offene Punkte:** [docs/TODO.md](docs/TODO.md), [docs/ROADMAP.md](docs/ROADMAP.md)
- **Für Entwickler und KI-Assistenten:** [AGENTS.md](AGENTS.md),
  [developer-kit/](developer-kit/)
- **Notfall – leerer Server zu laufendem System:**
  [docs/architecture/DISASTER-RECOVERY.md](docs/architecture/DISASTER-RECOVERY.md)

---

## Grundsätze

Lokal zuerst · Open Source bevorzugt · Dokumentation ist Teil der
Implementierung · jede Änderung ein nachvollziehbarer, geprüfter Stand
(„Known Good State") – siehe
[docs/architecture/Mnemosyneum-Charta.md](docs/architecture/Mnemosyneum-Charta.md).

Die Referenz-Hardware (`inventory/`) ist ein Beispiel, keine
Voraussetzung.

---

## Unterstützen

Mnemosyneum ist kostenlos und quelloffen (AGPL-3.0). Wenn es dir nützt, freue ich mich über eine Spende:

- **GitHub Sponsors:** https://github.com/sponsors/Mark3rr
- **PayPal:** https://paypal.me/MarkusHerr462
