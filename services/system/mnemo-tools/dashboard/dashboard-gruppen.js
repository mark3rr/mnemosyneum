// Mnemosyneum -- dashboard: named, collapsible tile groups (ADR-0156).
//
// Loaded by index.html. Once the tiles are built, index.html calls
// mnemoGruppieren(kacheln, grid) with kacheln = [{ name, name_en, el }] (German
// tile name = stable key, name_en = label in English, el = the <a class="card">).
//
// Groups come from the Job API (GET /v1/dashboard/gruppen, no key; stored
// centrally in config/mnemo/dashboard-gruppen.json by
// scripts/jobs/dashboard_gruppen.py), so every device shows the same groups.
// Without groups the dashboard stays the flat grid it always was.
// Open/closed is remembered per device (localStorage "mnemoGruppenZu").
//
// Editing ("Gruppen bearbeiten"): add, rename, reorder, delete groups and give
// every tile a group from a drop-down -- deliberately no drag and drop, which
// is fiddly on a phone. Saving needs the administrator key; it is taken from
// the Job API pages (same origin = same localStorage "mnemoJobApiKey") or
// asked for once. Draft assignments belong to the group objects, so renaming
// a group never reassigns tiles. Only the original API fields are persisted.
(function () {
  "use strict";
  var T = window.mnemoT || function (de) { return de; };
  var API = "/v1/dashboard/gruppen";
  var ZU_KEY = "mnemoGruppenZu";
  // A suggestion to start from (any tile not found is simply left out).
  var VORSCHLAG = [
    { name: "KI & Chat", kacheln: ["Open WebUI", "Coding-Assistent", "Externes LLM", "Projektwerkstatt"] },
    { name: "Wissen", kacheln: ["Wissen hinzufügen", "Chat-Import", "Wissenskarte", "Wiki", "Rezepte"] },
    // ADR-0201: keep the two steps together without overwriting custom groups.
    { name: "Erstellen", kacheln: ["Kreativstudio", "Tonbibliothek", "Logo & SVG", "3D aus Fotos", "Forma CAD", "Slicer", "Fritzing", "TidalCycles", "Webprojekte"] },
    { name: "Medien", kacheln: ["Immich", "Jellyfin", "Navidrome", "Music Assistant", "Spiele", "iCloud"] },
    { name: "Zuhause", kacheln: ["Home Assistant", "Kameras", "OctoPrint", "Weckwort aufnehmen"] },
    { name: "Persönlich", kacheln: ["Gesundheit", "Karte", "Vaultwarden", "Erinnerungen", "Mitteilungen", "Alarme", "Morgenbriefing"] },
    { name: "Sicherheit & Netz", kacheln: ["Datenschutz", "Netzwerk-Scan", "Sicherheit", "Mnemo-Terminal", "CSR-Editor", "Pi-hole 1", "Pi-hole 2"] },
    { name: "System", kacheln: ["Container", "Kommandozeile", "Backup", "OpenMediaVault", "Nachtschicht", "Workflows", "Sprint/Task starten", "n8n", "Sprachen", "Mac-Agent"] },
  ];

  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  function zuListe() { try { return JSON.parse(lsGet(ZU_KEY) || "[]"); } catch (e) { return []; } }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  // Both reads and saves return the canonical group list. A missing reply
  // must never look like an empty list that is safe to overwrite.
  async function requestGroups(options) {
    var controller = new AbortController();
    var timeout = setTimeout(function () { controller.abort(); }, 12000);
    try {
      options.signal = controller.signal;
      var response = await fetch(API, options);
      if (options.method === "POST" && (response.status === 401 || response.status === 403)) {
        // Ask again on the next save, even if an old key was stored.
        try { localStorage.removeItem("mnemoJobApiKey"); } catch (e) { /* private mode */ }
      }
      var data = await response.json();
      if (!response.ok) throw new Error((data.error && data.error.message) || ("HTTP " + response.status));
      if (!Array.isArray(data.gruppen)) throw new Error(T("Ungültige Gruppenliste.", "Invalid group list."));
      return data.gruppen;
    } finally {
      clearTimeout(timeout);
    }
  }

  // Match the studio controls. Only this dashboard loads the group editor,
  // so its dialog and summaries can share the page's palette directly.
  var css = el("style");
  css.textContent = `
    .gruppe { margin-bottom:14px }
    .gruppe>summary {
      list-style:none; cursor:pointer; display:flex; align-items:center; gap:11px;
      min-height:46px; padding:7px 5px; font:600 1rem/1.35 var(--sans); overflow-wrap:anywhere;
    }
    .gruppe>summary::-webkit-details-marker { display:none }
    .gruppe>summary::before {
      content:""; flex:none; width:7px; height:7px; border:solid var(--cyan); border-width:0 2px 2px 0;
      transform:rotate(-45deg); transition:transform .16s;
    }
    .gruppe[open]>summary::before { transform:rotate(45deg) }
    .gruppe>summary .anz { color:var(--muted); font:.76rem var(--mono); background:var(--panel); padding:3px 8px; border-radius:12px }
    .gruppe>summary:hover { color:var(--cyan) }
    #gruppen-knopf,#gruppen-editor button {
      cursor:pointer; font:600 .85rem/1.4 var(--sans); padding:9px 13px; min-height:44px;
      border:1px solid var(--line2); border-radius:10px; background:var(--field); color:var(--fg);
    }
    #gruppen-knopf { order:2; color:var(--cyan) }
    #gruppen-knopf:hover,#gruppen-editor button:hover { border-color:#4d708e }
    #gruppen-knopf:disabled,#gruppen-editor button:disabled { opacity:.55; cursor:default }
    #gruppen-editor {
      width:min(720px,100% - 24px); max-width:none; max-height:calc(100% - 32px); padding:0;
      overflow:auto; overscroll-behavior:contain; background:var(--surface); border:1px solid var(--line2);
      border-radius:18px; color:var(--fg); font:14px/1.5 var(--sans);
    }
    #gruppen-editor::backdrop { background:#02050dd9 }
    #gruppen-editor .box { min-width:0; margin:0; padding:clamp(14px,3vw,24px); border:0 }
    #gruppen-editor h3 { margin:0 0 6px; font-size:1.28rem; letter-spacing:-.03em }
    #gruppen-editor .sub { color:var(--muted); font-size:.88rem; margin:0 0 16px }
    #gruppen-editor input:not([type=checkbox]),#gruppen-editor select {
      padding:8px 10px; border-radius:10px; border:1px solid var(--line2); background:var(--field);
      color:var(--fg); font:inherit; min-width:0; min-height:44px;
    }
    #gruppen-editor input[type=checkbox] { accent-color:var(--cyan); width:17px; height:17px; margin:0 5px; vertical-align:middle }
    #gruppen-editor button.haupt { background:var(--cyan); color:#052034; border-color:transparent }
    #gruppen-editor button.haupt:hover { background:#a1efff }
    #gruppen-editor .zeile { display:flex; gap:6px; align-items:center; margin:8px 0 }
    #gruppen-editor .zeile>input { flex:1 }
    #gruppen-editor .zeile button { min-width:44px; padding:8px; font-size:1rem }
    #gruppen-editor .kacheln {
      display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px 10px; align-items:center;
      margin-top:14px; max-height:46vh; overflow:auto; overscroll-behavior:contain; padding:6px;
    }
    #gruppen-editor .kacheln label { overflow-wrap:anywhere }
    #gruppen-editor .knoepfe { display:flex; gap:8px; flex-wrap:wrap; margin-top:16px }
    #gruppen-editor .meldung { margin-top:8px; color:var(--crit); min-height:1.2em; overflow-wrap:anywhere }
    #gruppen-editor input[aria-invalid=true]:not([type=checkbox]) { border-color:var(--crit) }
    #gruppen-editor .meldung:empty { display:none }
    @media (max-width:520px) {
      #gruppen-editor .zeile { flex-wrap:wrap; margin-bottom:14px }
      #gruppen-editor .zeile>input { flex-basis:100% }
      #gruppen-editor .zeile label { margin-right:auto }
      #gruppen-editor input:not([type=checkbox]),#gruppen-editor select { font-size:16px }
      #gruppen-editor .knoepfe button { flex:auto }
    }
  `;
  document.head.appendChild(css);

  // --- Rendering -------------------------------------------------------------
  var kacheln = [], grid = null, gruppen = [];

  function zeichnen() {
    var nachName = {};
    kacheln.forEach(function (k) { nachName[k.name] = k; });
    // Remove earlier group sections, put all cards back in the original order.
    Array.prototype.forEach.call(document.querySelectorAll(".gruppe"), function (g) { g.remove(); });
    kacheln.forEach(function (k) { grid.appendChild(k.el); });
    grid.hidden = false;
    if (!gruppen.length) { return; }   // no groups: flat grid as always

    var zu = zuListe(), vergeben = {};
    var anker = grid;
    gruppen.forEach(function (g) {
      var drin = (g.kacheln || []).filter(function (n) { return nachName[n]; });
      if (!drin.length) { return; }
      drin.forEach(function (n) { vergeben[n] = true; });
      anker = abschnitt(g.name, drin.map(function (n) { return nachName[n].el; }), g.offen !== false, zu, anker);
    });
    var rest = kacheln.filter(function (k) { return !vergeben[k.name]; });
    if (rest.length) { anker = abschnitt(T("Weitere", "More"), rest.map(function (k) { return k.el; }), true, zu, anker); }
    grid.hidden = true;   // all cards now live in the group grids
  }

  // One collapsible section, inserted after `nach`; returns it (next anchor).
  function abschnitt(name, elemente, standardOffen, zu, nach) {
    var d = el("details", "gruppe");
    var schluessel = "g:" + name;
    d.open = zu.indexOf(schluessel) >= 0 ? false : (zu.indexOf("o:" + name) >= 0 ? true : standardOffen);
    var s = el("summary");
    s.appendChild(el("span", "", name));
    s.appendChild(el("span", "anz", String(elemente.length)));
    d.appendChild(s);
    var g = el("div", "grid");
    elemente.forEach(function (e) { g.appendChild(e); });
    d.appendChild(g);
    d.addEventListener("toggle", function () {   // remember per device
      var l = zuListe().filter(function (x) { return x !== schluessel && x !== "o:" + name; });
      l.push(d.open ? "o:" + name : schluessel);
      lsSet(ZU_KEY, JSON.stringify(l));
    });
    nach.parentNode.insertBefore(d, nach.nextSibling);
    return d;
  }

  // --- Editor ----------------------------------------------------------------
  function editor() {
    var entwurf = JSON.parse(JSON.stringify(gruppen));
    // Let the browser handle modal focus, Escape and the inert background.
    var huelle = el("dialog"); huelle.id = "gruppen-editor";
    huelle.setAttribute("aria-labelledby", "group-editor-title");
    var box = el("fieldset", "box"); huelle.appendChild(box);

    function neuZeichnen(focusIndex) {
      box.innerHTML = "";
      var heading = el("h3", "", T("Kacheln gruppieren", "Group tiles"));
      heading.id = "group-editor-title"; box.appendChild(heading);
      box.appendChild(el("p", "sub", T("Gruppen anlegen und benennen, dann jeder Kachel eine Gruppe geben. Gilt für alle Geräte; auf- und zugeklappt wird pro Gerät.",
        "Create and name groups, then give every tile a group. Applies to all devices; open/closed is per device.")));
      var nameFields = [], selectors = [];
      var meldung = el("div", "meldung");
      meldung.id = "group-editor-error";
      meldung.setAttribute("role", "alert");
      entwurf.forEach(function (g, i) {
        var z = el("div", "zeile");
        var position = String(i + 1);
        var name = el("input"); name.value = g.name; name.maxLength = 40;
        name.setAttribute("aria-label", T("Name der Gruppe ", "Group name ") + position);
        nameFields.push(name);
        name.addEventListener("input", function () {
          g.name = name.value;
          // Changing either of two duplicate names may resolve the error.
          nameFields.forEach(function (field) { field.removeAttribute("aria-invalid"); field.removeAttribute("aria-describedby"); });
          meldung.textContent = "";
          // Option zero is always "More". Only update the matching row's
          // label, even while two names are identical or one is empty.
          selectors.forEach(function (sel) { sel.options[i + 1].textContent = g.name; });
        });
        var hoch = el("button", "", "↑"); hoch.disabled = i === 0;
        hoch.setAttribute("aria-label", T("Gruppe " + position + " nach oben", "Move group " + position + " up"));
        hoch.onclick = function () { entwurf.splice(i - 1, 0, entwurf.splice(i, 1)[0]); neuZeichnen(i - 1); };
        var runter = el("button", "", "↓"); runter.disabled = i === entwurf.length - 1;
        runter.setAttribute("aria-label", T("Gruppe " + position + " nach unten", "Move group " + position + " down"));
        runter.onclick = function () { entwurf.splice(i + 1, 0, entwurf.splice(i, 1)[0]); neuZeichnen(i + 1); };
        var auf = el("label"); var cb = el("input"); cb.type = "checkbox"; cb.checked = g.offen !== false;
        cb.setAttribute("aria-label", T("Gruppe " + position + " standardmäßig offen", "Group " + position + " open by default"));
        cb.onchange = function () { g.offen = cb.checked; };
        auf.appendChild(cb); auf.appendChild(document.createTextNode(" " + T("offen", "open")));
        auf.title = T("Standard: aufgeklappt", "Default: expanded");
        var weg = el("button", "", "✕"); weg.title = T("Gruppe löschen", "Delete group");
        weg.setAttribute("aria-label", T("Gruppe " + position + " löschen", "Delete group " + position));
        weg.onclick = function () { entwurf.splice(i, 1); neuZeichnen(Math.min(i, entwurf.length - 1)); };
        [name, auf, hoch, runter, weg].forEach(function (x) { z.appendChild(x); });
        box.appendChild(z);
      });
      var plus = el("button", "", T("+ Gruppe", "+ Group"));
      plus.disabled = entwurf.length >= 30; // MAX_GRUPPEN in dashboard_gruppen.py
      plus.onclick = function () { entwurf.push({ name: T("Neue Gruppe", "New group"), offen: true, kacheln: [] }); neuZeichnen(entwurf.length - 1); };
      var vorschlag = el("button", "", T("Vorschlag übernehmen", "Use suggestion"));
      vorschlag.onclick = function () {
        if (entwurf.length && !confirm(T("Aktuelle Gruppen durch den Vorschlag ersetzen?", "Replace the current groups with the suggestion?"))) { return; }
        entwurf = VORSCHLAG.map(function (g) { return { name: g.name, offen: true, kacheln: g.kacheln.slice() }; });
        neuZeichnen(0);
      };
      var zk = el("div", "knoepfe"); zk.appendChild(plus); zk.appendChild(vorschlag); box.appendChild(zk);

      // Rebuild option indices after each reorder or removal. Membership
      // lives in g.kacheln and never depends on the text of an option.
      var liste = el("div", "kacheln");
      kacheln.forEach(function (k, tileIndex) {
        var sel = el("select");
        sel.id = "group-tile-" + tileIndex;
        var label = el("label", "", T(k.name, k.name_en));
        label.htmlFor = sel.id; liste.appendChild(label);
        selectors.push(sel);
        var ohne = el("option", "", "– " + T("keine (Weitere)", "none (More)") + " –"); ohne.value = ""; sel.appendChild(ohne);
        entwurf.forEach(function (g, i) {
          var o = el("option", "", g.name); o.value = String(i); sel.appendChild(o);
          if ((g.kacheln || []).indexOf(k.name) >= 0) { o.selected = true; }
        });
        sel.onchange = function () {
          entwurf.forEach(function (g) { g.kacheln = (g.kacheln || []).filter(function (n) { return n !== k.name; }); });
          var ziel = entwurf[sel.selectedIndex - 1];
          if (ziel) { ziel.kacheln.push(k.name); }
        };
        liste.appendChild(sel);
      });
      box.appendChild(liste);

      var speichern = el("button", "haupt", T("Speichern", "Save"));
      speichern.onclick = function () { sichern(nameFields, meldung, speichern); };
      var abbrechen = el("button", "", T("Abbrechen", "Cancel"));
      abbrechen.onclick = function () { huelle.close(); };
      var unten = el("div", "knoepfe"); unten.appendChild(speichern); unten.appendChild(abbrechen);
      box.appendChild(unten); box.appendChild(meldung);
      if (focusIndex != null) {
        var target = nameFields[focusIndex] || plus;
        target.focus();
        if (target !== plus) target.select();
      }
    }

    async function sichern(nameFields, meldung, saveButton) {
      // The API collapses whitespace. Validate the same names that devices
      // will use to remember which groups are open (ADR-0156).
      var names = entwurf.map(function (g) { return g.name.trim().replace(/\s+/g, " "); });
      for (var i = 0; i < names.length; i++) {
        if (!names[i] || names.indexOf(names[i]) !== i) {
          var field = nameFields[i];
          field.parentNode.after(meldung);
          field.setAttribute("aria-invalid", "true");
          field.setAttribute("aria-describedby", meldung.id);
          meldung.textContent = !names[i] ? T("Gib der Gruppe einen Namen.", "Enter a group name.") :
            T("Dieser Name ist schon vergeben. Wähle einen anderen.", "This group name is already in use. Choose another.");
          field.focus();
          return;
        }
      }
      meldung.textContent = "";
      box.appendChild(meldung);
      var key = (lsGet("mnemoJobApiKey") || "").trim();
      if (!key) key = (prompt(T("API-Schlüssel (Verwalter) zum Speichern:", "API key (administrator) to save:")) || "").trim();
      if (!key) return;
      box.disabled = true; // Keep the pending snapshot in sync with what the user sees.
      saveButton.textContent = T("Speichere …", "Saving …");
      try {
        gruppen = await requestGroups({ method: "POST", headers: { "Content-Type": "application/json", "X-Mnemo-Api-Key": key },
                                        body: JSON.stringify({ gruppen: entwurf }) });
        lsSet("mnemoJobApiKey", key);
        zeichnen();
        huelle.close();
      } catch (e) {
        box.disabled = false;
        saveButton.textContent = T("Speichern", "Save");
        // A dropped connection may have lost just the reply. Never resubmit automatically.
        meldung.textContent = ["AbortError", "TypeError", "SyntaxError"].indexOf(e.name) >= 0 ?
          T("Keine gültige Antwort. Prüfe, ob die Gruppen gespeichert wurden.",
            "No valid response. Check whether the groups were saved.") : e.message;
        saveButton.focus();
      }
    }

    neuZeichnen();
    huelle.addEventListener("click", function (e) { if (e.target === huelle && !box.disabled) huelle.close(); });
    huelle.addEventListener("cancel", function (e) { if (box.disabled) e.preventDefault(); });
    huelle.addEventListener("close", function () {
      huelle.remove();
      document.getElementById("gruppen-knopf").focus();
    });
    document.body.appendChild(huelle);
    huelle.showModal();
  }

  // --- Entry point -------------------------------------------------------------
  window.mnemoGruppieren = function (liste, rasterEl) {
    kacheln = liste; grid = rasterEl;
    // The "Dienste" heading (the first .section-title is "Telemetrie").
    var modus = document.getElementById("mode-indicator"), titel = modus && modus.parentNode;
    var b = document.getElementById("gruppen-knopf");
    if (titel && !b) {
      b = el("button"); b.id = "gruppen-knopf"; b.type = "button";
      titel.appendChild(b);
    }
    // Keep the flat grid usable if the API is down. Opening an empty draft
    // before the real groups arrive could replace every existing assignment.
    async function loadGroups() {
      if (b) { b.disabled = true; b.textContent = T("Lade Gruppen …", "Loading groups …"); }
      try {
        gruppen = await requestGroups({ cache: "no-store" });
        zeichnen();
        if (b) { b.textContent = T("Gruppen bearbeiten", "Edit groups"); b.onclick = editor; }
      } catch (e) {
        if (b) { b.textContent = T("Gruppen neu laden", "Reload groups"); b.onclick = loadGroups; }
      } finally {
        if (b) b.disabled = false;
      }
    }
    loadGroups();
  };
})();
