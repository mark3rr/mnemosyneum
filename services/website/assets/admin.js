/* =============================================================================
   Mnemosyneum-Website -- Admin-Bereich (ADR-0109)
   =============================================================================
   - Live-Vorschau beim Bearbeiten: schickt den Markdown-Text (verzögert, max.
     alle 0,6 s) an admin/vorschau; der Server rendert mit demselben Renderer
     wie die echte Seite, das Ergebnis ist also bereits sicher escaped.
   - Markdown-Schnipsel von Bildern per Antippen in die Zwischenablage.
   - WYSIWYG-Editor (ADR-0145): TOAST UI (assets/vendor/toastui) ersetzt das
     Textfeld, wenn er geladen ist. Gespeichert wird weiter reines Markdown:
     Der Editor schreibt bei jeder Änderung zurück ins (versteckte) Textfeld,
     das Formular und die Vorschau bleiben unverändert.
   ============================================================================= */
(function () {
  "use strict";

  var form = document.querySelector("form.editor");
  // Not getElementById("inhalt"): the layout's <main> carries that id too (skip
  // link target) -- the editor once hid the whole page that way (2026-12-05).
  var feld = form ? form.querySelector("textarea[name=inhalt]") : null;
  var ziel = document.getElementById("vorschau");

  // --- WYSIWYG-Editor ---------------------------------------------------------
  // Der Editor maskiert eckige Klammern im Text ("\[\[karte\]\]") -- Bausteine
  // stehen aber als [[name ...]] im Markdown. Darum vor dem Zurückschreiben die
  // Maskierung genau dieser Doppelklammern wieder entfernen.
  // Ein Baustein muss allein in seiner Zeile stehen: Text, der im Editor direkt
  // dahinter getippt wurde, kommt in einen eigenen Absatz (sonst wirkt der
  // Baustein nicht mehr, im Test 2026-12-05 passiert).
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
      feld.dispatchEvent(new Event("input"));       // löst die Live-Vorschau aus
    });
    form.addEventListener("submit", function () { feld.value = bausteineEntmaskieren(editor.getMarkdown()); });
  }

  // --- Live-Vorschau ---------------------------------------------------------
  if (form && feld && ziel) {
    var timer = null, laufend = false, nochmal = false;
    var aktualisieren = function () {
      if (laufend) { nochmal = true; return; }
      laufend = true;
      fetch(form.getAttribute("data-vorschau"), {
        method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store", credentials: "same-origin",
        body: JSON.stringify({ csrf: form.getAttribute("data-csrf"), inhalt: feld.value })
      }).then(function (r) { return r.json(); })
        .then(function (j) { ziel.innerHTML = j.html || ""; })      // serverseitig escaped (Markdown-Renderer)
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
