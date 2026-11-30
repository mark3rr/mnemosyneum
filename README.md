<p align="center">
  <img src="docs/assets/banner.svg" alt="Mnemosyneum – your own home server: local AI, media and smart home" width="100%">
</p>

<p align="center">
  <img alt="License AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-48e0ff?style=flat-square&labelColor=060912">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-no%20cloud-9b7bff?style=flat-square&labelColor=060912">
  <img alt="Debian 12/13" src="https://img.shields.io/badge/Debian-12%20%7C%2013-7aa6ff?style=flat-square&labelColor=060912">
  <img alt="Vibe-coded with Claude" src="https://img.shields.io/badge/vibe--coded-Claude-48e0ff?style=flat-square&labelColor=060912">
</p>

# Mnemosyneum

🇬🇧 **English** · 🇩🇪 [Deutsch](README.de.md)

**A local, documented and portable home server platform for knowledge, media and smart home.**
Photos, music, movies, passwords, smart home and your own AI with a personal
knowledge base – all on your own hardware, no cloud required, every step
documented.

> In Greek mythology, *Mnemosyne* is the goddess of memory.

**Vibe-coded with Claude:** Mnemosyneum is built by vibe coding with
[Claude Code](https://claude.com/claude-code) by Anthropic. The AI writes most
of the code, documentation and tests; direction, decisions and daily real-world
testing come from a human. Every change is documented together with its
reasoning.

---

## What's inside

| Area | Services |
|---|---|
| AI & knowledge | Ollama (local language models, e.g. qwen3:8b), Open WebUI, Qdrant, n8n knowledge pipeline, your own search (RAG) with multilingual embeddings |
| Media | Immich (photos/videos), Navidrome (music), Jellyfin (movies) |
| Security | Vaultwarden (passwords), local TLS certificate authority (Caddy) |
| Smart home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, local voice control |
| Documentation | MediaWiki, published automatically from `docs/wiki/` |
| Browser tools | Dashboard with live system load (also as a phone app), chat import (ChatGPT/Claude), backup manager, "add knowledge by URL", iCloud sync |

---

## Installation

Requirements: an x86-64 machine running **Debian 12 or 13**, 16 GB RAM
recommended, disks for photos/media; an NVIDIA GPU is optional (without one the
AI runs on the CPU, more slowly). OpenMediaVault for disk management is
recommended but not required.

```bash
sudo apt install -y git
sudo git clone https://github.com/Mark3rr/mnemosyneum /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check          # checks only
sudo scripts/install/mnemosyneum-install.sh --all --dry-run  # shows what would happen
sudo scripts/install/mnemosyneum-install.sh --all \
     --archive /srv/<disk1>/Archive \
     --private /srv/<disk2>/Private \
     --public  /srv/<disk2>/Public
```

The installer works in phases (packages, Docker, GPU, storage, secrets, wiki,
services, AI models, verification). It asks which building blocks you want
(e.g. skip media or 3D), can be re-run at any time and never overwrites
existing data or passwords. Add or remove building blocks later with
`mnemo bausteine`.

Step-by-step guide (English): [docs/en/wiki/00-einstieg/installation.md](docs/en/wiki/00-einstieg/installation.md)

> **Languages:** the whole user wiki is available in English
> ([docs/en/wiki/](docs/en/wiki/README.md)) and German. The user interface and
> code comments are currently in German.

---

## Documentation

- **User wiki:** [English](docs/en/wiki/README.md) · [German](docs/wiki/README.md) –
  usage, operation, how-tos (also published as a MediaWiki on your server)
- **For developers and AI assistants:** [AGENTS.md](AGENTS.md),
  [developer-kit/](developer-kit/)

---

## Principles

Local first · open source preferred · documentation is part of the
implementation · every change is a traceable, tested state ("known good state").

## License

[AGPL-3.0](LICENSE) – free to use, modify and share; if you distribute it or
offer it as a service, you must publish your changes.

---

## Support

Mnemosyneum is free and open source (AGPL-3.0). If it is useful to you, I'd be happy about a donation:

- **GitHub Sponsors:** https://github.com/sponsors/Mark3rr
- **PayPal:** https://paypal.me/MarkusHerr462
