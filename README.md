<p align="center">
  <img src="docs/assets/banner.png" alt="Mnemosyneum – your own home server: local AI, media and smart home" width="100%">
</p>

<p align="center">
  <img alt="License AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-48e0ff?style=flat-square&labelColor=060912">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-no%20cloud-9b7bff?style=flat-square&labelColor=060912">
  <img alt="Debian 12/13" src="https://img.shields.io/badge/Debian-12%20%7C%2013-7aa6ff?style=flat-square&labelColor=060912">
  <img alt="Vibe-coded with Claude Code, GPT and Codex" src="https://img.shields.io/badge/vibe--coded-Claude%20Code%20%2B%20GPT%20%2B%20Codex-48e0ff?style=flat-square&labelColor=060912">
</p>

# Mnemosyneum

🇬🇧 **English** · 🇩🇪 [Deutsch](README.de.md)

**Your home server for photos, music, smart home and local AI.**
Ask questions about your own documents and follow the links back to the
sources. Choose the services you want to run on your hardware.

[Installation](#installation) · [First steps](docs/en/wiki/00-einstieg/erste-schritte.md) · [User wiki](docs/en/wiki/README.md)

> In Greek mythology, *Mnemosyne* is the goddess of memory.

**Vibe-coded with Claude Code, GPT and Codex.** I build Mnemosyneum with
Anthropic’s [Claude Code](https://claude.com/claude-code) and OpenAI’s
GPT and [Codex](https://openai.com/codex/). We work together on the code,
tests and documentation. I decide what goes in and test the changes on
my home server.

---

## What's inside

| Area | Services |
|---|---|
| AI & knowledge | Ollama (local language models, e.g. qwen3), Open WebUI, Qdrant, n8n knowledge pipeline, your own search (RAG) with multilingual embeddings, local coding assistant, optional external model via API key |
| Images, logos & SVG | Local image generation (Qwen-Image via ComfyUI): photos edited by text in the chat ("make it 90s style"), logos from a description or a sketch, changed by text, with a history of every state, turned into clean vector graphics (SVG) with colour and detail sliders |
| Languages | Understands, writes and speaks more languages: installable language packs with their own voice and voice-assistant pipeline per language |
| Websites | Webflyer agent: a small website from a flyer (products, map, imprint, privacy policy), protected test mode, publish to a webspace, WYSIWYG editing with own logo, pictures and code blocks |
| Media | Immich (photos/videos), Navidrome (music), Jellyfin (movies), Music Assistant, 3D models from photos, map of places/routes (OSM/satellite, GPX & photo import) |
| [Make music (code)](docs/en/wiki/02-dienste/tidalcycles.md) | TidalCycles (Strudel): build beats and sounds as short code in the browser, with examples from the first notes to a complete track — all local, nothing to install |
| [3D & design](docs/en/wiki/02-dienste/forma-cad.md) | Forma CAD (3D design in the browser, no cloud · STEP/STL/3DM), slicer (PrusaSlicer on your server, STL to G-code; does not start a print), OctoPrint theme in the Mnemosyneum look |
| [Electronics](docs/en/wiki/02-dienste/fritzing.md) | Fritzing as a desktop in the browser: design circuits, breadboards and PCBs for your own ESP and maker projects — local, designs stay on the server |
| [Creative studio](docs/en/wiki/04-betrieb/kreativstudio.md) | Upload your own video to your server from a browser, the web app, a Mac or an iPhone (up to 6 GiB). You can also copy files up to 8 GiB into `Archive/Kreativstudio`. Create three JPG thumbnails with optional text, a CSV of audio pauses lasting at least 1.2 seconds and a 9:16 clip up to 30 seconds long, on demand or during [Night shift](docs/en/wiki/04-betrieb/nachtschicht.md). The studio never sends files to third parties automatically. |
| [Forma CAD and slicer](docs/en/wiki/02-dienste/forma-cad.md) | Design parts in your browser with Forma CAD, included in the public package. Send a model or your own STL to PrusaSlicer on your server, preview layers and download G-code for review. No print starts automatically. |
| Security | Vaultwarden (passwords), local TLS certificate authority (Caddy), third-party data strictly isolated, network scan of your own LAN (find devices, non-destructive weakness checks) |
| Smart home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, local voice control with its own wake word, ESP devices flashed only after approval |
| Documentation | MediaWiki, published automatically from `docs/wiki/` (German and English) |
| Apps & browser tools | Dashboard with local service search, editable tile groups and live system load (also as a phone app with push), native iPhone, Apple Watch and Mac apps (Mac agent with a dedicated window and [optional read-only MCP status queries](docs/en/wiki/04-betrieb/mac-mcp.md)), project workshop (Claude plans, the local coding model builds against acceptance tests), chat import, backup manager, iCloud sync, CSR editor in the browser (split an openssl req command, create CSR and key), [OctoPrint theme in the Mnemosyneum look](apps/octoprint-theme/dist/octoprint-mnemosyneum-theme.zip) (zip for the plugin manager) |

## How it fits together

<p align="center">
  <img src="docs/assets/schaubild-en.png" alt="Diagram: iPhone, Mac, Apple Watch and a voice satellite reach the Mnemosyneum server two ways – at home directly over Wi-Fi/LAN, on the road through an always-on VPN – each via the router; there an HTTPS proxy leads to AI & chat, knowledge & wiki, photos & media, smart home, personal and system & network; data on your own disks, optional encrypted backup to a webspace." width="420">
</p>

At home your devices connect directly over Wi-Fi; on the road an always-on VPN
keeps them connected. The server is not reachable from the internet.

---

## Installation

Start with a fresh **Debian 12 or 13** machine (x86-64) and internet access.
Allow about 60 GB for software and AI models, plus space for your data.
We recommend 16 GB of RAM. An NVIDIA GPU and OpenMediaVault are optional.

**1. Get the code and check the machine.** Use the project's Git URL.
If you unpacked the release into `/Mnemosyneum`, start at `cd`.

```bash
sudo apt install -y git
sudo git clone 'https://github.com/Mark3rr/mnemosyneum' /Mnemosyneum
cd /Mnemosyneum
sudo scripts/install/mnemosyneum-install.sh --check
```

**2. Preview the installation.** Replace the three example paths with
directories on your mounted disks. They can all be on one disk.

```bash
sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
     --archive /srv/disk1/Archive \
     --private /srv/disk2/Private \
     --public  /srv/disk2/Public
```

**3. Install.** Review the paths and output, then run the same command
without `--dry-run`. Choose your services in the installer. To change
them later, use `mnemo bausteine`.

[Full guide with OpenMediaVault, first logins and troubleshooting](docs/en/wiki/00-einstieg/installation.md)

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
