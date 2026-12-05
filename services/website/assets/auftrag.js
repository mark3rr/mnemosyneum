/* =============================================================================
   Mnemosyneum website -- order form of the test service (ADR-0108)
   =============================================================================
   Loaded on pages with the building block [[auftrag ...]].
   - Determine the selected file's length locally in the browser (audio element with
     object URL -- the file does NOT leave the device for this) and enter it in the field
     "Länge in Minuten". The server recalculates while transcribing.
   - Show the price live (values are data attributes on the form, source
     is config/config.php -- no second price list in the script).
   - Report files that are too large immediately, instead of uploading them first.
   ============================================================================= */
(function () {
  "use strict";
  var form = document.querySelector("form.auftrag");
  var datei = document.getElementById("datei");
  var minuten = document.getElementById("minuten");
  var ausgabe = document.getElementById("preis");
  var hinweis = document.getElementById("dauer-hinweis");
  if (!form || !datei || !minuten || !ausgabe) return;   // knowledge collection: fixed price, nothing to do

  var proMinute = parseInt(form.getAttribute("data-preis-minute"), 10) || 0;
  var minimum = parseInt(form.getAttribute("data-preis-minimum"), 10) || 0;
  var maxMb = parseInt(form.getAttribute("data-max-mb"), 10) || 60;
  var maxMin = parseInt(form.getAttribute("data-max-minuten"), 10) || 90;

  // --- Price like Orders::preisTranskription(): a started minute counts --------
  function preisZeigen() {
    var m = parseFloat(String(minuten.value).replace(",", "."));
    if (!(m > 0)) { ausgabe.textContent = "–"; return; }
    var cent = Math.max(minimum, Math.ceil(Math.max(1, m)) * proMinute);
    ausgabe.textContent = (cent / 100).toFixed(2).replace(".", ",") + " €";
  }

  // --- Read the file's duration locally ------------------------------------------
  datei.addEventListener("change", function () {
    var f = datei.files && datei.files[0];
    datei.setCustomValidity("");
    if (!f) return;
    if (f.size > maxMb * 1048576) {
      datei.setCustomValidity("Die Datei ist größer als " + maxMb + " MB.");
      datei.reportValidity();
      return;
    }
    var url = URL.createObjectURL(f);
    var el = document.createElement(f.type.indexOf("video") === 0 ? "video" : "audio");
    el.preload = "metadata";
    el.onloadedmetadata = function () {
      URL.revokeObjectURL(url);
      if (isFinite(el.duration) && el.duration > 0) {
        var m = Math.round(el.duration / 60 * 10) / 10;
        minuten.value = Math.max(0.1, m);
        if (hinweis) hinweis.textContent = m > maxMin
          ? "Die Aufnahme ist länger als " + maxMin + " Minuten – bitte kürzen."
          : "Länge automatisch ermittelt.";
        preisZeigen();
      }
    };
    el.onerror = function () {
      URL.revokeObjectURL(url);
      if (hinweis) hinweis.textContent = "Länge nicht ermittelbar – bitte selbst eintragen.";
    };
    el.src = url;
  });
  minuten.addEventListener("input", preisZeigen);

  // Prevent double submission (a large upload takes time)
  form.addEventListener("submit", function () {
    var knopf = form.querySelector("button[type=submit]");
    if (knopf) { knopf.disabled = true; knopf.textContent = "Wird hochgeladen …"; }
  });
})();
