// =============================================================================
// Mnemosyneum -- shared icon source (line SVG in a uniform style)
// -----------------------------------------------------------------------------
// Used by:   index.html (dashboard tiles)
//             include this file; the flyer (flyer.html) hard-codes the same
//             paths, the native apps (iPhone/Watch) mirror them.
// Why one file: ONE design everywhere -- formerly every UI had its
//             own copy or showed emoji; new icons are now added only here
//             and appear the same everywhere.
// Usage:     window.mnemoIconFor(name) -> finished "<svg…>…</svg>" or null
//             (null = no matching icon; the page then uses its emoji).
//             All icons: viewBox 24, strokes only (no fill), currentColor
//             via CSS; mapping service name -> icon below in iconFor().
// =============================================================================
(function (global) {
  "use strict";

  // --- Icon set: key -> inner SVG drawing (without the <svg> wrapper) ---------
  var ICONS = {
    chat: '<path d="M4 5h16v10H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
    wiki: '<path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4z"/><path d="M20 4h-4a2 2 0 0 0-2 2"/><path d="M20 4v14h-6"/>',
    photo: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="m21 16-5-5-8 8"/>',
    music: '<path d="M9 18V6l11-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
    studio: '<path d="M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/><path d="m3 9-.7-3.2L20 2l.7 3.2Z M7 4.8l2.5 2.8m3.4-4.1 2.5 2.8"/><path d="m10 12 5 3-5 3Z"/>',
    vault: '<rect x="4" y="10" width="16" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15" r="1.4"/>',
    flow: '<circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><path d="M7 6h10M6 8l5 8M18 8l-5 8"/>',
    recipe: '<path d="M6 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a2 2 0 0 1-2-2z"/><path d="M9 3v5l2-1.4L13 8V3"/><path d="M9 13h6M9 16h4"/>',
    stimme: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/>',  // ADR-0212: eigene Stimme (Mikrofon)
    rocket: '<path d="M12 3c3 2 5 6 5 10l-2 3H9l-2-3c0-4 2-8 5-10z"/><circle cx="12" cy="10" r="1.6"/><path d="M9 16l-2 4M15 16l2 4M12 16v5"/>',
    brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 3 3V4z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-3 3V4z"/>',
    import: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
    health: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/><path d="M5 12h3l2-3 3 6 2-3h4"/>',
    cloud: '<path d="M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 9.2 4.5 4.5 0 0 0 7 18z"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    code: '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    karte: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',
    radar: '<path d="M12 12 19 5"/><path d="M12 3a9 9 0 1 0 9 9"/><path d="M12 8a4 4 0 1 0 4 4"/><circle cx="12" cy="12" r="1"/>',
    tools: '<path d="M14.5 6.5a4 4 0 0 0 5 5l-8.5 8.5a2.1 2.1 0 0 1-3-3z"/><path d="M14.5 6.5 17 4l3 3-2.5 2.5"/><path d="m4 4 5 5M4 4l2-1 1 2"/>',
    cert: '<path d="M6 3h9l4 4v8"/><path d="M6 3v18h7"/><path d="M14 3v5h5"/><circle cx="17" cy="17" r="3"/><path d="m15.5 19.5-1 2.5 2.5-1 2.5 1-1-2.5"/>',
    printer: '<path d="M7 8V3h10v5"/><rect x="3" y="8" width="18" height="9" rx="2"/><path d="M7 14h10v7H7z"/>',
    moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/><path d="M16 4v3M14.5 5.5h3"/>',
    backup: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 4v5M12 15v5M4 12h5M15 12h5"/>',
    home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    camera: '<path d="M3 7h3l2-2h8l2 2h3v12H3z"/><circle cx="12" cy="13" r="3.5"/>',
    cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',          // ADR-0119: 3D from photos
    // ADR-0201: a drafting square for design, a nozzle above the print layers for slicing.
    forma: '<path d="M3 3v18h18zM8 13v4h4zM3 9h2M3 13h2M3 17h2"/>',
    slicer: '<path d="M8 3h8v4l-3 3v2h-2v-2L8 7zM8 7h8M3 13l9 4 9-4M3 17l9 4 9-4"/>',
    chip: '<rect x="7" y="7" width="10" height="10" rx="1.5"/><rect x="10" y="10" width="4" height="4"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',  // ADR-0121: externes LLM
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0"/><path d="M12 17.5V21M8.5 21h7"/>',
    sliders: '<path d="M4 6h8M16 6h4M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="14" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    stack: '<path d="M12 3l8 4-8 4-8-4z"/><path d="M4 12l8 4 8-4"/><path d="M4 17l8 4 8-4"/>',
    nas: '<rect x="4" y="3" width="16" height="7" rx="2"/><rect x="4" y="14" width="16" height="7" rx="2"/><path d="M8 6.5h.01M8 17.5h.01M12 6.5h4M12 17.5h4"/>',
    map: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',  // ADR-0122: knowledge map (scatter/map picture)
    search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',  // research/search (knowledge page)
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',  // ADR-0123: alarms (bell)
    lang: '<path d="M4 5h9M8.5 3v2M6 5c.6 3.4 2.6 6 5.5 7.5M11 5c-.8 3.8-3.4 6.8-7 8.3"/><path d="M13 21l4-9 4 9M14.4 18h5.2"/>',  // ADR-0157: languages
    pen: '<path d="M4 20l1.2-4.4L16 4.8a2 2 0 0 1 2.8 0l.4.4a2 2 0 0 1 0 2.8L8.4 18.8z"/><path d="M14 7l3 3"/><circle cx="6.5" cy="17.5" r=".6"/>',  // ADR-0153: logo & SVG (vector pen)
    laptop: '<rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M3 19h18l-2-4H5z"/><path d="M11 17h2"/>',  // ADR-0172: Mac agent
    terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M6 7h8v5H6zM6 15h.01M10 15h.01M14 15h.01M18 15h.01M7 17.5h10"/>',  // ADR-0217: Mnemo-Terminal
    wave: '<path d="M3 10v4M6.5 7v10M10 4v16M13.5 8v8M17 5.5v13M20.5 10v4"/>',  // ADR-0225: sound library
    spiel: '<path d="M7 7h10a5 5 0 0 1 4.9 6l-.8 3.6a2.4 2.4 0 0 1-4.3.8L15.5 15.5h-7l-1.3 1.9a2.4 2.4 0 0 1-4.3-.8L2.1 13A5 5 0 0 1 7 7z"/><path d="M7.5 9.5v3M6 11h3M15.5 10h.01M17.5 12h.01"/>',  // ADR-0227: games
    shell: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3.5 3L7 15M12.5 15.5H17"/>',  // ADR-0232: command line
    clock: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M5 3 2 6M19 3l3 3"/>'  // ADR-0218: timed reminders
  };

  // --- Mapping service name -> icon -------------------------------------------
  // Order matters: specific first (e.g. "3D aus Fotos" before /foto/,
  // otherwise it would get the photo icon).
  function iconFor(name) {
    var n = (name || "").toLowerCase();
    var key = /3d aus|3d-modell/.test(n) ? "cube" : /esphome|fritzing|elektronik|platine/.test(n) ? "chip" :
      /logo|svg|vektor/.test(n) ? "pen" :  // ADR-0153
      /^kreativstudio$|^creative studio$/.test(n) ? "studio" :  // ADR-0183
      /^forma cad$/.test(n) ? "forma" : /^slicer$/.test(n) ? "slicer" :  // ADR-0201
      /\bcsr\b|zertifikat|certificate/.test(n) ? "cert" :
      /werkstatt|workshop/.test(n) ? "tools" :  // ADR-0175
      /netzwerk-scan|netzscan|network scan/.test(n) ? "radar" :  // ADR-0176
      /^karte$|^map$|landkarte/.test(n) ? "karte" :  // ADR-0177  // CSR editor (ADR-0141 addendum)
      /^tonbibliothek$|^sound library$/.test(n) ? "wave" :  // ADR-0225
      /^spiele$|^games$/.test(n) ? "spiel" :  // ADR-0227
      /^erinnerungen$|^reminders$/.test(n) ? "clock" :  // ADR-0218
      /mnemo-terminal/.test(n) ? "terminal" :  // ADR-0217
      /^kommandozeile$|^command line$/.test(n) ? "shell" :  // ADR-0232
      /mac-agent|^mac$/.test(n) ? "laptop" :  // ADR-0172
      /^sprachen$|^languages$/.test(n) ? "lang" :  // ADR-0157 (exact: "Sprache" occurs in other names)
      /externes llm|externes modell|\bllm\b/.test(n) ? "chip" :
      /weckwort|mikrofon|aufnehmen/.test(n) ? "mic" : /steuern|fernbedienung/.test(n) ? "sliders" : /container|docker/.test(n) ? "stack" :
      /webui|chat-ober|^chat$/.test(n) ? "chat" : /chat-import|import/.test(n) ? "import" : /wiki/.test(n) ? "wiki" :
      /immich|foto/.test(n) ? "photo" : /navidrome|musik|music assistant|tidalcycles|strudel/.test(n) ? "music" : /jellyfin|video/.test(n) ? "video" :
      /vault|passw/.test(n) ? "vault" : /n8n|automat|workflow/.test(n) ? "flow" : /rezept|kochen|recipe|gericht/.test(n) ? "recipe" : /stimme|voice|mikrofon/.test(n) ? "stimme" : /sprint|task|job/.test(n) ? "rocket" :  // ADR-0198: Workflow-Register; ADR-0206: Rezepte; ADR-0212: eigene Stimme
      /wissenskarte|karte|wissen visual/.test(n) ? "map" : /wissen|knowledge/.test(n) ? "brain" : /backup/.test(n) ? "backup" : /icloud/.test(n) ? "cloud" : /gesundheit|health/.test(n) ? "health" : /nachtschicht/.test(n) ? "moon" :
      /coding|coder/.test(n) ? "code" : /webprojekt|website/.test(n) ? "globe" : /pi-hole|pihole|dns|sicherheit|datenschutz|privacy/.test(n) ? "shield" : /octoprint|octopi|3d-druck|drucker/.test(n) ? "printer" :
      /home assistant|homeassistant/.test(n) ? "home" : /kamera|camera|webcam/.test(n) ? "camera" : /openmediavault|\bomv\b|nas/.test(n) ? "nas" :
      /alarm|wecker|benachrichtig|mitteilung|notification|morgenbrief|briefing/.test(n) ? "bell" : null;  // ADR-0123: alarms/price alerts; ADR-0197: Morgenbriefing
    return key ? '<svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[key] + "</svg>" : null;
  }

  global.MNEMO_ICONS = ICONS;
  global.mnemoIconFor = iconFor;
})(typeof window !== "undefined" ? window : this);
