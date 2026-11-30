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
var VERSION = "mnemo-app-v2";  // v2: notificationclick opens external links (ADR-0123)
var OFFLINE = "/offline.html";
var SHELL = [OFFLINE, "/favicon.svg", "/icon-192.png", "/apple-touch-icon.png", "/manifest.webmanifest"];
var NAV_TIMEOUT_MS = 12000;

/* --- Life cycle: install and clean up old caches --- */
self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(VERSION).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== VERSION; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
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
  // Price alarm (ADR-0123): if the target link is an absolute URL with a FOREIGN
  // origin (e.g. the Amazon offer page), open it in a NEW window
  // -- never navigate the running app away to it. Relative paths like "/jobs"
  // or "/backup" stay unchanged (sprint/backup notifications).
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
