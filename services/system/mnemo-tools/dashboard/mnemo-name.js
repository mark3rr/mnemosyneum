// =============================================================================
// Mnemosyneum -- the freely chosen name of this installation (ADR-0226)
// -----------------------------------------------------------------------------
// Loaded by mnemo-i18n.js on every page (pages without it load this file directly).
// The markup says "Mnemosyneum" everywhere; if another name was chosen, this script
// puts it in its place, also in what a page writes later, and adds "basiert auf
// Mnemosyneum" with a link to the project. With the original name it does nothing.
// The name comes from GET /v1/name and is remembered, so it does not flicker on the
// next page. Left alone: code, input fields, paths and everything in [data-name-fest].
// Server side: scripts/mnemo_name.py.
// =============================================================================
(function () {
  "use strict";
  if (window.mnemoName) { return; }
  var ORIGINAL = "Mnemosyneum", MERK = "mnemoName", WORT = /(^|[^\w\/.-])Mnemosyneum(s?)(?![\w\/])/g;
  var FEST = "[data-name-fest],script,style,code,pre,textarea,input,noscript";
  var angaben = { name: ORIGINAL, eigener: false, projekt: "https://github.com/Mark3rr/mnemosyneum" };
  try { angaben = JSON.parse(localStorage.getItem(MERK)) || angaben; } catch (e) { /* storage blocked */ }

  function neu(text) {
    var n = angaben.name;
    return text.replace(WORT, function (_, davor, s) { return davor + n + (s ? (/[sßxz]$/.test(n) ? "’" : "s") : ""); });
  }
  function knoten(k) {
    if (k.nodeType === 3) {
      if (k.data.indexOf(ORIGINAL) >= 0 && k.parentElement && !k.parentElement.closest(FEST)) { var t = neu(k.data); if (t !== k.data) { k.data = t; } }
      return;
    }
    if (k.nodeType !== 1 || k.closest(FEST)) { return; }
    [k].concat(Array.prototype.slice.call(k.querySelectorAll("[title],[aria-label],[alt]"))).forEach(function (e) {
      ["title", "aria-label", "alt"].forEach(function (a) { var w = e.getAttribute(a); if (w && w.indexOf(ORIGINAL) >= 0) { e.setAttribute(a, neu(w)); } });
    });
    var lauf = document.createTreeWalker(k, NodeFilter.SHOW_TEXT), liste = [];
    while (lauf.nextNode()) { liste.push(lauf.currentNode); }
    liste.forEach(knoten);
  }

  // "basiert auf Mnemosyneum": below the name on the start page and the sign-in page, elsewhere
  // at the end of the menu "Mehr" (app-nav.js asks window.mnemoName).
  function herkunft() {
    var a = document.createElement("a"), en = window.mnemoLang === "en" || (!window.mnemoLang && !/^de\b/i.test(navigator.language || ""));
    a.href = angaben.projekt; a.target = "_blank"; a.rel = "noopener noreferrer"; a.setAttribute("data-name-fest", "");
    a.textContent = (en ? "based on " : "basiert auf ") + ORIGINAL;
    return a;
  }
  function anwenden() {
    if (!angaben.eigener) { return; }
    document.title = neu(document.title);
    knoten(document.body);
    var meta = document.querySelector('meta[name="apple-mobile-web-app-title"]'), link = document.querySelector('link[rel="manifest"]');
    if (meta) { meta.content = angaben.name; }
    if (link) { link.href = "/v1/name/manifest.webmanifest"; }
    var platz = document.querySelector("[data-name-herkunft]");
    if (platz && !platz.firstChild) { platz.appendChild(herkunft()); }
    new MutationObserver(function (liste) {
      liste.forEach(function (m) { if (m.type === "characterData") { knoten(m.target); } else { Array.prototype.forEach.call(m.addedNodes, knoten); } });
    }).observe(document.body, { childList: true, characterData: true, subtree: true });
    var titel = document.querySelector("title");
    if (titel) { new MutationObserver(function () { var t = neu(document.title); if (t !== document.title) { document.title = t; } }).observe(titel, { childList: true }); }
  }

  window.mnemoName = {
    angaben: function () { return angaben; }, herkunft: herkunft,
    /** Change it (administrator key); resolves when it is saved. */
    setzen: function (name, schluessel) {
      return fetch("/v1/name", { method: "POST", headers: { "Content-Type": "application/json", "X-Mnemo-Api-Key": schluessel || "" }, body: JSON.stringify({ name: name }) })
        .then(function (r) { return r.json().then(function (d) { if (!r.ok) { throw new Error((d.error && d.error.message) || "HTTP " + r.status); } merken(d); return d; }); });
    }
  };
  function merken(d) { try { localStorage.setItem(MERK, JSON.stringify(d)); } catch (e) { /* storage blocked */ } }

  if (document.body) { anwenden(); } else { document.addEventListener("DOMContentLoaded", anwenden); }
  fetch("/v1/name", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    if (!d || !d.name || d.name === angaben.name) { return; }
    var vorher = angaben.eigener; merken(d);
    // Texts that were already replaced no longer say "Mnemosyneum": only a fresh page is right again.
    if (vorher) { location.reload(); } else { angaben = d; if (document.body) { anwenden(); } }
  }).catch(function () { /* offline: the remembered name stays */ });
})();
