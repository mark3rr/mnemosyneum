/* =============================================================================
   Mnemosyneum website -- PayPal SANDBOX buttons (ADR-0108)
   =============================================================================
   Only loaded if zahlung.modus = sandbox and the order is still unpaid.
   Flow: createOrder -> our server creates the PayPal order (the amount comes
   from the server, not from the browser) -> customer confirms in the PayPal window ->
   onApprove -> our server performs the capture and verifies it -> page reloads.
   The PayPal SDK is loaded by the layout (client ID from the configuration).
   ============================================================================= */
(function () {
  "use strict";
  var box = document.getElementById("paypal-knoepfe");
  var meldung = document.getElementById("paypal-meldung");
  if (!box) return;

  function post(url) {
    return fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
      body: JSON.stringify({ t: box.getAttribute("data-token") })
    }).then(function (r) { return r.json(); });
  }
  function zeigen(text) { if (meldung) meldung.textContent = text; }

  // The SDK loads asynchronously ("defer") -- wait briefly until window.paypal exists.
  var versuche = 0;
  (function starten() {
    if (!window.paypal) {
      if (++versuche > 50) { zeigen("PayPal konnte nicht geladen werden."); return; }
      return setTimeout(starten, 200);
    }
    window.paypal.Buttons({
      createOrder: function () {
        return post(box.getAttribute("data-erstellen")).then(function (j) {
          if (!j.id) throw new Error(j.fehler || "Fehler");
          return j.id;
        });
      },
      onApprove: function () {
        zeigen("Zahlung wird geprüft …");
        return post(box.getAttribute("data-abschliessen")).then(function (j) {
          if (j.ok) { location.href = box.getAttribute("data-ziel"); }
          else { zeigen("Die Zahlung konnte nicht bestätigt werden."); }
        });
      },
      onError: function () { zeigen("Bei PayPal ist ein Fehler aufgetreten."); }
    }).render(box);
  })();
})();
