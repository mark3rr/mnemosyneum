/* Push in the open app (ADR-0197). Loaded by every app page (app-nav.js loads
 * it too). iOS is unreliable here: it fires no notificationclick while the web
 * app is open, and a tap on the banner only foregrounds a backgrounded app
 * (device tests 2026-12-22: "push empfangen" yes, tap -> nothing). So a briefing
 * ("/nachricht") is NOT tied to a tap:
 *  - sw.js stores the briefing (cache "mnemo-briefing" -> /pending-briefing.json,
 *    with an arrival time) on every "/nachricht" push and also posts it to open
 *    windows.
 *  - This page shows a card "<title> - tap to read" whenever a page BECOMES
 *    VISIBLE (and on load, since a freshly started iOS PWA need not get a
 *    visibilitychange) and a briefing is pending, fresh (< 12 h) and unseen --
 *    open, backgrounded or freshly launched, no OS tap needed. A real tap on the
 *    card opens nachricht.html with the full text (URL fragment, never sent to
 *    the server).
 *  - "mnemo-oeffnen": the worker asks the page to go to a push target (where a
 *    notificationclick does arrive, e.g. a closed-app price alarm). Own paths only.
 * A briefing is marked seen (localStorage, by id) once tapped or dismissed, so it
 * does not reappear. Every step is noted in this device's diagnostics
 * (push-diagnose.html) with its source (laden/sichtbar/nachricht). */
(function () {
  if (!("serviceWorker" in navigator) || window.__mnemoPushZiel) return;
  window.__mnemoPushZiel = true;

  var EIGEN = /^\/(?!\/)/;              // own paths only ("/x", never "//host" or "http:")
  var BRIEFING = "mnemo-briefing";      // cache that sw.js writes the pending briefing to
  var SEEN = "mnemo-briefing-gesehen";  // localStorage: id of the briefing already shown/acted on
  var MAX_ALTER = 12 * 60 * 60 * 1000;  // drop a briefing older than 12 h instead of surfacing it late

  // --- On-device diagnostics (shared list with sw.js, see push-diagnose.html) --
  function merke(ereignis, details) {
    if (!window.caches) return Promise.resolve();
    var eintrag = { zeit: new Date().toISOString(), quelle: "seite " + location.pathname, ereignis: ereignis, details: details || {} };
    return caches.open("mnemo-diagnose").then(function (c) {
      return c.match("/diagnose-seite.json").then(function (r) { return r ? r.json() : []; }).catch(function () { return []; })
        .then(function (l) { l.push(eintrag); return c.put("/diagnose-seite.json", new Response(JSON.stringify(l.slice(-30)), { headers: { "content-type": "application/json" } })); });
    }).catch(function () {});
  }

  // --- Seen state: a briefing is shown once per id, then only on a new push -----
  function gesehen(id) { try { return !!id && localStorage.getItem(SEEN) === id; } catch (e) { return false; } }
  function merkeGesehen(id) { try { if (id) localStorage.setItem(SEEN, id); } catch (e) {} }

  // --- Navigate: note the step first (max 0.8 s), then go --------------------
  function gehe(url, ereignis) {
    var fertig = false, los = function () { if (!fertig) { fertig = true; location.assign(url); } };
    setTimeout(los, 800);
    merke(ereignis, { url: url.split("#")[0] }).then(los, los);
  }

  // --- The in-app card "<title> - tap to read" ------------------------------
  function karte(titel, url, id, quelle) {
    var alt = document.getElementById("mnemo-mitteilung");
    if (alt) alt.remove();
    var en = !/^de/i.test(navigator.language || "de");
    var k = document.createElement("button");
    k.id = "mnemo-mitteilung";
    k.type = "button";
    k.setAttribute("aria-label", titel);
    k.style.cssText = "position:fixed;z-index:2147483000;left:12px;right:12px;top:calc(env(safe-area-inset-top) + 10px);" +
      "display:flex;align-items:center;gap:12px;padding:14px 16px;border-radius:16px;text-align:left;cursor:pointer;" +
      "background:linear-gradient(133deg,#131e33,#0d1526);border:1px solid #c1b6ff;color:#f2f5ff;" +
      "box-shadow:0 10px 30px rgba(0,0,0,.45);font:15px/1.35 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;";
    var punkt = document.createElement("span");
    punkt.style.cssText = "flex:none;width:10px;height:10px;border-radius:50%;background:#c1b6ff;";
    var txt = document.createElement("span");
    txt.style.cssText = "flex:1;min-width:0;";
    var t = document.createElement("strong");
    t.style.cssText = "display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
    t.textContent = titel;                               // text only -- never HTML
    var h = document.createElement("span");
    h.style.cssText = "display:block;color:#67e4ff;font-size:13px;";
    h.textContent = en ? "Tap to read" : "Tippen zum Lesen";
    txt.append(t, h);
    var zu = document.createElement("span");
    zu.textContent = "×";
    zu.setAttribute("role", "button");
    zu.setAttribute("aria-label", en ? "Close" : "Schließen");
    zu.style.cssText = "flex:none;padding:4px 8px;font-size:22px;line-height:1;color:#a5b3cf;";
    k.append(punkt, txt, zu);
    k.addEventListener("click", function (ev) {
      if (ev.target === zu) { merkeGesehen(id); k.remove(); merke("Karte geschlossen", { id: id }); return; }
      merkeGesehen(id);                                  // acted on -> do not surface again
      gehe(url, "Karte angetippt");
    });
    document.body.appendChild(k);
    merke("Karte gezeigt", { id: id, quelle: quelle });
  }

  // Show the card for a pending briefing, unless it was already seen. The source
  // (laden/sichtbar/nachricht) is recorded so a test shows which path fired.
  function zeige(id, titel, url, quelle) {
    if (typeof url !== "string" || !EIGEN.test(url) || gesehen(id)) return;
    var run = function () { karte(titel || "Mnemosyneum", url, id, quelle); };
    if (document.body) run(); else document.addEventListener("DOMContentLoaded", run);
  }

  // Read the stored briefing and show it if it is fresh and unseen. Driven by
  // the page becoming visible, not by any OS tap.
  function pruefePending(quelle) {
    if (!window.caches) return;
    caches.open(BRIEFING).then(function (c) { return c.match("/pending-briefing.json"); })
      .then(function (r) { return r ? r.json() : null; })
      .then(function (p) {
        if (!p || typeof p.url !== "string") return;
        if (p.zeit && (Date.now() - p.zeit) > MAX_ALTER) return;   // stale -> ignore
        zeige(p.id || "", p.t || "Mnemosyneum", p.url, quelle);
      }).catch(function () {});
  }

  // --- Messages straight from the worker (fast path for an already open app) ---
  navigator.serviceWorker.addEventListener("message", function (e) {
    var d = e.data || {};
    if (typeof d.url !== "string" || !EIGEN.test(d.url)) return;
    if (d.typ === "mnemo-oeffnen") gehe(d.url, "Nachricht erhalten");
    else if (d.typ === "mnemo-mitteilung") zeige(d.id || "", typeof d.titel === "string" && d.titel ? d.titel : "Mnemosyneum", d.url, "nachricht");
  });
  if (navigator.serviceWorker.startMessages) navigator.serviceWorker.startMessages();

  // --- Surface a pending briefing whenever this page is (or becomes) visible ---
  pruefePending("laden");                                // fresh PWA launch may get no visibilitychange
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") pruefePending("sichtbar"); });
  window.addEventListener("pageshow", function () { pruefePending("laden"); });
  window.addEventListener("focus", function () { pruefePending("sichtbar"); });
})();
