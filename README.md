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

| Area | What's inside |
|---|---|
| AI & knowledge | Local language models (Ollama, Open WebUI), your own search (RAG) with multilingual embeddings (Qdrant), n8n knowledge pipeline, local coding assistant, optional external model by API key |
| Images & SVG | Local image generation (ComfyUI · Qwen-Image): edit photos by text, logos from a description or a sketch, clean vector graphics with colour and detail sliders |
| Media | Immich (photos/videos), Navidrome (music), Jellyfin (films), Music Assistant, 3D models from photos, map of places & routes (OSM/satellite, GPX & photo import), [sound library](docs/en/wiki/02-dienste/tonbibliothek.md): cut sounds and words out of podcasts & videos, play them by voice, [games](docs/en/wiki/02-dienste/spiele.md) for the retro handheld Mnemo-Boy |
| Make & build | In the browser: [Forma CAD + slicer](docs/en/wiki/02-dienste/forma-cad.md) (design → PrusaSlicer → G-code, no print started), [Fritzing](docs/en/wiki/02-dienste/fritzing.md) (circuits, breadboards, PCBs), [TidalCycles/Strudel](docs/en/wiki/02-dienste/tidalcycles.md) (music as code) |
| [Creative studio](docs/en/wiki/04-betrieb/kreativstudio.md) | From your own video (up to 6 GiB): three thumbnails, a list of audio pauses and a 9:16 clip up to 30 s — on demand or during Night shift, nothing sent to third parties |
| Smart home | Home Assistant, Zigbee2MQTT, Mosquitto, Matter, local voice control with its own wake word; ESP devices flashed only after approval |
| Languages | Installable language packs, each with its own voice and voice-assistant pipeline |
| Websites | Webflyer agent: a small website from a flyer (products, map, imprint, privacy policy), protected test mode, publish to a webspace, WYSIWYG editor |
| Security & privacy | Vaultwarden (passwords), local TLS certificate authority (Caddy), third-party data strictly isolated, non-destructive scan of your own LAN |
| Apps & tools | Dashboard (service search, tile groups, live load, notifications per service and device, [command line](docs/en/wiki/04-betrieb/kommandozeile.md)), [Mnemo-Terminal](docs/en/wiki/11-extra-projekte/mnemo-terminal.md) (pocket device: type or speak questions, on the road with internet and no VPN), native iPhone/Watch/Mac apps ([read-only MCP status](docs/en/wiki/04-betrieb/mac-mcp.md)), project workshop, chat import, backup manager, iCloud sync, CSR editor, [OctoPrint theme](apps/octoprint-theme/dist/octoprint-mnemosyneum-theme.zip) |
| Documentation | MediaWiki, auto-published from `docs/wiki/` (German & English) |

## How it fits together

<p align="center">
  <img src="docs/assets/schaubild-en.png" alt="Diagram: iPhone, Mac, Mnemo-Terminal, Apple Watch and a voice satellite reach the Mnemosyneum server – at home directly over Wi-Fi/LAN, on the road through an always-on VPN, the Mnemo-Terminal also without a VPN over the internet – each via the router; there an HTTPS proxy leads to AI & chat, knowledge & wiki, photos & media, smart home, personal and system & network; data on your own disks, optional encrypted backup to a webspace." width="420">
</p>

At home your devices connect directly over Wi-Fi; on the road an always-on VPN
keeps them connected. The server is not reachable from the internet.
The Mnemo-Terminal also works without a VPN: through an encrypted relay on your own
webspace, which the server checks by itself.

---

## Mnemo-Terminal: the pocket device

<p align="center"><img src="apps/mnemo-terminal/docs/bilder/uebersicht.png" alt="Nine pages of the Mnemo-Terminal: status, questions, calendar, notes, lists, alarm clock, podcast and setup" width="640"></p>

Ready-made firmware for the **M5Stack Cardputer ADV**: ask and talk, calendar, notes, to-do lists, alarm clock and podcasts. It works with
your Mnemosyneum server, with services of your own or without any server. The device's interface is German.

**[Download and get started](apps/mnemo-terminal/README.md)** · [Handbook](apps/mnemo-terminal/docs/handbook.en.md) ·
[Technical notes](apps/mnemo-terminal/docs/technical.en.md)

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
