# Mnemosyneum – user wiki

🇬🇧 **English** · 🇩🇪 [Deutsch](../../wiki/README.md) — every article is available in English and German.

Welcome. This wiki explains **how** to use, maintain and extend Mnemosyneum –
without having to read source code or know how to program.

It is written for:

- technically interested users without Linux, Docker or programming experience
- the owner, months or years from now, when details have been forgotten
- future administrators of the system

**Not** covered here: reasons behind architecture decisions, source code
details, internal developer procedures. Those are in the
[developer kit](../../../developer-kit/). This wiki describes the **how**, the
developer kit the **why**.

> The German wiki is the reference. Every article is available in both
> languages; use the switch at the top of each page.

---

## Where do I start?

If you open this wiki for the first time, read
[First steps](00-einstieg/erste-schritte.md).

---

## Chapters

### 00 – Getting started

- [First steps](00-einstieg/erste-schritte.md) – where to begin, whatever you want to do
- [Installing Mnemosyneum](00-einstieg/installation.md) – the installer, step by step
- [What is Mnemosyneum?](00-einstieg/was-ist-mnemosyneum.md) – the idea in simple words
- [Project overview](00-einstieg/projektuebersicht.md) – which parts exist and how they fit together
- [Feature FAQ](00-einstieg/funktionen-faq.md) – everything Mnemosyneum can do (CAD, 3D printing, electronics, music), in question-and-answer form
- [Mnemosyneum app on the iPhone](00-einstieg/mnemosyneum-app.md) – install, tab bar, notifications for jobs and backup errors

### 02 – Services

- [Home Assistant](02-dienste/home-assistant.md) – home automation
- [Viewing cameras](02-dienste/kameras.md) – your own cameras as snapshots on the dashboard
- [3D from photos](02-dienste/3d-aus-fotos.md) – create a 3D model from photos of an object, locally without cloud
- [Forma CAD and slicer](02-dienste/forma-cad.md) – design a part in your browser, inspect layers and download G-code
- [Fritzing (test)](02-dienste/fritzing.md) – electronics design (desktop in the browser)
- [Recipes](02-dienste/rezepte.md) – send a recipe link (dashboard/Telegram) → a note in Apple Notes and a server collection
- [Webflyer agent](02-dienste/webflyer.md) – a small customer website with imprint, privacy policy and map from a flyer
- [MQTT/Mosquitto](02-dienste/mqtt.md) – message broker
- [Zigbee2MQTT](02-dienste/zigbee2mqtt.md) – Zigbee radio bridge
- [Matter](02-dienste/matter.md) – Matter devices (e.g. bulbs) in Home Assistant without cloud
- [Smart bulbs](02-dienste/smarte-leuchtmittel.md) – which bulbs work locally in HA and which don't
- [Logo & SVG](02-dienste/logo-svg.md) – describe a logo, draw it locally, SVG with colour and detail sliders
- [Open WebUI](02-dienste/open-webui.md) – chat interface for the AI
- [Tools in the chat](02-dienste/chat-werkzeuge.md) – open your own files, calendars and lists, web search, run code, pick the coding model automatically
- [Messages](02-dienste/nachrichten.md) – write from the iPhone and Mac apps to models and devices, with Face ID/Touch ID
- [Shared reminders](02-dienste/erinnerungen.md) – ask about and add to shared lists in the chat, written only after "yes"
- [Shared tools](02-dienste/werkzeuge.md) – what the chat may do; changes only after a confirmation in the iPhone app
- [Ollama](02-dienste/ollama.md) – the AI models themselves
- [Reminders and memory](02-dienste/erinnern-gedaechtnis.md) – be reminded at a set time, and the Mnemo-Terminal knows earlier conversations
- [Notifications](02-dienste/mitteilungen.md) – decide per service what is reported, how and on which device
- [Own voice](02-dienste/eigene-stimme.md) – your own voice from a recording (clone), selectable as the answer voice
- [External LLM](02-dienste/externes-llm.md) – optionally an external OpenAI-compatible model via API key (local stays the default)
- [Coding assistant (local)](02-dienste/coding-assistent.md) – Mnemo-Coder in the chat and in VS Code
- [Map](02-dienste/karte.md) — places and routes, map/satellite, import/export (GPX, Komoot, photos)
- [Network scan](02-dienste/netzwerk-scan.md) — find devices on your own network and check them for weaknesses
- [CSR editor](02-dienste/csr-editor.md) – split an openssl req command, edit the fields, create CSR and key
- [n8n](02-dienste/n8n.md) – background automation
- [Qdrant](02-dienste/qdrant.md) – the knowledge database
- [Immich](02-dienste/immich.md) – your photo and video library
- [Navidrome](02-dienste/navidrome.md) – your music streaming server
- [Fetching purchased music](02-dienste/gekaufte-musik.md) – songs once bought from Apple, via the Mac onto the server, without iTunes
- [Sound library](02-dienste/tonbibliothek.md) – cut sounds and words out of videos, podcasts and radio, collect them and play them by voice
- [Games and Mnemo-Boy](02-dienste/spiele.md) – game collection, free games and the retro design for the handheld
- [Music Assistant](02-dienste/music-assistant.md) – music from Navidrome on all speakers, controllable in Home Assistant
- [TidalCycles (Strudel)](02-dienste/tidalcycles.md) – live coding music in the browser, hosted locally, with example tracks
- [Vaultwarden](02-dienste/vaultwarden.md) – your password manager
- [Jellyfin](02-dienste/jellyfin.md) – your video media server

### 03 – Knowledge system

- [Adding knowledge sources](03-wissenssystem/wissensquellen-hinzufuegen.md) – bring new documents into the system
- [Adding topics](03-wissenssystem/themen-hinzufuegen.md) – sort knowledge by topic
- [Curators](03-wissenssystem/curatoren.md) – who processes knowledge and what a curator does
- [Knowledge objects](03-wissenssystem/wissensobjekte.md) – find results and validate records without displaying private content
- [Knowledge map](03-wissenssystem/wissenskarte.md) – all knowledge as a list; refresh, forget, private yes/no

### 04 – Operation

- [Command line in the dashboard](04-betrieb/kommandozeile.md) – commands on the server without an SSH app, in the browser and the apps
- [Privacy](04-betrieb/datenschutz.md) – in one place: who sees private knowledge, what leaves the house, what is kept
- [Backups](04-betrieb/backups.md) – what is backed up and what (not yet)
- [Fetching iCloud photos and iCloud Drive](04-betrieb/icloud-sync.md) – automatically, without a Mac
- [Restore](04-betrieb/wiederherstellung.md) – what to do when something breaks
- [Updates](04-betrieb/updates.md) – keeping the system up to date
- [Sharing the installation package](04-betrieb/installationspaket.md) – clean package without personal data, GitHub
- [A name of your own](04-betrieb/eigener-name.md) – call your system something else, during the installation or later
- [Find services and organise dashboard tiles](04-betrieb/eigene-dashboard-kacheln.md) – search, edit groups and add devices
- [Dashboard: container overview and language](04-betrieb/dashboard-steuern-container.md) – which containers run, switch German/English
- [TLS/certificates](04-betrieb/tls-zertifikate.md) – encryption, certificates, download link, fingerprint, common errors
- [Certificate on iPhone/iPad](04-betrieb/zertifikat-iphone-ipad.md)
- [Certificate on macOS](04-betrieb/zertifikat-macos.md)
- [Check status on the Mac via MCP](04-betrieb/mac-mcp.md) – server load and age of recent sync runs
- [Certificate on Windows](04-betrieb/zertifikat-windows.md)
- [Accessing Mnemosyneum from away (VPN)](04-betrieb/vpn-zugriff.md) – WireGuard via the router, automatic connection
- [VPN always on and iOS automations](04-betrieb/vpn-always-on.md) – profile generator, WireGuard, shortcuts
- [Controlling a GPU fan by GPU temperature](04-betrieb/gpu-luefter.md) – for passively cooled cards with a fan shroud on the mainboard
- [Monitoring](04-betrieb/monitoring.md) – current state
- [Changing the speech output voice](04-betrieb/tts-stimme-wechseln.md) – which Piper voice is active and how to change it
- [TTS engines compared: Piper vs. Chatterbox Multilingual](04-betrieb/tts-engines-evaluierung.md) – test report
- [Night shift: using the server's idle time](04-betrieb/nachtschicht.md) – enrich knowledge, weekly report, transcribe recordings
- [Creative studio](04-betrieb/kreativstudio.md) – create thumbnails and a vertical clip from your own videos and export a CSV of pauses for editing
- [Alarms: watch conditions and notify via push](04-betrieb/alarme.md) – generic alarm agent, price alerts

### 06 – Working with mnemo

- [Working with mnemo](06-mnemo/arbeiten-mit-mnemo.md) – hand off tasks and review changes
- [Creating a sprint](06-mnemo/sprint-erstellen.md) – commission a larger piece of work
- [Creating a task](06-mnemo/task-erstellen.md) – commission a small, narrowly defined change
- [Local agent](06-mnemo/lokaler-agent.md) – have briefs done for free and isolated on your own GPU
- [Project workshop](06-mnemo/projektwerkstatt.md) – enter a wish: Claude plans, the local model builds until all tests are green
- [Monitoring status](06-mnemo/status-ueberwachen.md) – see how far a job has got
- [Reading logs](06-mnemo/logs-lesen.md) – follow exactly what a job is doing
- [Reading reports](06-mnemo/reports-lesen.md) – read the summary after completion
- [Asking the knowledge base](06-mnemo/frage-stellen.md) – get a written answer with sources
- [Searching knowledge](06-mnemo/wissen-durchsuchen.md) – read the raw matches yourself
- [Having a chat](06-mnemo/chat-fuehren.md) – a longer conversation with the knowledge base
- [Voice dialogue](06-mnemo/sprachdialog.md) – ask by voice, get a spoken answer

### 07 – Voice everywhere

- [Language packs](07-sprache-ueberall/sprachpakete.md) – install more languages: understand, write, speak
- [Voice in Open WebUI](07-sprache-ueberall/sprache-open-webui.md) – ask via microphone, have answers read aloud
- [Voice on iPhone and iPad](07-sprache-ueberall/sprache-iphone.md) – Safari voice control including certificate setup
- [Voice on the Apple Watch](07-sprache-ueberall/sprache-apple-watch.md) – a dedicated shortcut for the watch
- [Voice via Home Assistant](07-sprache-ueberall/sprache-home-assistant.md) – local without cloud: Whisper, Piper, home/knowledge router
- [Voice PE with the wake word "Nemo"](07-sprache-ueberall/voice-pe-nemo.md) – Home Assistant voice satellite with a self-trained wake word
- [Voice device with the Waveshare board](07-sprache-ueberall/voice-waveshare.md) – a voice satellite to build yourself: setup Wi-Fi, own wake word, answers away from home
- [Voice via Alexa](07-sprache-ueberall/sprache-alexa.md) – talk to the knowledge base with all Echo devices
- [Alexa and Home Assistant](07-sprache-ueberall/alexa-home-assistant.md) – control lamps in both (Matterbridge)
- [Mnemo-Terminal](11-extra-projekte/mnemo-terminal.md) – type or speak questions, also on the road with just internet, no VPN
- [Voice in the terminal](07-sprache-ueberall/sprache-terminal.md) – how it fits next to the other ways

### 11 – Extra projects

Standalone home-network hobby projects — not a Mnemosyneum core function. Most are documented in German only; these two have an English page:

- [Mnemo band (wrist companion)](11-extra-projekte/mnemo-band.md) — M5StickC with clock, server status, shopping list and focus timer, actively in development
- [Mnemo-Terminal (Cardputer)](11-extra-projekte/mnemo-terminal.md) — M5 Cardputer for typing/speaking; on the go via webspace relay or port forwarding+DynDNS (both ways), actively in development
- [Using the Mnemo-Terminal](11-extra-projekte/mnemo-terminal-bedienung.md) — all keys and key combinations on the Cardputer ADV
- [Build and customise your own Mnemo-Terminal](11-extra-projekte/mnemo-terminal-eigenes.md) — own server or separate services, own name, logo and start sound
- [Mnemosyneum on the Fire TV](11-extra-projekte/firetv.md) — the dashboard on your television, a full-screen WebView driven by the remote

---

## How this wiki is structured

Every article follows the same scheme: goal, requirements, step-by-step guide,
verification, common problems, undo, further reading.

---

## This wiki is itself part of the knowledge system

The wiki lives under `docs/wiki/` – content there can be registered as a
knowledge source and processed automatically by a curator. So the wiki not only
explains the system, it can become part of the knowledge the system has about
itself.
