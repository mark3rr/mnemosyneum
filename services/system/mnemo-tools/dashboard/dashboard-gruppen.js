// Mnemosyneum -- dashboard: named, collapsible tile groups (ADR-0156).
//
// Loaded by index.html after the tiles are built; index.html calls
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
// asked for once.
(function () {
  "use strict";
  var T = window.mnemoT || function (de) { return de; };
  var API = "/v1/dashboard/gruppen";
  var ZU_KEY = "mnemoGruppenZu";
  // A suggestion to start from (any tile not found is simply left out).
  var VORSCHLAG = [
    { name: "KI & Chat", kacheln: ["Open WebUI", "Coding-Assistent", "Externes LLM", "Projektwerkstatt"] },
    { name: "Wissen", kacheln: ["Wissen hinzufügen", "Chat-Import", "Wissenskarte", "Wiki"] },
    { name: "Erstellen", kacheln: ["Logo & SVG", "3D aus Fotos", "Webprojekte"] },
    { name: "Medien", kacheln: ["Immich", "Jellyfin", "Navidrome", "Music Assistant", "iCloud"] },
    { name: "Zuhause", kacheln: ["Home Assistant", "Kameras", "OctoPrint", "Weckwort aufnehmen"] },
    { name: "Persönlich", kacheln: ["Gesundheit", "Karte", "Vaultwarden", "Alarme"] },
    { name: "Sicherheit & Netz", kacheln: ["Netzwerk-Scan", "Sicherheit", "CSR-Editor", "Pi-hole 1", "Pi-hole 2"] },
    { name: "System", kacheln: ["Container", "Backup", "OpenMediaVault", "Nachtschicht", "Sprint/Task starten", "n8n", "Sprachen", "Mac-Agent"] },
  ];

  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  function zuListe() { try { return JSON.parse(lsGet(ZU_KEY) || "[]"); } catch (e) { return []; } }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  // --- Styles (same HUD look as the cards in index.html) ------------------------
  var css = el("style");
  css.textContent = [
    ".gruppe{margin:0 0 12px}.gruppe>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;padding:8px 4px;",
    "font:600 .8rem/1.2 var(--mono,monospace);letter-spacing:.14em;text-transform:uppercase;color:var(--muted,#8593b8)}",
    ".gruppe>summary::-webkit-details-marker{display:none}",
    ".gruppe>summary::before{content:'';width:8px;height:8px;border-right:2px solid var(--cyan,#48e0ff);border-bottom:2px solid var(--cyan,#48e0ff);transform:rotate(-45deg);transition:transform .2s}",
    ".gruppe[open]>summary::before{transform:rotate(45deg)}",
    ".gruppe>summary .anz{margin-left:auto;font-size:.7rem;opacity:.7}",
    ".gruppe>summary:hover{color:var(--fg,#e6ecff)}",
    "#gruppen-knopf{all:unset;cursor:pointer;order:2;font:500 .72rem var(--mono,monospace);letter-spacing:.08em;color:var(--cyan,#48e0ff);padding:4px 8px;border:1px solid rgba(72,224,255,.35);border-radius:8px}",
    "#gruppen-editor{position:fixed;inset:0;z-index:2147483100;background:rgba(2,4,10,.7);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:24px 12px}",
    "#gruppen-editor .box{width:min(720px,100%);background:#0d1528;border:1px solid rgba(120,160,255,.3);border-radius:16px;padding:16px;color:#e6ecff;font:14px/1.4 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}",
    "#gruppen-editor h3{margin:0 0 6px;font-size:1.05rem}#gruppen-editor .sub{color:#8593b8;font-size:.82rem;margin:0 0 12px}",
    "#gruppen-editor input,#gruppen-editor select{padding:7px 9px;border-radius:8px;border:1px solid #2a3858;background:#0a1222;color:#e6ecff;font:inherit;min-width:0}",
    "#gruppen-editor button{padding:7px 11px;border-radius:8px;border:1px solid #2a3858;background:transparent;color:#e6ecff;font:inherit;cursor:pointer}",
    "#gruppen-editor button.haupt{background:#48e0ff;color:#04121a;border:0;font-weight:600}",
    "#gruppen-editor .zeile{display:flex;gap:6px;align-items:center;margin:6px 0}#gruppen-editor .zeile input{flex:1}",
    "#gruppen-editor .kacheln{display:grid;grid-template-columns:1fr auto;gap:6px 10px;align-items:center;margin-top:8px;max-height:46vh;overflow:auto;padding-right:4px}",
    "#gruppen-editor .knoepfe{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}#gruppen-editor .meldung{margin-top:8px;color:#fb7185;min-height:1.2em}",
  ].join("");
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
    var huelle = el("div"); huelle.id = "gruppen-editor";
    var box = el("div", "box"); huelle.appendChild(box);

    function neuZeichnen() {
      box.innerHTML = "";
      box.appendChild(el("h3", "", T("Kacheln gruppieren", "Group tiles")));
      box.appendChild(el("p", "sub", T("Gruppen anlegen und benennen, dann jeder Kachel eine Gruppe geben. Gilt für alle Geräte; auf- und zugeklappt wird pro Gerät.",
        "Create and name groups, then give every tile a group. Applies to all devices; open/closed is per device.")));
      entwurf.forEach(function (g, i) {
        var z = el("div", "zeile");
        var name = el("input"); name.value = g.name; name.maxLength = 40;
        name.addEventListener("input", function () {
          var alt = g.name; g.name = name.value;
          Array.prototype.forEach.call(box.querySelectorAll("option"), function (o) { if (o.value === alt) { o.value = g.name; o.textContent = g.name; } });
        });
        var hoch = el("button", "", "↑"); hoch.disabled = i === 0;
        hoch.onclick = function () { entwurf.splice(i - 1, 0, entwurf.splice(i, 1)[0]); neuZeichnen(); };
        var runter = el("button", "", "↓"); runter.disabled = i === entwurf.length - 1;
        runter.onclick = function () { entwurf.splice(i + 1, 0, entwurf.splice(i, 1)[0]); neuZeichnen(); };
        var auf = el("label"); var cb = el("input"); cb.type = "checkbox"; cb.checked = g.offen !== false;
        cb.onchange = function () { g.offen = cb.checked; };
        auf.appendChild(cb); auf.appendChild(document.createTextNode(" " + T("offen", "open")));
        auf.title = T("Standard: aufgeklappt", "Default: expanded");
        var weg = el("button", "", "✕"); weg.title = T("Gruppe löschen", "Delete group");
        weg.onclick = function () { entwurf.splice(i, 1); neuZeichnen(); };
        [name, auf, hoch, runter, weg].forEach(function (x) { z.appendChild(x); });
        box.appendChild(z);
      });
      var plus = el("button", "", T("+ Gruppe", "+ Group"));
      plus.onclick = function () { entwurf.push({ name: T("Neue Gruppe", "New group"), offen: true, kacheln: [] }); neuZeichnen(); };
      var vorschlag = el("button", "", T("Vorschlag übernehmen", "Use suggestion"));
      vorschlag.onclick = function () {
        if (entwurf.length && !confirm(T("Aktuelle Gruppen durch den Vorschlag ersetzen?", "Replace the current groups with the suggestion?"))) { return; }
        entwurf = VORSCHLAG.map(function (g) { return { name: g.name, offen: true, kacheln: g.kacheln.slice() }; });
        neuZeichnen();
      };
      var zk = el("div", "knoepfe"); zk.appendChild(plus); zk.appendChild(vorschlag); box.appendChild(zk);

      // Every tile with a group drop-down
      var liste = el("div", "kacheln");
      kacheln.forEach(function (k) {
        liste.appendChild(el("span", "", T(k.name, k.name_en)));
        var sel = el("select");
        var ohne = el("option", "", "– " + T("keine (Weitere)", "none (More)") + " –"); ohne.value = ""; sel.appendChild(ohne);
        var aktuell = "";
        entwurf.forEach(function (g) {
          var o = el("option", "", g.name); o.value = g.name; sel.appendChild(o);
          if ((g.kacheln || []).indexOf(k.name) >= 0) { aktuell = g.name; }
        });
        sel.value = aktuell;
        sel.onchange = function () {
          entwurf.forEach(function (g) { g.kacheln = (g.kacheln || []).filter(function (n) { return n !== k.name; }); });
          var ziel = entwurf.filter(function (g) { return g.name === sel.value; })[0];
          if (ziel) { ziel.kacheln.push(k.name); }
        };
        liste.appendChild(sel);
      });
      box.appendChild(liste);

      var meldung = el("div", "meldung");
      var speichern = el("button", "haupt", T("Speichern", "Save"));
      speichern.onclick = function () { sichern(entwurf, meldung); };
      var abbrechen = el("button", "", T("Abbrechen", "Cancel"));
      abbrechen.onclick = function () { huelle.remove(); };
      var unten = el("div", "knoepfe"); unten.appendChild(speichern); unten.appendChild(abbrechen);
      box.appendChild(unten); box.appendChild(meldung);
    }

    function sichern(daten, meldung) {
      // Tiles are assigned by group name, so two groups with one name would mix.
      var namen = daten.map(function (g) { return g.name.trim(); });
      if (namen.some(function (n, i) { return namen.indexOf(n) !== i; })) {
        meldung.textContent = T("Zwei Gruppen haben denselben Namen.", "Two groups have the same name.");
        return;
      }
      var key = lsGet("mnemoJobApiKey") || prompt(T("API-Schlüssel (Verwalter) zum Speichern:", "API key (administrator) to save:")) || "";
      fetch(API, { method: "POST", headers: { "Content-Type": "application/json", "X-Mnemo-Api-Key": key.trim() },
                   body: JSON.stringify({ gruppen: daten }) })
        .then(function (r) {
          // A stored key that is wrong or not an administrator's is forgotten,
          // so the next "Speichern" asks again instead of failing forever.
          if (r.status === 401 || r.status === 403) { try { localStorage.removeItem("mnemoJobApiKey"); } catch (e) { /* private mode */ } }
          return r.json().then(function (d) { if (!r.ok) { throw new Error((d.error && d.error.message) || ("HTTP " + r.status)); } return d; });
        })
        .then(function (d) { lsSet("mnemoJobApiKey", key.trim()); gruppen = d.gruppen; zeichnen(); huelle.remove(); })
        .catch(function (e) { meldung.textContent = e.message; });
    }

    neuZeichnen();
    huelle.addEventListener("click", function (e) { if (e.target === huelle) { huelle.remove(); } });
    document.body.appendChild(huelle);
  }

  // --- Entry point -------------------------------------------------------------
  window.mnemoGruppieren = function (liste, rasterEl) {
    kacheln = liste; grid = rasterEl;
    // The "Dienste" heading (the first .section-title is "Telemetrie").
    var modus = document.getElementById("mode-indicator"), titel = modus && modus.parentNode;
    if (titel && !document.getElementById("gruppen-knopf")) {
      var b = el("button", "", T("Gruppen bearbeiten", "Edit groups")); b.id = "gruppen-knopf"; b.type = "button";
      b.onclick = editor;
      titel.appendChild(b);
    }
    fetch(API, { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { gruppen: [] }; })
      .then(function (d) { gruppen = d.gruppen || []; zeichnen(); })
      .catch(function () { /* Job API unreachable: flat grid stays */ });
  };
})();
