// =============================================================================
// Mnemosyneum -- Gemeinsame Icon-Quelle (Linien-SVG im einheitlichen Stil)
// -----------------------------------------------------------------------------
// Wo genutzt: index.html (Dashboard-Kacheln) und steuern.html (große Knöpfe)
//             binden diese Datei ein; der Flyer (flyer.html) zeichnet dieselben
//             Pfade fest ein, die nativen Apps (iPhone/Watch) spiegeln sie.
// Warum eine Datei: EIN Design überall -- früher hatte jede Oberfläche ihre
//             eigene Kopie bzw. zeigte Emoji; neue Icons kommen jetzt nur hier
//             dazu und erscheinen überall gleich.
// Nutzung:   window.mnemoIconFor(name) -> fertiges "<svg…>…</svg>" oder null
//             (null = kein passendes Icon; die Seite nimmt dann ihr Emoji).
//             Alle Symbole: viewBox 24, nur Striche (kein fill), currentColor
//             über CSS; Zuordnung Dienstname -> Icon unten in iconFor().
// =============================================================================
(function (global) {
  "use strict";

  // --- Symbolsatz: Schlüssel -> innere SVG-Zeichnung (ohne <svg>-Hülle) -------
  var ICONS = {
    chat: '<path d="M4 5h16v10H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
    wiki: '<path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4z"/><path d="M20 4h-4a2 2 0 0 0-2 2"/><path d="M20 4v14h-6"/>',
    photo: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="m21 16-5-5-8 8"/>',
    music: '<path d="M9 18V6l11-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
    vault: '<rect x="4" y="10" width="16" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15" r="1.4"/>',
    flow: '<circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><path d="M7 6h10M6 8l5 8M18 8l-5 8"/>',
    rocket: '<path d="M12 3c3 2 5 6 5 10l-2 3H9l-2-3c0-4 2-8 5-10z"/><circle cx="12" cy="10" r="1.6"/><path d="M9 16l-2 4M15 16l2 4M12 16v5"/>',
    brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 3 3V4z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-3 3V4z"/>',
    import: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
    health: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/><path d="M5 12h3l2-3 3 6 2-3h4"/>',
    cloud: '<path d="M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 9.2 4.5 4.5 0 0 0 7 18z"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    code: '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    printer: '<path d="M7 8V3h10v5"/><rect x="3" y="8" width="18" height="9" rx="2"/><path d="M7 14h10v7H7z"/>',
    moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/><path d="M16 4v3M14.5 5.5h3"/>',
    backup: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 4v5M12 15v5M4 12h5M15 12h5"/>',
    home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    camera: '<path d="M3 7h3l2-2h8l2 2h3v12H3z"/><circle cx="12" cy="13" r="3.5"/>',
    cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',          // ADR-0119: 3D aus Fotos
    chip: '<rect x="7" y="7" width="10" height="10" rx="1.5"/><rect x="10" y="10" width="4" height="4"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',  // ADR-0121: externes LLM
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0"/><path d="M12 17.5V21M8.5 21h7"/>',
    sliders: '<path d="M4 6h8M16 6h4M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="14" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    stack: '<path d="M12 3l8 4-8 4-8-4z"/><path d="M4 12l8 4 8-4"/><path d="M4 17l8 4 8-4"/>',
    nas: '<rect x="4" y="3" width="16" height="7" rx="2"/><rect x="4" y="14" width="16" height="7" rx="2"/><path d="M8 6.5h.01M8 17.5h.01M12 6.5h4M12 17.5h4"/>',
    map: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',  // ADR-0122: Wissenskarte (Streu-/Kartenbild)
    search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',  // Recherche/Suche (Wissen-Seite)
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>'  // ADR-0123: Alarme (Glocke)
  };

  // --- Zuordnung Dienstname -> Symbol ----------------------------------------
  // Reihenfolge wichtig: Spezifisches zuerst (z. B. "3D aus Fotos" vor /foto/,
  // sonst bekäme es das Foto-Symbol).
  function iconFor(name) {
    var n = (name || "").toLowerCase();
    var key = /3d aus|3d-modell/.test(n) ? "cube" : /externes llm|externes modell|\bllm\b/.test(n) ? "chip" :
      /weckwort|mikrofon|aufnehmen/.test(n) ? "mic" : /steuern|fernbedienung/.test(n) ? "sliders" : /container|docker/.test(n) ? "stack" :
      /webui|chat-ober|^chat$/.test(n) ? "chat" : /chat-import|import/.test(n) ? "import" : /wiki/.test(n) ? "wiki" :
      /immich|foto/.test(n) ? "photo" : /navidrome|musik|music assistant/.test(n) ? "music" : /jellyfin|video/.test(n) ? "video" :
      /vault|passw/.test(n) ? "vault" : /n8n|automat/.test(n) ? "flow" : /sprint|task|job/.test(n) ? "rocket" :
      /wissenskarte|karte|wissen visual/.test(n) ? "map" : /wissen|knowledge/.test(n) ? "brain" : /backup/.test(n) ? "backup" : /icloud/.test(n) ? "cloud" : /gesundheit|health/.test(n) ? "health" : /nachtschicht/.test(n) ? "moon" :
      /coding|coder/.test(n) ? "code" : /webprojekt|website/.test(n) ? "globe" : /pi-hole|pihole|dns|sicherheit/.test(n) ? "shield" : /octoprint|octopi|3d-druck|drucker/.test(n) ? "printer" :
      /home assistant|homeassistant/.test(n) ? "home" : /kamera|camera|webcam/.test(n) ? "camera" : /openmediavault|\bomv\b|nas/.test(n) ? "nas" :
      /alarm|wecker|benachrichtig/.test(n) ? "bell" : null;  // ADR-0123: Alarme/Preiswecker
    return key ? '<svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[key] + "</svg>" : null;
  }

  global.MNEMO_ICONS = ICONS;
  global.mnemoIconFor = iconFor;
})(typeof window !== "undefined" ? window : this);
