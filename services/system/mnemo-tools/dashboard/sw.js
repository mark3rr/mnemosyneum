// Mnemosyneum-App -- Service Worker (ADR-0105).
//
// Bewusst minimal:
//  - Seiten (Navigation) immer zuerst aus dem Netz -- Inhalte und neue
//    Kacheln sollen nie veralten (das Dashboard hatte genau dieses Problem,
//    Sprint 036). Nur wenn das Netz fehlt/hängt: Offline-Hinweisseite.
//  - API-Antworten (/v1/*, /api/*) werden nie zwischengespeichert
//    (enthalten u. a. Gesundheitsdaten).
//  - Web Push: Benachrichtigung anzeigen, Tipp öffnet die passende Seite.
// Neue Version ausrollen: VERSION erhöhen (alte Caches werden gelöscht).
"use strict";

/* --- Konfiguration --- */
var VERSION = "mnemo-app-v2";  // v2: notificationclick oeffnet externe Links (ADR-0123)
var OFFLINE = "/offline.html";
var SHELL = [OFFLINE, "/favicon.svg", "/icon-192.png", "/apple-touch-icon.png", "/manifest.webmanifest"];
var NAV_TIMEOUT_MS = 12000;

/* --- Lebenszyklus: Installieren und Aufräumen alter Caches --- */
self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(VERSION).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== VERSION; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

/* --- Abrufe: Netz zuerst, Offline-Seite als Rückfall --- */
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
  if (/^\/(v1|api)\//.test(url.pathname)) return; // nie cachen, Browser macht's direkt

  if (req.mode === "navigate") {
    e.respondWith(withTimeout(fetch(req), NAV_TIMEOUT_MS).catch(function () {
      return caches.match(OFFLINE);
    }));
    return;
  }
  if (SHELL.indexOf(url.pathname) >= 0) {
    // Netz zuerst (Icons/Manifest bleiben aktuell), Cache nur als Rückfall.
    e.respondWith(fetch(req).catch(function () { return caches.match(url.pathname); }));
  }
});

/* --- Web Push: Benachrichtigung anzeigen, Tipp öffnet die Zielseite --- */
self.addEventListener("push", function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || "Mnemosyneum", {
    body: d.body || "",
    tag: d.tag || undefined,
    icon: "/icon-192.png",
    badge: "/icon-192.png",
    data: { url: d.url || "/" },
  }));
});

self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  var roh = (e.notification.data && e.notification.data.url) || "/";
  // Preisalarm (ADR-0123): ist der Ziel-Link eine absolute URL mit FREMDEM
  // Ursprung (z. B. die Amazon-Angebotsseite), in einem NEUEN Fenster oeffnen
  // -- nie die laufende App dorthin wegnavigieren. Relative Pfade wie "/jobs"
  // oder "/backup" bleiben unveraendert (Sprint-/Backup-Mitteilungen).
  if (/^https?:\/\//i.test(roh) && roh.indexOf(self.location.origin) !== 0) {
    e.waitUntil(self.clients.openWindow(roh));
    return;
  }
  var target = new URL(roh, self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (list) {
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (new URL(c.url).origin === self.location.origin && "focus" in c) {
        return c.focus().then(function (fc) { return fc && fc.navigate ? fc.navigate(target) : fc; });
      }
    }
    return self.clients.openWindow(target);
  }));
});
