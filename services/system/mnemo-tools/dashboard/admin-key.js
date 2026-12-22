/* admin-key.js -- merkt sich den Verwalter-Schlüssel pro Gerät.
 * -----------------------------------------------------------------------------
 * Die Admin-Seiten (studio, morgenbriefing, workflow, wissenskarte, webprojekte,
 * app) haben ein Passwortfeld id="apiKey" fuer den Job-API-Verwalter-Schluessel.
 * Bisher musste man ihn bei jedem Besuch neu eintippen. Dieser Helfer fuellt das
 * Feld aus dem localStorage vor und speichert jede Eingabe dort.
 *
 * Nur eine Bequemlichkeit auf dem EIGENEN Geraet: localStorage ist pro Origin und
 * bleibt im Browser -- der Schluessel geht nirgends hin. Alle Admin-Seiten teilen
 * denselben Origin (Dashboard), also reicht einmal Eingeben fuer alle. Lesen und
 * Schreiben in try/catch (Privatmodus/gesperrter Speicher darf nicht stoeren).
 * Eingebunden per <script src="/admin-key.js" defer></script>.
 */
(function () {
  "use strict";
  var SCHLUESSEL = "mnemo-admin-key";

  function init() {
    var feld = document.getElementById("apiKey");
    if (!feld) return;
    // Vorfuellen, aber einen bereits gesetzten Wert nicht ueberschreiben.
    try {
      var gespeichert = localStorage.getItem(SCHLUESSEL);
      if (gespeichert && !feld.value) feld.value = gespeichert;
    } catch (e) { /* localStorage nicht verfuegbar -- dann eben ohne Merken */ }
    // Bei Aenderung (Feld verlassen) speichern.
    feld.addEventListener("change", function () {
      try {
        var v = feld.value.trim();
        if (v) localStorage.setItem(SCHLUESSEL, v);
      } catch (e) { /* ignorieren */ }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
