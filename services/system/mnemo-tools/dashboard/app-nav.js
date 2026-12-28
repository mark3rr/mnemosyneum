// Mnemosyneum app: uniform tab bar at the bottom (ADR-0105, mobile first).
//
// Loaded by the dashboard (index.html) and -- via the start button
// snippet services/system/mnemo-tools/shared/home-button.html -- by the
// Job API's pages as soon as they run via the app origin
// (mnemo-start.local / mnemo-start.fritz.box / mnemosyneum.fritz.box:1443;
// Caddy forwards /wissen, /gesundheit, /jobs, /backup, … and /v1/* there to
// the Job API, see services/system/proxy/Caddyfile, "(dashboard)").
// Our own pages are thus the same origin = stay in the installed
// app; chat, wiki and Home Assistant are separate applications and open
// externally (iOS shows "Fertig" there to return).
(function () {
  "use strict";
  if (window.__mnemoAppNav) return;
  window.__mnemoAppNav = true;
  // ADR-0162: inside the native iPhone app (tab "Start", user agent marker
  // "MnemoApp/") the app has its own tab bar -- no second one on top.
  if (/MnemoApp\//.test(navigator.userAgent)) return;

  /* --- Target addresses per access path (WiFi .local, VPN .fritz.box, port address) --- */
  var host = location.hostname;
  var viaPort = /^mnemosyneum\.fritz\.box$/i.test(host) || /^\d+\.\d+\.\d+\.\d+$/.test(host);
  var viaVpn = !viaPort && /\.fritz\.box$/i.test(host);
  function ext(local, vpn, port) { return viaPort ? port.replace("mnemosyneum.fritz.box", host) : viaVpn ? vpn : local; }
  var CHAT = ext("https://mnemo-chat.local/", "https://mnemo-chat.fritz.box/", "https://mnemosyneum.fritz.box/");
  var WIKI = ext("https://mnemo-wiki.local/", "https://mnemo-wiki.fritz.box/", "https://mnemosyneum.fritz.box:8443/");
  // Home Assistant deliberately runs without proxy/TLS directly on :8123 (SYSTEM_ATLAS);
  // the FRITZ!Box knows the name mnemosyneum.fritz.box on every access path.
  var HA = "http://" + (viaPort ? host : "mnemosyneum.fritz.box") + ":8123/";

  /* --- Icons (inline SVG, no external files) --- */
  var I = {
    home: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    chat: '<path d="M4 5h16v10H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
    brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 3 3V4z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-3 3V4z"/>',
    health: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
    rocket: '<path d="M12 3c3 2 5 6 5 10l-2 3H9l-2-3c0-4 2-8 5-10z"/><circle cx="12" cy="10" r="1.6"/><path d="M9 16l-2 4M15 16l2 4"/>',
    more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
    backup: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 4v5M12 15v5M4 12h5M15 12h5"/>',
    house: '<path d="M3 12 12 4l9 8"/><path d="M6 10v10h12V10"/><circle cx="12" cy="14" r="2"/>',
    imp: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
    cloud: '<path d="M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.1 9.2 4.5 4.5 0 0 0 7 18z"/>',
    wiki: '<path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4z"/><path d="M20 4h-4a2 2 0 0 0-2 2"/><path d="M20 4v14h-6"/>',
    shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v2"/>',
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18"/>',
    pen: '<path d="M4 20l1.2-4.4L16 4.8a2 2 0 0 1 2.8 0l.4.4a2 2 0 0 1 0 2.8L8.4 18.8z"/><path d="M14 7l3 3"/>',  // ADR-0153: logo & SVG
  };
  function svg(k) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + I[k] + "</svg>"; }

  /* --- Language (ADR-0136): same setting as mnemo-i18n.js, read here directly so
     the tab bar also works on Job API pages that don't load mnemo-i18n.js --- */
  var LANG = (function () {
    try { var l = localStorage.getItem("mnemoLang"); if (l === "de" || l === "en") return l; } catch (e) { /* blocked storage */ }
    return /^de\b/i.test(navigator.language || "") ? "de" : "en";
  })();
  function tr(de, en) { return LANG === "en" ? en : de; }

  /* --- Signed-in browser (ADR-0222) --- */
  // "kurz": not ticked "stay signed in" -- then the page locks itself like the Mnemo-Terminal
  // when nobody has touched it for a while. "lang": the owner's own device.
  var SPERRE_NACH_MS = 15 * 60000;
  var SITZUNG = (function () { try { return localStorage.getItem("mnemoJobApiKey") === "sitzung" ? localStorage.getItem("mnemoSitzung") : null; } catch (e) { return null; } })();
  function abmelden() {
    fetch("/v1/anmeldung/abmelden", { method: "POST", credentials: "same-origin", headers: { "X-Mnemo-Anmeldung": "1" } }).catch(function () {}).then(function () {
      try { localStorage.removeItem("mnemoJobApiKey"); localStorage.removeItem("mnemo-admin-key"); localStorage.removeItem("mnemoSitzung"); } catch (e) { /* blocked storage */ }
      location.href = "/anmelden?weiter=" + encodeURIComponent(location.pathname + location.search);
    });
  }
  if (SITZUNG === "kurz") {
    var zuletzt = Date.now();
    ["pointerdown", "keydown", "scroll", "touchstart"].forEach(function (n) { addEventListener(n, function () { zuletzt = Date.now(); }, { passive: true, capture: true }); });
    // Compared with the clock, not one long timer: timers stand still while a laptop sleeps.
    setInterval(function () { if (Date.now() - zuletzt > SPERRE_NACH_MS) { zuletzt = Infinity; abmelden(); } }, 5000);
  }

  /* --- Tab bar and "Mehr" menu --- */
  // Main tabs (max. 6 also fit on a narrow iPhone); the rest goes into "Mehr".
  var TABS = [
    { id: "start", label: "Start", icon: "home", href: "/", match: /^\/(index\.html)?$/ },
    { id: "chat", label: "Chat", icon: "chat", href: CHAT, external: true },
    { id: "wissen", label: tr("Wissen", "Knowledge"), icon: "brain", href: "/wissen", match: /^\/wissen/ },
    { id: "gesundheit", label: tr("Gesundheit", "Health"), icon: "health", href: "/gesundheit", match: /^\/gesundheit/ },
    { id: "jobs", label: "Jobs", icon: "rocket", href: "/jobs", match: /^\/jobs/ },
  ];
  var MORE = [
    { label: "Backup", icon: "backup", href: "/backup", match: /^\/backup/ },
    { label: "Smart Home", icon: "house", href: HA, external: true, note: "Home Assistant" },
    { label: tr("Chat-Import", "Chat import"), icon: "imp", href: "/import", match: /^\/import/ },
    { label: "iCloud", icon: "cloud", href: "/icloud", match: /^\/icloud/ },
    // ADR-0153/0154: describe or sketch a logo -> SVG; the push "Logo fertig" opens /logo#<id>
    { label: "Logo & SVG", icon: "pen", href: "/logo", match: /^\/logo/, note: tr("Skizze → SVG", "Sketch → SVG") },
    { label: "Wiki", icon: "wiki", href: WIKI, external: true },
    { label: tr("Mitteilungen", "Notifications"), icon: "bell", href: "/mitteilungen.html", match: /^\/(mitteilungen|app)\.html/, note: tr("Was, wie und wo", "What, how and where") },
    { label: tr("Datenschutz", "Privacy"), icon: "shield", href: "/datenschutz.html", match: /^\/datenschutz\.html/ },   // ADR-0221
  ];
  var path = location.pathname.replace(/\/+$/, "") || "/";
  var moreActive = MORE.some(function (m) { return m.match && m.match.test(path); });

  /* --- Presentation (CSS) and building the bar --- */
  // Bottom safe area (home indicator) only measurable with viewport-fit=cover.
  var vp = document.querySelector('meta[name="viewport"]');
  if (vp && !/viewport-fit/.test(vp.content)) vp.content += ", viewport-fit=cover";

  var css = document.createElement("style");
  // Scope the studio colours and touch targets to the navigation. This script
  // is also embedded on independent pages with their own global button rules.
  css.textContent = `
    html body { padding-bottom:calc(88px + env(safe-area-inset-bottom))!important }
    #mnemo-tabbar,#mnemo-more {
      box-sizing:border-box; position:fixed; left:0; right:0; bottom:0;
      color:#f2f5ff; background:#10192bf5; border-top:1px solid #354765;
      -webkit-backdrop-filter:blur(16px); backdrop-filter:blur(16px);
      box-shadow:0 -8px 26px #02051238;
    }
    #mnemo-tabbar {
      z-index:2147483000; display:flex; align-items:stretch;
      padding:6px max(5px,env(safe-area-inset-right)) calc(6px + env(safe-area-inset-bottom)) max(5px,env(safe-area-inset-left));
      font:600 11px/1.2 -apple-system,BlinkMacSystemFont,"Inter","Segoe UI",Roboto,sans-serif;
    }
    /* Browsers that lay their own round buttons over the page (iPhone, in-app Safari) end the
       page above them: colour the strip below as well, so the bar visibly reaches the edge. */
    #mnemo-tabbar::after { content:""; position:absolute; top:100%; left:0; right:0; height:140px; background:#10192b; pointer-events:none }
    #mnemo-tabbar a,#mnemo-tabbar button {
      flex:1 1 0; min-width:0; width:auto!important; min-height:46px!important; margin:0!important;
      display:flex; flex-direction:column; align-items:center; justify-content:center; gap:4px;
      padding:5px 0!important; border:0!important; background:none!important; box-shadow:none!important;
      text-transform:none!important; letter-spacing:-.01em!important; color:#a5b3cf!important;
      text-decoration:none!important; font:inherit!important; cursor:pointer; -webkit-tap-highlight-color:transparent; border-radius:11px;
    }
    #mnemo-tabbar span { max-width:100%; overflow-wrap:anywhere; text-align:center }
    #mnemo-tabbar svg,#mnemo-more svg { flex:none; width:22px; height:22px; stroke:currentColor; fill:none; stroke-width:1.7; stroke-linecap:round; stroke-linejoin:round }
    #mnemo-tabbar .on,#mnemo-tabbar button[aria-expanded=true],#mnemo-more a.on { color:#67e4ff!important; background:#153449!important }
    #mnemo-tabbar a:hover,#mnemo-tabbar button:hover,#mnemo-more a:hover,#mnemo-more button.lang:hover { color:#67e4ff!important }
    #mnemo-more-bg { position:fixed; inset:0; z-index:2147483001; background:#02050dc9; opacity:0; pointer-events:none; transition:opacity .2s }
    #mnemo-more {
      z-index:2147483002; transform:translateY(calc(100% + 120px)); visibility:hidden;
      transition:transform .22s cubic-bezier(.2,.8,.2,1),visibility 0s linear .22s;
      background:linear-gradient(133deg,#131e33,#0d1526); border-radius:18px 18px 0 0;
      max-height:calc(100% - 24px - env(safe-area-inset-top)); overflow:auto; overscroll-behavior:contain;
      padding:12px max(14px,env(safe-area-inset-right)) calc(14px + env(safe-area-inset-bottom)) max(14px,env(safe-area-inset-left));
      font:500 15px/1.4 -apple-system,BlinkMacSystemFont,"Inter","Segoe UI",Roboto,sans-serif;
    }
    #mnemo-more.open { transform:none; visibility:visible; transition:transform .22s cubic-bezier(.2,.8,.2,1) }
    #mnemo-more-bg.open { opacity:1; pointer-events:auto }
    #mnemo-more .grip { width:38px; height:4px; border-radius:3px; background:#455775; margin:0 auto 10px }
    #mnemo-more button.lang { all:unset; width:100%; cursor:pointer; font:inherit }
    #mnemo-more a,#mnemo-more button.lang {
      box-sizing:border-box; display:flex; align-items:center; gap:12px; padding:13px 10px; min-height:48px;
      border-radius:10px; color:#f2f5ff!important; text-decoration:none!important; overflow-wrap:anywhere;
    }
    #mnemo-more a+a,#mnemo-more button.lang { border-top:1px solid #283853 }
    #mnemo-more svg { color:#67e4ff }
    #mnemo-more small { margin-left:auto; color:#a5b3cf; font-size:12px; text-align:right }
    #mnemo-tabbar :focus-visible,#mnemo-more a:focus-visible,#mnemo-more button.lang:focus-visible { outline:2px solid #67e4ff; outline-offset:-2px }
    #mnemo-home { display:none!important }
    @media (max-width:440px) {
      #mnemo-tabbar { font-size:10px }
      #mnemo-tabbar a:nth-child(3),#mnemo-tabbar a:nth-child(4) { flex:1.36 1 0 }
    }
    @media (min-width:900px) {
      #mnemo-tabbar { left:50%; right:auto; transform:translateX(-50%); width:640px; bottom:12px; border:1px solid #354765; border-radius:18px; padding:6px }
      #mnemo-more { left:50%; right:auto; width:420px; margin-left:-210px; bottom:88px; max-height:calc(100% - 108px); border-radius:18px; border:1px solid #354765 }
    }
    @media (prefers-reduced-motion:reduce) { #mnemo-more,#mnemo-more.open,#mnemo-more-bg { transition:none } }
    @media print { #mnemo-tabbar,#mnemo-more,#mnemo-more-bg { display:none } }
  `;

  function link(t, cls) {
    var a = document.createElement("a");
    a.href = t.href;
    if (cls) a.className = cls;
    if (t.external) { a.target = "_blank"; a.rel = "noopener"; }
    return a;
  }

  // ADR-0226: the name of this installation, a tap changes it; below it where it comes from.
  // Added when the menu is opened first: mnemo-name.js loads later than this script.
  function nameZeile(sheet) {
    if (!window.mnemoName || sheet.querySelector(".name")) return;
    var nb = document.createElement("button"), jetzt = window.mnemoName.angaben();
    nb.type = "button"; nb.className = "lang name"; nb.innerHTML = svg("pen") + "<span>" + tr("Name ändern", "Change the name") + "</span><small data-name-fest></small>";
    nb.querySelector("small").textContent = jetzt.name;
    nb.addEventListener("click", function () {
      var neu = prompt(tr("Wie soll dein System heißen?", "What shall your system be called?"), jetzt.name);
      if (!neu || neu === jetzt.name) return;
      var k = ""; try { k = localStorage.getItem("mnemoJobApiKey") || localStorage.getItem("mnemo-admin-key") || ""; } catch (e) { /* blocked storage */ }
      window.mnemoName.setzen(neu, k).then(function () { location.reload(); }).catch(function (e) { alert(e.message); });
    });
    sheet.appendChild(nb);
    if (jetzt.eigener) sheet.appendChild(window.mnemoName.herkunft());
  }

  function build() {
    if (document.getElementById("mnemo-tabbar")) return;
    document.head.appendChild(css);
    var bar = document.createElement("nav");
    bar.id = "mnemo-tabbar"; bar.setAttribute("aria-label", tr("App-Navigation", "App navigation"));
    TABS.forEach(function (t) {
      var a = link(t, t.match && t.match.test(path) ? "on" : "");
      if (a.className) a.setAttribute("aria-current", "page");
      a.innerHTML = svg(t.icon) + "<span>" + t.label + "</span>";
      bar.appendChild(a);
    });
    var mb = document.createElement("button");
    mb.type = "button"; mb.className = moreActive ? "on" : ""; mb.setAttribute("aria-haspopup", "true");
    mb.innerHTML = svg("more") + "<span>" + tr("Mehr", "More") + "</span>";
    bar.appendChild(mb);

    var bg = document.createElement("div"); bg.id = "mnemo-more-bg";
    var sheet = document.createElement("div"); sheet.id = "mnemo-more"; sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-label", tr("Weitere Bereiche", "More areas"));
    sheet.innerHTML = '<div class="grip"></div>';
    MORE.forEach(function (m) {
      var a = link(m, m.match && m.match.test(path) ? "on" : "");
      a.innerHTML = svg(m.icon) + "<span>" + m.label + "</span>" + (m.note || m.external ? "<small>" + (m.note || tr("extern", "external")) + (m.external ? " ↗" : "") + "</small>" : "");
      sheet.appendChild(a);
    });
    // Language switch at the end of the "Mehr" sheet: shows the OTHER language;
    // the choice is stored and the page reloads in that language.
    var lb = document.createElement("button");
    lb.type = "button"; lb.className = "lang";
    lb.innerHTML = svg("globe") + "<span>" + tr("English", "Deutsch") + "</span><small>" + tr("Sprache", "Language") + "</small>";
    lb.addEventListener("click", function () {
      try { localStorage.setItem("mnemoLang", LANG === "en" ? "de" : "en"); } catch (e) { /* blocked storage */ }
      location.reload();
    });
    sheet.appendChild(lb);
    // ADR-0222: only a browser that signed in with the password can sign out. The iPhone app
    // ("MnemoWeb/") would sign itself in again at once.
    if (SITZUNG && !/MnemoWeb\//.test(navigator.userAgent)) {
      var ab = document.createElement("button");
      ab.type = "button"; ab.className = "lang";
      ab.innerHTML = svg("lock") + "<span>" + tr("Abmelden", "Sign out") + "</span><small>" + tr("Dieses Gerät", "This device") + "</small>";
      ab.addEventListener("click", abmelden);
      sheet.appendChild(ab);
    }
    function toggle(open) { if (open) nameZeile(sheet); sheet.classList.toggle("open", open); bg.classList.toggle("open", open); mb.setAttribute("aria-expanded", open ? "true" : "false"); }
    mb.addEventListener("click", function () { toggle(!sheet.classList.contains("open")); });
    bg.addEventListener("click", function () { toggle(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") toggle(false); });

    document.body.appendChild(bg); document.body.appendChild(sheet); document.body.appendChild(bar);
  }

  /* --- App installation: manifest, icons, service worker --- */
  // Register manifest/icons also on the embedded Job API pages, so
  // "Zum Home-Bildschirm" installs the same app from every app page.
  function headLink(rel, href, extra) {
    if (document.querySelector('link[rel="' + rel + '"]')) return;
    var l = document.createElement("link"); l.rel = rel; l.href = href;
    for (var k in (extra || {})) l.setAttribute(k, extra[k]);
    document.head.appendChild(l);
  }
  headLink("manifest", "/manifest.webmanifest");
  headLink("apple-touch-icon", "/apple-touch-icon.png");
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(function () {});
  // Push in the open app (ADR-0197): one shared implementation in push-ziel.js.
  if (!document.querySelector('script[src="/push-ziel.js"]')) {
    var pz = document.createElement("script"); pz.src = "/push-ziel.js"; pz.defer = true;
    document.head.appendChild(pz);
  }

  if (document.body) build(); else document.addEventListener("DOMContentLoaded", build);
})();
