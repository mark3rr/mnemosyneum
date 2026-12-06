/* =============================================================================
   Mnemosyneum website -- status page of an order (ADR-0108)
   =============================================================================
   While an order is paid or being processed, the page reloads every 30
   seconds -- so the customer sees the result without waiting for the mail.
   In any other state nothing happens.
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
