// =============================================================================
// Mnemosyneum -- language switch German/English for the dashboard UIs (ADR-0136)
// -----------------------------------------------------------------------------
// Used by:  index.html (dashboard) and further dashboard pages; app-nav.js reads
//           the same setting so the tab bar matches.
// How:      German stays the source text in the markup and code. English is
//           added next to it:
//             - static markup: data-en="English text" (textContent),
//               data-en-html="..." (trusted markup), data-en-aria-label,
//               data-en-title, data-en-placeholder
//             - scripts: mnemoT("Deutsch", "English")
//           Language choice: stored choice (localStorage "mnemoLang"), else the
//           browser language (German -> de, everything else -> en).
// Why this way: no build step and no translation files to keep in sync --
//           both languages sit side by side where the text is used (AGENTS.md
//           "Alles zweisprachig"). Pages without English attributes simply stay
//           German, so the switch can be rolled out page by page.
// =============================================================================
(function () {
  "use strict";
  var KEY = "mnemoLang";

  // --- Language detection -----------------------------------------------------
  function detect() {
    try {
      var saved = localStorage.getItem(KEY);
      if (saved === "de" || saved === "en") return saved;
    } catch (e) { /* storage blocked (private window): fall back to the browser */ }
    return /^de\b/i.test(navigator.language || "") ? "de" : "en";
  }
  var lang = detect();

  // --- Public helpers ---------------------------------------------------------
  window.mnemoLang = lang;
  window.mnemoT = function (de, en) { return lang === "en" && en != null ? en : de; };
  window.mnemoSetLang = function (l) {
    try { localStorage.setItem(KEY, l); } catch (e) { /* choice then only lasts for this page view */ }
    location.reload();
  };

  // --- Apply data-en* attributes to static markup -----------------------------
  function apply(root) {
    document.documentElement.lang = lang;
    if (lang !== "en") return;
    var scope = root || document;
    // Pitfall: never put data-en on an element a page script fills while loading
    // (e.g. a button label that depends on a tab) -- this would overwrite it.
    // Such texts use mnemoT() in the script instead.
    scope.querySelectorAll("[data-en]").forEach(function (el) { el.textContent = el.getAttribute("data-en"); });
    scope.querySelectorAll("[data-en-html]").forEach(function (el) { el.innerHTML = el.getAttribute("data-en-html"); });
    ["aria-label", "title", "placeholder"].forEach(function (attr) {
      scope.querySelectorAll("[data-en-" + attr + "]").forEach(function (el) {
        el.setAttribute(attr, el.getAttribute("data-en-" + attr));
      });
    });
  }
  window.mnemoI18nApply = apply;

  // --- Tell the server the language (ADR-0149) ---------------------------------
  // Texts the server creates (error messages, status, hints) follow the same
  // choice: every same-origin fetch carries "X-Mnemo-Lang". Wrapping fetch once
  // here reaches all pages without touching each of their API helpers.
  if (window.fetch && !window.fetch.mnemoLang) {
    var urspruenglich = window.fetch;
    var mitSprache = function (input, init) {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      var gleicheHerkunft = url.charAt(0) === "/" || url.indexOf(location.origin) === 0;
      if (gleicheHerkunft) {
        init = init || {};
        var h = new Headers(init.headers || (typeof input !== "string" && input.headers) || {});
        if (!h.has("X-Mnemo-Lang")) { h.set("X-Mnemo-Lang", lang); }
        init.headers = h;
      }
      return urspruenglich.call(this, input, init);
    };
    mitSprache.mnemoLang = true;
    window.fetch = mitSprache;
  }
  // Uploads with progress use XMLHttpRequest (backup, import, health pages): same header there.
  if (window.XMLHttpRequest && !XMLHttpRequest.prototype.mnemoLang) {
    var oeffnen = XMLHttpRequest.prototype.open, senden = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (method, url) {
      this.mnemoGleicheHerkunft = String(url).charAt(0) === "/" || String(url).indexOf(location.origin) === 0;
      return oeffnen.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function () {
      if (this.mnemoGleicheHerkunft) { try { this.setRequestHeader("X-Mnemo-Lang", lang); } catch (e) { /* already sent */ } }
      return senden.apply(this, arguments);
    };
    XMLHttpRequest.prototype.mnemoLang = true;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { apply(); });
  else apply();

  // --- The freely chosen name of the installation (ADR-0226) --------------------
  // After apply() above: it also has to reach the English texts.
  var name = document.createElement("script");
  name.src = "/mnemo-name.js";
  document.head.appendChild(name);
})();
