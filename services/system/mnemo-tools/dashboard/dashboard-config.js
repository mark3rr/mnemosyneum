// Mnemosyneum -- Dashboard-Konfiguration (ADR-0076-Nachtrag).
//
// Eine Karte pro browsbarem Dienst. "local" = mnemo-<dienst>.local
// (WLAN, mDNS), "vpn" = mnemo-<dienst>.fritz.box (VPN, siehe
// docs/wiki/04-betrieb/vpn-zugriff.md) -- index.html erkennt beim
// Laden automatisch, über welchen der beiden Wege das Dashboard
// selbst aufgerufen wurde, und verlinkt entsprechend konsistent.
//
// 2026-11-04: "port" = Portadresse auf mnemosyneum.fritz.box -- den
// einzigen Namen, den die FRITZ!Box selbst kennt. Funktioniert damit
// auch, wenn das iPhone im VPN die FRITZ!Box statt der Pi-holes als
// DNS-Server benutzt (IPSec-Profil, real beobachtet im Mobilfunk) --
// Einstieg dann: https://mnemosyneum.fritz.box:1443/
//
// 2026-11-11 (ADR-0105, Mnemosyneum-App): "app" = Pfad auf dem Dashboard-
// Ursprung selbst. Caddy leitet /jobs, /wissen, /import, /gesundheit,
// /icloud, /backup und /v1/* dort an die Job API weiter; hat eine Karte
// "app", verlinkt index.html immer diesen Pfad (gleicher Ursprung = bleibt
// in der installierten iPhone-App). local/vpn/port bleiben als Direkt-
// adressen dokumentiert und funktionieren weiterhin.
//
// Die Ask API (mnemo-ask) ist bewusst NICHT aufgeführt -- reine
// JSON-API ohne Browser-Oberfläche (per curl geprüft, GET / liefert
// nur {"status":"ok",...}), eine Dashboard-Karte dafür wäre nutzlos.
window.DASHBOARD_CONFIG = {
  title: "Mnemosyneum",
  services: [
    {
      name: "Open WebUI",
      description: "Chat-Oberfläche",
      icon: "💬",
      local: "https://mnemo-chat.local/",
      vpn: "https://mnemo-chat.fritz.box/",
      port: "https://mnemosyneum.fritz.box/",
    },
    {
      // 2026-11-12: Open WebUI direkt mit dem lokalen Coding-Modell öffnen
      // (?models= wählt das Modell vor; angelegt von openwebui_seed_config.py)
      name: "Coding-Assistent",
      description: "Mnemo-Coder · lokal",
      icon: "⌨️",
      local: "https://mnemo-chat.local/?models=mnemo-coder",
      vpn: "https://mnemo-chat.fritz.box/?models=mnemo-coder",
      port: "https://mnemosyneum.fritz.box/?models=mnemo-coder",
    },
    {
      name: "Wiki",
      description: "Benutzer-Dokumentation",
      icon: "📖",
      local: "https://mnemo-wiki.local/",
      vpn: "https://mnemo-wiki.fritz.box/",
      port: "https://mnemosyneum.fritz.box:8443/",
    },
    {
      // 2026-11-14: Home Assistant hat keine Proxy-Route (Host-Netz, eigener
      // Port 8123) -- "{host}" ersetzt index.html durch den Namen, unter dem
      // das Dashboard aufgerufen wurde.
      name: "Home Assistant",
      description: "Smart Home",
      icon: "🏠",
      url: "http://{host}:8123/",
    },
    {
      name: "Immich",
      description: "Fotos & Videos",
      icon: "🖼️",
      local: "https://mnemo-fotos.local/",
      vpn: "https://mnemo-fotos.fritz.box/",
      port: "https://mnemosyneum.fritz.box:2443/",
    },
    {
      name: "Navidrome",
      description: "Musik-Streaming",
      icon: "🎵",
      local: "https://mnemo-musik.local/",
      vpn: "https://mnemo-musik.fritz.box/",
      port: "https://mnemosyneum.fritz.box:4443/",
    },
    {
      // ADR-0116: Music Assistant läuft im Host-Netz; HTTPS über den Proxy
      // auf Port 11443 (kein eigener mnemo-*-Name nötig, wie Home Assistant)
      name: "Music Assistant",
      description: "Musik im ganzen Haus",
      icon: "🔊",
      url: "https://{host}:11443/",
    },
    {
      name: "Jellyfin",
      description: "Video-Mediaserver",
      icon: "🎬",
      local: "https://mnemo-video.local/",
      vpn: "https://mnemo-video.fritz.box/",
      port: "https://mnemosyneum.fritz.box:7443/",
    },
    {
      name: "Vaultwarden",
      description: "Passwortverwaltung",
      icon: "🔐",
      local: "https://mnemo-vault.local/",
      vpn: "https://mnemo-vault.fritz.box/",
      port: "https://mnemosyneum.fritz.box:6443/",
    },
    {
      name: "n8n",
      description: "Automatisierung",
      icon: "⚙️",
      local: "https://mnemo-n8n.local/",
      vpn: "https://mnemo-n8n.fritz.box/",
      port: "https://mnemosyneum.fritz.box:3443/",
    },
    {
      // ADR-0117: eigene Kameras ansehen (Ring, OctoPrint …), nur Heimnetz/VPN.
      // Seite von der Job API (/kameras), hinter dem API-Schlüssel.
      name: "Kameras",
      app: "/kameras",
      description: "Eigene Kameras ansehen",
      icon: "📹",
      local: "https://mnemo-jobs.local/kameras",
      vpn: "https://mnemo-jobs.fritz.box/kameras",
      port: "https://mnemosyneum.fritz.box:9443/kameras",
    },
    {
      // ADR-0119: aus Fotos ein 3D-Modell erzeugen (lokal, ohne Cloud), nur
      // Heimnetz/VPN. Seite von der Job API (/3d), hinter dem API-Schlüssel.
      name: "3D aus Fotos",
      app: "/3d",
      description: "Fotos → 3D-Modell",
      icon: "🧊",
      local: "https://mnemo-jobs.local/3d",
      vpn: "https://mnemo-jobs.fritz.box/3d",
      port: "https://mnemosyneum.fritz.box:9443/3d",
    },
    {
      // Wake-Word-Aufnahmeseite (recorder.py, Dienst auf Port 5071, Caddy
      // /nemo-sammeln). Familie spricht Weckwoerter ein -> echtes Training.
      // Laeuft auf dem Dashboard-Ursprung, daher relativer app-Pfad.
      name: "Weckwort aufnehmen",
      app: "/nemo-sammeln/",
      description: "Nemo & eigene Weckwörter einsprechen",
      icon: "🎙️",
      local: "https://mnemosyneum.local:1443/nemo-sammeln/",
      vpn: "https://mnemosyneum.fritz.box:1443/nemo-sammeln/",
      port: "https://mnemosyneum.fritz.box:1443/nemo-sammeln/",
    },
    {
      // Watch-/handschuhfreundliche Steuerseite (grosse Knoepfe), /steuern.html.
      name: "Steuern",
      app: "/steuern.html",
      description: "Grosse Knoepfe fuer unterwegs",
      icon: "🎛️",
      local: "https://mnemosyneum.local:1443/steuern.html",
      vpn: "https://mnemosyneum.fritz.box:1443/steuern.html",
      port: "https://mnemosyneum.fritz.box:1443/steuern.html",
    },
    {
      // Container-Uebersicht: welche es gibt und welche laufen, /container.html.
      name: "Container",
      app: "/container.html",
      description: "Welche laufen, welche nicht",
      icon: "📦",
      local: "https://mnemosyneum.local:1443/container.html",
      vpn: "https://mnemosyneum.fritz.box:1443/container.html",
      port: "https://mnemosyneum.fritz.box:1443/container.html",
    },
    {
      // Externes, OpenAI-kompatibles LLM per API-Key anbinden (optional; lokal
      // bleibt Standard). Seite von der Job API (/externes-llm), API-Schluessel.
      name: "Externes LLM",
      app: "/externes-llm",
      description: "Externes KI-Modell per API-Key",
      icon: "🧠",
      local: "https://mnemo-jobs.local/externes-llm",
      vpn: "https://mnemo-jobs.fritz.box/externes-llm",
      port: "https://mnemosyneum.fritz.box:9443/externes-llm",
    },
    {
      name: "Sprint/Task starten",
      app: "/jobs",
      description: "Job auslösen",
      icon: "🚀",
      local: "https://mnemo-jobs.local/",
      vpn: "https://mnemo-jobs.fritz.box/",
      port: "https://mnemosyneum.fritz.box:9443/",
    },
    {
      name: "Wissen hinzufügen",
      app: "/wissen",
      description: "Webseite, Video, Podcast, Recherche",
      icon: "🧠",
      local: "https://mnemo-knowledge.local/",
      vpn: "https://mnemo-knowledge.fritz.box/",
      port: "https://mnemosyneum.fritz.box:9443/wissen",
    },
    {
      // ADR-0122/0127: Wissenskarte -- Liste aller Wissensobjekte (Auffrischen,
      // Vergessen, Privat ja/nein).
      // Statische Seite im Dashboard-Ordner (Caddy file_server, Port 1443); die
      // Kartendaten + Aktionen holt sie per API-Schluessel von der Job API.
      name: "Wissenskarte",
      app: "/wissenskarte.html",
      description: "Alle Wissensobjekte · Auffrischen, Vergessen, Privat",
      icon: "🗺️",
      local: "https://mnemosyneum.local:1443/wissenskarte.html",
      vpn: "https://mnemosyneum.fritz.box:1443/wissenskarte.html",
      port: "https://mnemosyneum.fritz.box:1443/wissenskarte.html",
    },
    {
      name: "Chat-Import",
      app: "/import",
      description: "ChatGPT/Claude-Export",
      icon: "📥",
      local: "https://mnemo-knowledge.local/import",
      vpn: "https://mnemo-knowledge.fritz.box/import",
      port: "https://mnemosyneum.fritz.box:9443/import",
    },
    {
      name: "Gesundheit",
      app: "/gesundheit",
      description: "Apple Health & Strava",
      icon: "❤️",
      local: "https://mnemo-knowledge.local/gesundheit",
      vpn: "https://mnemo-knowledge.fritz.box/gesundheit",
      port: "https://mnemosyneum.fritz.box:9443/gesundheit",
    },
    {
      name: "iCloud",
      app: "/icloud",
      description: "Fotos & Drive holen",
      icon: "☁️",
      local: "https://mnemo-knowledge.local/icloud",
      vpn: "https://mnemo-knowledge.fritz.box/icloud",
      port: "https://mnemosyneum.fritz.box:9443/icloud",
    },
    {
      name: "Backup",
      app: "/backup",
      description: "Verbindungen & Jobs",
      icon: "🛟",
      local: "https://mnemo-knowledge.local/backup",
      vpn: "https://mnemo-knowledge.fritz.box/backup",
      port: "https://mnemosyneum.fritz.box:9443/backup",
    },
    {
      // ADR-0107/0108: Nachtschicht (Ruhezeiten nutzen) + Testdienst-Übersicht
      name: "Nachtschicht",
      app: "/nachtschicht",
      description: "Ruhezeiten & Testdienst",
      icon: "🌙",
      local: "https://mnemo-knowledge.local/nachtschicht",
      vpn: "https://mnemo-knowledge.fritz.box/nachtschicht",
      port: "https://mnemosyneum.fritz.box:9443/nachtschicht",
    },
    {
      // ADR-0123: Alarm-Agent -- Bedingungen ueberwachen und per Push melden
      // (erster Alarm: GPU-Preisalarm). Seite von der Job API (/alarme),
      // Aktionen hinter dem API-Schluessel (nur Verwalter).
      name: "Alarme",
      app: "/alarme",
      description: "Preisalarm & Waechter · Push",
      icon: "🔔",
      local: "https://mnemo-jobs.local/alarme",
      vpn: "https://mnemo-jobs.fritz.box/alarme",
      port: "https://mnemosyneum.fritz.box:9443/alarme",
    },
  ],
};
