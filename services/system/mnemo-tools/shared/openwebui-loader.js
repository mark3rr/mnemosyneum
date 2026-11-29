/* Mnemosyneum Start-Knopf für Mnemo-Chat (Open WebUI).
   Open WebUI lädt /static/loader.js (im Original leer) -- Caddy liefert stattdessen
   diese Datei aus (services/system/proxy/Caddyfile, Snippet chat_home).
   Kompakter runder Knopf links, oberhalb des Eingabefelds; wird erneut eingefügt,
   falls die Single-Page-App den Body neu aufbaut. Ziel wie home-button.html. */
(function () {
  "use strict";
  var h = location.hostname;
  var target = (/^mnemosyneum\.fritz\.box$/i.test(h) || /^\d+\.\d+\.\d+\.\d+$/.test(h)) ? "https://" + h + ":1443/"
    : /\.fritz\.box$/i.test(h) ? "https://mnemo-start.fritz.box/" : "https://mnemo-start.local/";
  var css = "#mnemo-home{position:fixed;z-index:2147483000;left:max(10px,env(safe-area-inset-left));" +
    "bottom:calc(max(10px,env(safe-area-inset-bottom)) + 118px);width:40px;height:40px;border-radius:50%;" +
    "display:flex;align-items:center;justify-content:center;background:rgba(10,16,32,.78);" +
    "border:1px solid rgba(120,160,255,.35);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);" +
    "box-shadow:0 4px 16px rgba(0,0,0,.4),0 0 14px rgba(72,224,255,.18);opacity:.85;transition:opacity .15s,transform .15s}" +
    "#mnemo-home:hover{opacity:1;transform:translateY(-2px)}" +
    "#mnemo-home svg{width:19px;height:19px;stroke:#48e0ff;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}" +
    "@media (min-width:1024px){#mnemo-home{bottom:auto;top:max(10px,env(safe-area-inset-top));left:auto;right:150px}}" +
    "@media print{#mnemo-home{display:none}}";
  function add() {
    if (!document.body || document.getElementById("mnemo-home")) return;
    if (!document.getElementById("mnemo-home-css")) {
      var st = document.createElement("style"); st.id = "mnemo-home-css"; st.textContent = css; document.head.appendChild(st);
    }
    var a = document.createElement("a");
    a.id = "mnemo-home"; a.href = target; a.title = "Zur Mnemosyneum-Startseite"; a.setAttribute("aria-label", "Zur Startseite");
    a.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></svg>';
    document.body.appendChild(a);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", add); else add();
  new MutationObserver(function () { if (!document.getElementById("mnemo-home")) add(); })
    .observe(document.documentElement, { childList: true, subtree: true });
})();
