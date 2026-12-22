// Mnemosyneum app -- service worker (ADR-0105).
//
// Deliberately minimal:
//  - pages (navigation) always network first -- content and new
//    tiles should never go stale (the dashboard had exactly this problem,
//    sprint 036). Only if the network is missing/hangs: offline notice page.
//  - API responses (/v1/*, /api/*) are never cached
//    (they contain health data, among other things).
//  - Web Push: show the notification, a tap opens the matching page.
// Rolling out a new version: increase VERSION (old caches are deleted).
"use strict";

/* --- Configuration --- */
var VERSION = "mnemo-app-v9";  // v9: store the briefing, show its card on visibility (iOS tap is unreliable).
var OFFLINE = "/offline.html";
var NACHRICHT = "/nachricht.html";  // full text of a tapped push, see notificationclick
var SHELL = [OFFLINE, NACHRICHT, "/push-diagnose.html", "/push-ziel.js", "/favicon.svg", "/icon-192.png", "/apple-touch-icon.png", "/manifest.webmanifest"];
var NAV_TIMEOUT_MS = 12000;

/* --- Push diagnostics (on the device only) ---
 * Each step of a push (received, tapped, which windows were open, what was
 * done) is kept as a short list in this device's Cache Storage and shown by
 * push-diagnose.html. No notification text, nothing is sent anywhere. */
var DIAGNOSE = "mnemo-diagnose";
var BRIEFING = "mnemo-briefing";  // holds the latest "/nachricht" push until the app shows it
var diagnoseKette = Promise.resolve();   // one write at a time, or entries overwrite each other
function merke(ereignis, extra) {
  var eintrag = { zeit: new Date().toISOString(), quelle: "sw " + VERSION, ereignis: ereignis, details: extra || {} };
  diagnoseKette = diagnoseKette.then(function () { return schreibe(eintrag); });
  return diagnoseKette;
}
function schreibe(eintrag) {
  return caches.open(DIAGNOSE).then(function (c) {
    return c.match("/diagnose.json").then(function (r) { return r ? r.json() : []; }).catch(function () { return []; })
      .then(function (liste) {
        liste.push(eintrag);
        return c.put("/diagnose.json", new Response(JSON.stringify(liste.slice(-30)), { headers: { "content-type": "application/json" } }));
      });
  }).catch(function () {});
}

/* --- Life cycle: install and clean up old caches --- */
self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(VERSION).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== VERSION && k !== DIAGNOSE && k !== BRIEFING; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }).then(function () { return merke("aktiviert"); }));
});

/* --- Fetches: network first, offline page as fallback --- */
function withTimeout(promise, ms) {
  return new Promise(function (resolve, reject) {
    var t = setTimeout(function () { reject(new Error("timeout")); }, ms);
    promise.then(function (r) { clearTimeout(t); resolve(r); }, function (err) { clearTimeout(t); reject(err); });
  });
}

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (/^\/(v1|api)\//.test(url.pathname)) return; // never cache, the browser fetches it directly

  if (req.mode === "navigate") {
    e.respondWith(withTimeout(fetch(req), NAV_TIMEOUT_MS).catch(function () {
      return caches.match(OFFLINE);
    }));
    return;
  }
  if (SHELL.indexOf(url.pathname) >= 0) {
    // Network first (icons/manifest stay current), cache only as a fallback.
    e.respondWith(fetch(req).catch(function () { return caches.match(url.pathname); }));
  }
});

/* --- Web Push: show the notification, a tap opens the target page --- */
self.addEventListener("push", function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { body: e.data && e.data.text() }; }
  var anzeigen = self.registration.showNotification(d.title || "Mnemosyneum", {
    body: d.body || "",
    tag: d.tag || undefined,
    icon: "/icon-192.png",
    badge: "/icon-192.png",
    data: { url: d.url || "/", title: d.title || "", body: d.body || "" },
  });
  // iOS is unreliable with notificationclick: it fires none while the app is
  // open, and a banner tap only foregrounds a backgrounded app (device tests
  // 2026-12-22). So a briefing ("/nachricht") is NOT tied to a tap -- it is
  // STORED (cache "mnemo-briefing") and also posted to every open window;
  // push-ziel.js shows a tappable card the next time any page is visible
  // (open, backgrounded or freshly launched). Other pushes are left alone.
  var inApp = d.url !== "/nachricht" ? Promise.resolve() : (function () {
    var id = String(Date.now());
    var ziel = NACHRICHT + "#" + encodeURIComponent(JSON.stringify({ t: d.title || "", b: d.body || "" }));
    // Stored with its arrival time so the page can drop a stale briefing
    // (older than 12 h) instead of surfacing it days later.
    var ablegen = caches.open(BRIEFING).then(function (c) {
      return c.put("/pending-briefing.json", new Response(
        JSON.stringify({ t: d.title || "", b: d.body || "", id: id, url: ziel, zeit: Date.now() }),
        { headers: { "content-type": "application/json" } }));
    }).then(function () { return merke("Briefing abgelegt", { id: id }); }).catch(function () {});
    var melden = self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (list) {
      var eigene = list.filter(function (c) { return new URL(c.url).origin === self.location.origin; });
      eigene.forEach(function (c) { c.postMessage({ typ: "mnemo-mitteilung", titel: d.title || "", url: ziel, id: id }); });
      return merke("an offene App gegeben", { fenster: eigene.map(function (c) { return new URL(c.url).pathname + " " + (c.visibilityState || ""); }) });
    });
    return Promise.all([ablegen, melden]);
  })();
  e.waitUntil(merke("push empfangen", { url: d.url || "/" }).then(function () { return Promise.all([anzeigen, inApp]); }));
});

self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  merke("notificationclick ausgelöst");
  var daten = e.notification.data || {};
  var roh = daten.url || "/";
  // url "/nachricht": show the notification's own full text (morning briefing,
  // ADR-0197). Title and text travel in the URL fragment, which is never sent
  // to the server; nachricht.html renders them as plain text.
  if (roh === "/nachricht") {
    roh = NACHRICHT + "#" + encodeURIComponent(JSON.stringify({ t: daten.title || "", b: daten.body || "" }));
  }
  // Price alarm (ADR-0123): if the target link is an absolute URL with a FOREIGN
  // origin (e.g. the Amazon offer page), open it in a NEW window
  // -- never navigate the running app away to it. Relative paths like "/jobs"
  // or "/backup" stay unchanged (sprint/backup notifications).
  if (/^https?:\/\//i.test(roh) && roh.indexOf(self.location.origin) !== 0) {
    e.waitUntil(self.clients.openWindow(roh));
    return;
  }
  var ziel = new URL(roh, self.location.origin);
  var pfad = ziel.pathname + ziel.search + ziel.hash;
  // An app window is already open: ask it to go there itself (push-ziel.js /
  // app-nav.js). iOS ignores WindowClient.navigate() and clients.openWindow()
  // while the web app is open (tested 2026-12-22), but delivers this message.
  // No window open: openWindow starts the app at the target.
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (list) {
    var eigene = list.filter(function (c) { return new URL(c.url).origin === self.location.origin; });
    var info = { ziel: ziel.pathname, fenster: eigene.map(function (k) {
      return new URL(k.url).pathname + (k.focused ? " (fokus)" : "") + " " + (k.visibilityState || ""); }) };
    if (!eigene.length) {
      return merke("angetippt: kein Fenster -> openWindow", info).then(function () {
        return self.clients.openWindow(ziel.href);
      }).then(function (w) { return merke("openWindow-Ergebnis", { fenster: w ? new URL(w.url).pathname : "null" }); },
              function (err) { return merke("openWindow-Fehler", { fehler: String(err) }); });
    }
    var c = eigene.find(function (k) { return k.focused; }) || eigene[0];
    c.postMessage({ typ: "mnemo-oeffnen", url: pfad });
    return merke("angetippt: Nachricht an offenes Fenster", info).then(function () {
      return "focus" in c ? c.focus().catch(function (err) { return merke("focus-Fehler", { fehler: String(err) }); }) : null;
    });
  }));
});
