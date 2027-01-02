// Mnemosyneum -- dashboard configuration (ADR-0076 addendum).
//
// One card per browsable service. "local" = mnemo-<dienst>.local
// (WiFi, mDNS), "vpn" = mnemo-<dienst>.fritz.box (VPN, see
// docs/wiki/04-betrieb/vpn-zugriff.md) -- index.html detects on
// load which of the two ways the dashboard itself was opened
// through, and links consistently to match.
//
// 2026-11-04: "port" = port address on mnemosyneum.fritz.box -- the
// only name the FRITZ!Box itself knows. So it also works
// when the iPhone in the VPN uses the FRITZ!Box instead of the Pi-holes as
// DNS server (IPSec profile, really observed on mobile) --
// entry point then: https://mnemosyneum.fritz.box:1443/
//
// 2026-11-11 (ADR-0105, Mnemosyneum app): "app" = path on the dashboard
// origin itself. Caddy forwards /jobs, /wissen, /import, /gesundheit,
// /icloud, /backup and /v1/* there to the Job API; if a card has
// "app", index.html always links this path (same origin = stays
// in the installed iPhone app). local/vpn/port stay documented as direct
// addresses and keep working.
//
// name_en/description_en: English texts for the language switch (ADR-0136,
// mnemo-i18n.js); icon mapping keeps using the German name.
//
// The Ask API (mnemo-ask) is deliberately NOT listed -- a pure
// JSON API without browser UI (checked with curl, GET / returns
// only {"status":"ok",...}), a dashboard card for it would be useless.
window.DASHBOARD_CONFIG = {
  title: "Mnemosyneum",
  services: [
    {
      name: "Open WebUI",
      description: "Chat-Oberfläche",
      description_en: "Chat interface",
      icon: "💬",
      local: "https://mnemo-chat.local/",
      vpn: "https://mnemo-chat.fritz.box/",
      port: "https://mnemosyneum.fritz.box/",
    },
    {
      // 2026-11-12: open Open WebUI directly with the local coding model
      // (?models= preselects the model; created by openwebui_seed_config.py)
      name: "Coding-Assistent",
      description: "Mnemo-Coder · lokal",
      description_en: "Mnemo-Coder · local",
      name_en: "Coding assistant",
      icon: "⌨️",
      local: "https://mnemo-chat.local/?models=mnemo-coder",
      vpn: "https://mnemo-chat.fritz.box/?models=mnemo-coder",
      port: "https://mnemosyneum.fritz.box/?models=mnemo-coder",
    },
    {
      name: "Wiki",
      description: "Benutzer-Dokumentation",
      description_en: "User documentation",
      icon: "📖",
      local: "https://mnemo-wiki.local/",
      vpn: "https://mnemo-wiki.fritz.box/",
      port: "https://mnemosyneum.fritz.box:8443/",
    },
    {
      // 2026-11-14: Home Assistant has no proxy route (host network, own
      // port 8123) -- index.html replaces "{host}" with the name under which
      // the dashboard was opened.
      name: "Home Assistant",
      description: "Smart Home",
      icon: "🏠",
      url: "http://{host}:8123/",
    },
    {
      name: "Immich",
      description: "Fotos & Videos",
      description_en: "Photos & videos",
      icon: "🖼️",
      local: "https://mnemo-fotos.local/",
      vpn: "https://mnemo-fotos.fritz.box/",
      port: "https://mnemosyneum.fritz.box:2443/",
    },
    {
      // ADR-0183: keep the page and its API on the configured dashboard origin.
      name: "Kreativstudio",
      name_en: "Creative studio",
      app: "/studio.html",
      description: "Videoschnitt · Thumbnails · Shorts",
      description_en: "Video editing · Thumbnails · Shorts",
    },
    {
      // ADR-0225: cut sounds and words out of videos, podcasts and streams, collect and play them.
      name: "Tonbibliothek",
      name_en: "Sound library",
      app: "/tonbibliothek.html",
      description: "Töne & Wörter schneiden, sammeln, abspielen",
      description_en: "Cut, collect and play sounds & words",
    },
    {
      // ADR-0227: game collection for the handheld Mnemo-Boy, free games, transfer over Wi-Fi.
      name: "Spiele",
      name_en: "Games",
      app: "/spiele.html",
      description: "Sammlung & freie Spiele für den Mnemo-Boy",
      description_en: "Collection & free games for the Mnemo-Boy",
    },
    {
      // ADR-0197: Morgenbriefing je Person konfigurieren (Zeit, Kanäle, Inhalte).
      name: "Morgenbriefing",
      name_en: "Morning briefing",
      app: "/morgenbriefing.html",
      description: "Pro Person: wann, worüber, welcher Weg",
      description_en: "Per person: when, what, which channel",
    },
    {
      // ADR-0198: benannte Rezepte ansehen, ausführen, planen.
      name: "Workflows",
      name_en: "Workflows",
      app: "/workflow.html",
      description: "Rezepte: ausführen & planen",
      description_en: "Recipes: run & schedule",
    },
    {
      // ADR-0206: Rezept-Link -> Notiz (Server-Sammlung + Apple Notizen).
      name: "Rezepte",
      name_en: "Recipes",
      app: "/rezepte.html",
      description: "Rezept-Link speichern & als Notiz ablegen",
      description_en: "Save a recipe link as a note",
    },
    {
      // ADR-0212: eigene Stimme aus einer Aufnahme (OmniVoice-Klon).
      name: "Eigene Stimme",
      name_en: "Own voice",
      app: "/stimme.html",
      description: "Stimme aus Aufnahme anlegen & als Antwortstimme wählen",
      description_en: "Create a voice from a recording & pick it as the answer voice",
    },
    {
      name: "Navidrome",
      description: "Musik-Streaming",
      description_en: "Music streaming",
      icon: "🎵",
      local: "https://mnemo-musik.local/",
      vpn: "https://mnemo-musik.fritz.box/",
      port: "https://mnemosyneum.fritz.box:4443/",
    },
    {
      // ADR-0116: Music Assistant runs in the host network; HTTPS via the proxy
      // on port 11443 (no own mnemo-* name needed, like Home Assistant)
      name: "Music Assistant",
      description: "Musik im ganzen Haus",
      description_en: "Music in the whole house",
      icon: "🔊",
      url: "https://{host}:11443/",
    },
    {
      // ADR-0202: TidalCycles im Browser via Strudel, lokal gehostet unter /strudel/.
      name: "TidalCycles",
      name_en: "TidalCycles",
      app: "/strudel/",
      description: "Live-Coding Musik · Strudel",
      description_en: "Live coding music · Strudel",
    },
    {
      name: "Jellyfin",
      description: "Video-Mediaserver",
      description_en: "Video media server",
      icon: "🎬",
      local: "https://mnemo-video.local/",
      vpn: "https://mnemo-video.fritz.box/",
      port: "https://mnemosyneum.fritz.box:7443/",
    },
    {
      name: "Vaultwarden",
      description: "Passwortverwaltung",
      description_en: "Password manager",
      icon: "🔐",
      local: "https://mnemo-vault.local/",
      vpn: "https://mnemo-vault.fritz.box/",
      port: "https://mnemosyneum.fritz.box:6443/",
    },
    {
      name: "n8n",
      description: "Automatisierung",
      description_en: "Automation",
      icon: "⚙️",
      local: "https://mnemo-n8n.local/",
      vpn: "https://mnemo-n8n.fritz.box/",
      port: "https://mnemosyneum.fritz.box:3443/",
    },
    {
      // ADR-0117: view your own cameras (Ring, OctoPrint …), home network/VPN only.
      // Page from the Job API (/kameras), behind the API key.
      name: "Kameras",
      app: "/kameras",
      description: "Eigene Kameras ansehen",
      description_en: "View your own cameras",
      name_en: "Cameras",
      icon: "📹",
      local: "https://mnemo-jobs.local/kameras",
      vpn: "https://mnemo-jobs.fritz.box/kameras",
      port: "https://mnemosyneum.fritz.box:9443/kameras",
    },
    {
      // ADR-0119: create a 3D model from photos (locally, without cloud), only
      // home network/VPN. Page from the Job API (/3d), behind the API key.
      name: "3D aus Fotos",
      app: "/3d",
      description: "Fotos → 3D-Modell",
      description_en: "Photos → 3D model",
      name_en: "3D from photos",
      icon: "🧊",
      local: "https://mnemo-jobs.local/3d",
      vpn: "https://mnemo-jobs.fritz.box/3d",
      port: "https://mnemosyneum.fritz.box:9443/3d",
    },
    {
      // ADR-0201: keep both pages on this origin for local model handoff.
      name: "Forma CAD",
      name_en: "Forma CAD",
      app: "/forma-cad/",
      description: "3D-Konstruktion · STEP · STL · 3DM",
      description_en: "3D design · STEP · STL · 3DM",
    },
    {
      name: "Slicer",
      name_en: "Slicer",
      app: "/slicer.html",
      description: "3D-Druck · STL zu G-Code",
      description_en: "3D printing · STL to G-code",
    },
    {
      // Fritzing (ADR-0203): Desktop-App über einen Browser-Desktop
      // (compose/system/fritzing.yml, Selkies/webtop) hinter dem Proxy auf
      // :12443 (vertrauenswürdiges lokales Zertifikat). Am Computer gedacht
      // (Maus-Werkzeug). Öffnet extern in neuem Tab.
      name: "Fritzing",
      name_en: "Fritzing",
      url: "https://{host}:12443/",
      description: "Elektronik · Schaltplan & Platine (Desktop im Browser)",
      description_en: "Electronics · schematic & PCB (desktop in the browser)",
    },
    {
      // Wake word recording page (recorder.py, service on port 5071, Caddy
      // /nemo-sammeln). The family records wake words -> real training.
      // Runs on the dashboard origin, hence a relative app path.
      name: "Weckwort aufnehmen",
      app: "/nemo-sammeln/",
      description: "Nemo & eigene Weckwörter einsprechen",
      description_en: "Record Nemo & your own wake words",
      name_en: "Record wake word",
      icon: "🎙️",
      local: "https://mnemosyneum.local:1443/nemo-sammeln/",
      vpn: "https://mnemosyneum.fritz.box:1443/nemo-sammeln/",
      port: "https://mnemosyneum.fritz.box:1443/nemo-sammeln/",
    },
    {
      // Container overview: which exist and which are running, /container.html.
      name: "Container",
      app: "/container.html",
      description: "Welche laufen, welche nicht",
      description_en: "Which are running, which aren't",
      icon: "📦",
      local: "https://mnemosyneum.local:1443/container.html",
      vpn: "https://mnemosyneum.fritz.box:1443/container.html",
      port: "https://mnemosyneum.fritz.box:1443/container.html",
    },
    {
      // Connect an external, OpenAI-compatible LLM via API key (optional; local
      // stays the default). Page from the Job API (/externes-llm), API key.
      name: "Externes LLM",
      app: "/externes-llm",
      description: "Externes KI-Modell per API-Key",
      description_en: "External AI model via API key",
      name_en: "External LLM",
      icon: "🧠",
      local: "https://mnemo-jobs.local/externes-llm",
      vpn: "https://mnemo-jobs.fritz.box/externes-llm",
      port: "https://mnemosyneum.fritz.box:9443/externes-llm",
    },
    {
      name: "Sprint/Task starten",
      app: "/jobs",
      description: "Job auslösen",
      description_en: "Trigger a job",
      name_en: "Start sprint/task",
      icon: "🚀",
      local: "https://mnemo-jobs.local/",
      vpn: "https://mnemo-jobs.fritz.box/",
      port: "https://mnemosyneum.fritz.box:9443/",
    },
    {
      name: "Wissen hinzufügen",
      app: "/wissen",
      description: "Webseite, Video, Podcast, Recherche",
      description_en: "Web page, video, podcast, research",
      name_en: "Add knowledge",
      icon: "🧠",
      local: "https://mnemo-knowledge.local/",
      vpn: "https://mnemo-knowledge.fritz.box/",
      port: "https://mnemosyneum.fritz.box:9443/wissen",
    },
    {
      // ADR-0122/0127: knowledge map -- list of all knowledge objects (refresh,
      // forget, private yes/no).
      // Static page in the dashboard folder (Caddy file_server, port 1443); it
      // fetches the map data + actions with the API key from the Job API.
      name: "Wissenskarte",
      app: "/wissenskarte.html",
      description: "Alle Wissensobjekte · Auffrischen, Vergessen, Privat",
      description_en: "All knowledge objects · refresh, forget, private",
      name_en: "Knowledge map",
      icon: "🗺️",
      local: "https://mnemosyneum.local:1443/wissenskarte.html",
      vpn: "https://mnemosyneum.fritz.box:1443/wissenskarte.html",
      port: "https://mnemosyneum.fritz.box:1443/wissenskarte.html",
    },
    {
      name: "Chat-Import",
      app: "/import",
      description: "ChatGPT/Claude-Export",
      description_en: "ChatGPT/Claude export",
      name_en: "Chat import",
      icon: "📥",
      local: "https://mnemo-knowledge.local/import",
      vpn: "https://mnemo-knowledge.fritz.box/import",
      port: "https://mnemosyneum.fritz.box:9443/import",
    },
    {
      name: "Gesundheit",
      app: "/gesundheit",
      description: "Apple Health & Strava",
      description_en: "Apple Health & Strava",
      name_en: "Health",
      icon: "❤️",
      local: "https://mnemo-knowledge.local/gesundheit",
      vpn: "https://mnemo-knowledge.fritz.box/gesundheit",
      port: "https://mnemosyneum.fritz.box:9443/gesundheit",
    },
    {
      name: "iCloud",
      app: "/icloud",
      description: "Fotos & Drive holen",
      description_en: "Fetch photos & Drive",
      icon: "☁️",
      local: "https://mnemo-knowledge.local/icloud",
      vpn: "https://mnemo-knowledge.fritz.box/icloud",
      port: "https://mnemosyneum.fritz.box:9443/icloud",
    },
    {
      name: "Backup",
      app: "/backup",
      description: "Verbindungen & Jobs",
      description_en: "Connections & jobs",
      icon: "🛟",
      local: "https://mnemo-knowledge.local/backup",
      vpn: "https://mnemo-knowledge.fritz.box/backup",
      port: "https://mnemosyneum.fritz.box:9443/backup",
    },
    {
      // ADR-0107/0108: night shift (use idle times) + test service overview
      name: "Nachtschicht",
      app: "/nachtschicht",
      description: "Ruhezeiten & Testdienst",
      description_en: "Idle times & test service",
      name_en: "Night shift",
      icon: "🌙",
      local: "https://mnemo-knowledge.local/nachtschicht",
      vpn: "https://mnemo-knowledge.fritz.box/nachtschicht",
      port: "https://mnemosyneum.fritz.box:9443/nachtschicht",
    },
    {
      // ADR-0216: which service reports, and on which way and device.
      name: "Mitteilungen",
      name_en: "Notifications",
      app: "/mitteilungen.html",
      description: "Je Dienst: was, wie und wo gemeldet wird",
      description_en: "Per service: what is reported, how and where",
    },
    {
      // ADR-0221: who sees private knowledge, what leaves the house, what is kept.
      name: "Datenschutz",
      name_en: "Privacy",
      app: "/datenschutz.html",
      description: "Wer sieht was, was geht raus, was bleibt",
      description_en: "Who sees what, what leaves, what is kept",
    },
    {
      // ADR-0218/0219: timed reminders, and what the terminal remembers.
      name: "Erinnerungen",
      name_en: "Reminders",
      app: "/erinnerungen.html",
      description: "Mit Uhrzeit erinnern · Gedächtnis des Terminals",
      description_en: "Timed reminders · the terminal's memory",
    },
    {
      // ADR-0217: pocket terminal -- lock it when lost, see the last contact.
      name: "Mnemo-Terminal",
      app: "/terminal.html",
      description: "Sperren bei Verlust · letzter Kontakt",
      description_en: "Lock when lost · last contact",
    },
    {
      // ADR-0123: alarm agent -- monitor conditions and notify via push
      // (first alarm: GPU price alarm). Page from the Job API (/alarme),
      // actions behind the API key (administrators only).
      name: "Alarme",
      app: "/alarme",
      description: "Preisalarm & Waechter · Push",
      description_en: "Price alarm & watchers · push",
      name_en: "Alarms",
      icon: "🔔",
      local: "https://mnemo-jobs.local/alarme",
      vpn: "https://mnemo-jobs.fritz.box/alarme",
      port: "https://mnemosyneum.fritz.box:9443/alarme",
    },
    {
      // ADR-0172: the macOS app ("Nemo für den Mac") -- state, tools, key for the app
      // (actions behind the API key, admins only).
      name: "Mac-Agent",
      app: "/mac",
      description: "Nemo für den Mac · iCloud",
      description_en: "Nemo for the Mac · iCloud",
      name_en: "Mac agent",
      icon: "💻",
      local: "https://mnemo-jobs.local/mac",
      vpn: "https://mnemo-jobs.fritz.box/mac",
      port: "https://mnemosyneum.fritz.box:9443/mac",
    },
    {
      // ADR-0177: map -- places, routes, photo locations; OSM/satellite tiles, local Leaflet.
      name: "Karte",
      app: "/karte",
      description: "Orte & Routen · Karte/Satellit · GPX, Fotos",
      description_en: "Places & routes · map/satellite · GPX, photos",
      name_en: "Map",
      icon: "🗺️",
      local: "https://mnemosyneum.local:1443/karte",
      vpn: "https://mnemosyneum.fritz.box:1443/karte",
      port: "https://mnemosyneum.fritz.box:1443/karte",
    },
    {
      // ADR-0176: network scan -- find/identify devices on your own subnets and run
      // non-destructive checks; page from the Job API (/netzscan), behind the key.
      name: "Netzwerk-Scan",
      app: "/netzscan",
      description: "Geräte finden · Schwachstellen prüfen",
      description_en: "Find devices · check for weaknesses",
      name_en: "Network scan",
      icon: "🛡️",
      local: "https://mnemosyneum.local:1443/netzscan",
      vpn: "https://mnemosyneum.fritz.box:1443/netzscan",
      port: "https://mnemosyneum.fritz.box:1443/netzscan",
    },
    {
      // ADR-0232: a shell of this server in the browser, instead of an SSH app. Opens only with
      // the dashboard password.
      name: "Kommandozeile",
      app: "/cli.html",
      description: "Befehle am Server · CLI statt SSH-App",
      description_en: "Commands on the server · CLI instead of an SSH app",
      name_en: "Command line",
      icon: "⌨️",
      local: "https://mnemosyneum.local:1443/cli.html",
      vpn: "https://mnemosyneum.fritz.box:1443/cli.html",
      port: "https://mnemosyneum.fritz.box:1443/cli.html",
    },
    {
      // ADR-0175: project workshop -- Claude plans once, the local coder builds part by
      // part against acceptance tests; page from the Job API (/werkstatt), behind the key.
      name: "Projektwerkstatt",
      app: "/werkstatt",
      description: "Wunsch → Claude plant, lokales Modell baut",
      description_en: "Wish → Claude plans, local model builds",
      name_en: "Project workshop",
      icon: "🛠️",
      local: "https://mnemosyneum.local:1443/werkstatt",
      vpn: "https://mnemosyneum.fritz.box:1443/werkstatt",
      port: "https://mnemosyneum.fritz.box:1443/werkstatt",
    },
    {
      // 2026-12-13 (ADR-0141 addendum): CSR editor, pure browser page built by the
      // local coding agent; services/system/mnemo-tools/csr-editor/, served at /csr-editor/.
      name: "CSR-Editor",
      app: "/csr-editor/",
      description: "openssl-req-Befehl zerlegen · CSR und Schlüssel erzeugen",
      description_en: "Split an openssl req command · create CSR and key",
      name_en: "CSR editor",
      icon: "📜",
      local: "https://mnemosyneum.local:1443/csr-editor/",
      vpn: "https://mnemosyneum.fritz.box:1443/csr-editor/",
      port: "https://mnemosyneum.fritz.box:1443/csr-editor/",
    },
    {
      // ADR-0153: describe a logo -> picture from the local image model ->
      // SVG with sliders for colours and detail (actions behind the API key, admins only).
      name: "Logo & SVG",
      app: "/logo",
      description: "Logo beschreiben · SVG mit Detailregler",
      description_en: "Describe a logo · SVG with detail slider",
      name_en: "Logo & SVG",
      icon: "✏️",
      local: "https://mnemo-jobs.local/logo",
      vpn: "https://mnemo-jobs.fritz.box/logo",
      port: "https://mnemosyneum.fritz.box:9443/logo",
    },
    {
      // ADR-0157: language packs -- install voices so Mnemosyneum also speaks
      // other languages (HA pipeline per language, chat read-aloud), admins only.
      name: "Sprachen",
      app: "/sprachen",
      description: "Weitere Sprachen verstehen & sprechen",
      description_en: "Understand & speak more languages",
      name_en: "Languages",
      icon: "🗣️",
      local: "https://mnemo-jobs.local/sprachen",
      vpn: "https://mnemo-jobs.fritz.box/sprachen",
      port: "https://mnemosyneum.fritz.box:9443/sprachen",
    },
  ],
};
