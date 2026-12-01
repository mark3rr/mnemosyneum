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
    // Elements whose text a page script already replaced (it then used mnemoT
    // itself) are left alone -- data-de-orig holds the original German text.
    scope.querySelectorAll("[data-en]").forEach(function (el) {
      if (el.hasAttribute("data-de-orig") && el.textContent !== el.getAttribute("data-de-orig")) return;
      el.textContent = el.getAttribute("data-en");
    });
    scope.querySelectorAll("[data-en-html]").forEach(function (el) { el.innerHTML = el.getAttribute("data-en-html"); });
    ["aria-label", "title", "placeholder"].forEach(function (attr) {
      scope.querySelectorAll("[data-en-" + attr + "]").forEach(function (el) {
        el.setAttribute(attr, el.getAttribute("data-en-" + attr));
      });
    });
  }
  window.mnemoI18nApply = apply;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { apply(); });
  else apply();
})();
