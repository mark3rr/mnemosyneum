/* =============================================================================
   Mnemosyneum website -- admin area (ADR-0109)
   =============================================================================
   - Live preview while editing: sends the Markdown text (debounced, at most
     every 0.6 s) to admin/vorschau; the server renders with the same renderer
     as the real page, so the result is already safely escaped.
   - Tap an image to copy its Markdown snippet to the clipboard.
   - WYSIWYG editor (ADR-0145): TOAST UI (assets/vendor/toastui) replaces the
     text field once it has loaded. Still stored as plain Markdown: the editor
     writes back into the (hidden) text field on every change, so the form and
     the preview stay as they were.
   ============================================================================= */
(function () {
  "use strict";

  var form = document.querySelector("form.editor");
  // Not getElementById("inhalt"): the layout's <main> carries that id too (skip
  // link target) -- the editor once hid the whole page that way (2026-12-05).
  var feld = form ? form.querySelector("textarea[name=inhalt]") : null;
  var ziel = document.getElementById("vorschau");

  // --- WYSIWYG editor ---------------------------------------------------------
  // The editor escapes square brackets ("\[\[karte\]\]") -- but building
  // blocks are written as [[name ...]] in the Markdown. So exactly these double
  // brackets are unescaped before writing back.
  // A building block must stand alone on its line: text typed right after it
  // in the editor goes into its own paragraph (otherwise the block stops
  // working; happened in the test on 2026-12-05).
  var bausteineEntmaskieren = function (md) {
    return md.replace(/\\\[\\\[/g, "[[").replace(/\\\]\\\]/g, "]]")
      .replace(/^(\[\[[^\]\n]*\]\])[ \t]*(\S.*)$/gm, "$1\n\n$2");
  };
  var box = document.getElementById("wysiwyg");
  if (form && feld && box && window.toastui && window.toastui.Editor) {
    box.hidden = false;
    feld.hidden = true;
    var editor = new window.toastui.Editor({
      el: box, height: "560px", language: "de-DE", initialEditType: "wysiwyg", previewStyle: "tab",
      initialValue: feld.value, usageStatistics: false, autofocus: false,
      toolbarItems: [["heading", "bold", "italic", "strike"], ["hr", "quote"], ["ul", "ol"], ["table", "link"], ["code"]]
    });
    editor.on("change", function () {
      feld.value = bausteineEntmaskieren(editor.getMarkdown());
      feld.dispatchEvent(new Event("input"));       // triggers the live preview
    });
    form.addEventListener("submit", function () { feld.value = bausteineEntmaskieren(editor.getMarkdown()); });
  }

  // --- Live preview -----------------------------------------------------------
  if (form && feld && ziel) {
    var timer = null, laufend = false, nochmal = false;
    var aktualisieren = function () {
      if (laufend) { nochmal = true; return; }
      laufend = true;
      fetch(form.getAttribute("data-vorschau"), {
        method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store", credentials: "same-origin",
        body: JSON.stringify({ csrf: form.getAttribute("data-csrf"), inhalt: feld.value })
      }).then(function (r) { return r.json(); })
        .then(function (j) { ziel.innerHTML = j.html || ""; })      // escaped on the server (Markdown renderer)
        .catch(function () { ziel.textContent = "Vorschau nicht verfügbar."; })
        .then(function () { laufend = false; if (nochmal) { nochmal = false; aktualisieren(); } });
    };
    feld.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(aktualisieren, 600); });
    aktualisieren();
  }

  // --- Schnipsel kopieren ----------------------------------------------------
  document.querySelectorAll(".kopieren").forEach(function (el) {
    var kopieren = function () {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(el.textContent).then(function () {
          var alt = el.textContent; el.textContent = "kopiert ✓";
          setTimeout(function () { el.textContent = alt; }, 1200);
        });
      }
    };
    el.addEventListener("click", kopieren);
    el.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); kopieren(); } });
  });
})();
