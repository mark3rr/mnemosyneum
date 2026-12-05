/* =============================================================================
   Mnemosyneum-Website -- Statusseite eines Auftrags (ADR-0108)
   =============================================================================
   Solange ein Auftrag bezahlt ist bzw. bearbeitet wird, lädt sich die Seite alle
   30 Sekunden neu -- so sieht der Kunde das Ergebnis, ohne auf die Mail zu
   warten. In anderen Zuständen passiert nichts.
   ============================================================================= */
(function () {
  "use strict";
  var karte = document.querySelector(".status[data-status]");
  if (!karte) return;
  var s = karte.getAttribute("data-status");
  if (s === "bezahlt" || s === "in_arbeit") {
    setTimeout(function () { if (!document.hidden) location.reload(); }, 30000);
  }
})();
