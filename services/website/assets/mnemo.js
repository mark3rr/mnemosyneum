/* =============================================================================
   Mnemosyneum website -- shared script of all pages (ADR-0109)
   =============================================================================
   Sections:
     1. Basics (JS class on <html>, saved settings)
     2. Accessibility switches: animation off, font, contrast
     3. Menu (expand/collapse on mobile)
     4. Typewriter line below the title
     5. Code rain in the background (canvas)
     6. Read aloud (Web Speech API, German voice)
     7. Confirmation dialogs for forms with data-bestaetigen
     8. Two-click map (building block [[karte]]): Google Maps only after a click
   Origin: behavior as in the flyer (flyer.html), here as a shared file.
   No dependencies; without JavaScript every page stays fully usable.
   Settings only go into this browser's localStorage (convenience, no
   tracking, no cookie).
   ============================================================================= */
(function () {
  "use strict";

  // ===========================================================================
  // 1. Basics
  // ===========================================================================
  var root = document.documentElement;
  root.classList.add("js");
  var status = document.getElementById("a11y-status");
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* privater Modus */ } }
  function still() { return root.classList.contains("still") || reduceMotion.matches; }
  function melden(text) { if (status) status.textContent = text; }

  // ===========================================================================
  // 2. Switches: animation off, font, contrast (aria-pressed + saved)
  // ===========================================================================
  function schalter(id, klasse, ein, aus) {
    var btn = document.getElementById(id);
    if (!btn) return;
    function setzen(an, ansagen) {
      root.classList.toggle(klasse, an);
      btn.setAttribute("aria-pressed", an ? "true" : "false");
      lsSet("mnemo-" + klasse, an ? "1" : "0");
      if (ansagen) melden(an ? ein : aus);
      document.dispatchEvent(new Event("mnemo:einstellungen"));
    }
    setzen(lsGet("mnemo-" + klasse) === "1", false);
    btn.addEventListener("click", function () { setzen(!root.classList.contains(klasse), true); });
  }
  schalter("btn-still", "still", "Animationen angehalten", "Animationen an");
  schalter("btn-large", "large", "Große Schrift an", "Große Schrift aus");
  schalter("btn-contrast", "contrast", "Hoher Kontrast an", "Hoher Kontrast aus");

  // ===========================================================================
  // 3. Menu: collapsed on phones, button opens/closes
  // ===========================================================================
  var menueKnopf = document.querySelector(".menue-knopf");
  var menue = document.getElementById("hauptmenue");
  if (menueKnopf && menue) {
    menueKnopf.addEventListener("click", function () {
      var offen = menue.classList.toggle("offen");
      menueKnopf.setAttribute("aria-expanded", offen ? "true" : "false");
    });
  }

  // ===========================================================================
  // 4. Typewriter line: types out the description once
  //    (screen readers read the invisible full text next to it).
  //    Not in the calm webflyer theme (ADR-0145): there the slogan simply stands.
  // ===========================================================================
  var typed = document.querySelector(".typed-text");
  if (typed && !still() && !document.body.classList.contains("thema-flyer")) {
    var voll = typed.getAttribute("data-text") || "";
    var n = 0;
    typed.textContent = "";
    (function tippen() {
      if (still()) { typed.textContent = voll; return; }
      typed.textContent = voll.slice(0, ++n);
      if (n < voll.length) setTimeout(tippen, 28);
    })();
  }

  // ===========================================================================
  // 5. Code rain: strings drift faintly diagonally from top left to
  //    bottom right, color shifts from cyan to violet. ~30 frames/s, pauses
  //    on hidden tab, "Animation aus" and high contrast (saves battery).
  // ===========================================================================
  var canvas = document.getElementById("rain");
  if (canvas && canvas.getContext) {
    var ctx = canvas.getContext("2d");
    var GLYPHS = "01アイウエオカキクケコサシスセソ{}[]<>/=+*#$%&ΣΔΩλμπ".split("");
    var STEP = 15, DIR = { x: 0.6, y: 0.8 };
    var W = 0, H = 0, streams = [], running = false, last = 0;
    var resize = function () {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = window.innerWidth; H = window.innerHeight;
      canvas.width = W * dpr; canvas.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.font = "13px ui-monospace, Menlo, monospace";
      var count = Math.round((W * H) / 26000);       // adapt density to the area
      streams = [];
      for (var i = 0; i < count; i++) streams.push(spawn(true));
    };
    var spawn = function (anywhere) {
      var s = { len: 4 + Math.floor(Math.random() * 8), speed: 0.35 + Math.random() * 0.75,
                alpha: 0.05 + Math.random() * 0.11, chars: [] };
      for (var i = 0; i < s.len; i++) s.chars.push(GLYPHS[Math.floor(Math.random() * GLYPHS.length)]);
      if (anywhere) { s.x = Math.random() * W; s.y = Math.random() * H; }
      else if (Math.random() < W / (W + H)) { s.x = Math.random() * W - H * 0.3; s.y = -20; }
      else { s.x = -20; s.y = Math.random() * H - W * 0.2; }
      return s;
    };
    var frame = function (ts) {
      if (!running) return;
      requestAnimationFrame(frame);
      if (ts - last < 33) return;
      last = ts;
      ctx.clearRect(0, 0, W, H);
      for (var i = 0; i < streams.length; i++) {
        var s = streams[i];
        s.x += DIR.x * s.speed; s.y += DIR.y * s.speed;
        if (Math.random() < 0.02) s.chars[Math.floor(Math.random() * s.len)] = GLYPHS[Math.floor(Math.random() * GLYPHS.length)];
        var mix = Math.max(0, Math.min(1, (s.x / W + s.y / H) / 2));
        var r = Math.round(72 + 83 * mix), g = Math.round(224 - 101 * mix);
        for (var k = 0; k < s.len; k++) {
          ctx.fillStyle = "rgba(" + r + "," + g + ",255," + (s.alpha * (1 - k / s.len)).toFixed(3) + ")";
          ctx.fillText(s.chars[k], s.x - DIR.x * STEP * k, s.y - DIR.y * STEP * k);
        }
        if (s.x - DIR.x * STEP * s.len > W || s.y - DIR.y * STEP * s.len > H) streams[i] = spawn(false);
      }
    };
    var updateRain = function () {
      var soll = !still() && !document.hidden && !root.classList.contains("contrast");
      if (soll && !running) { running = true; requestAnimationFrame(frame); }
      if (!soll) { running = false; ctx.clearRect(0, 0, W, H); }
    };
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", updateRain);
    document.addEventListener("mnemo:einstellungen", updateRain);
    resize(); updateRain();
  }

  // ===========================================================================
  // 6. Read aloud: reads title and content section by section (short pieces -- Chrome
  //    otherwise aborts very long texts after ~15 s) and highlights the section.
  //    Forms and code blocks are not spelled out.
  // ===========================================================================
  var readBtn = document.getElementById("btn-read");
  var synth = window.speechSynthesis;
  if (readBtn && (!synth || typeof SpeechSynthesisUtterance === "undefined")) {
    readBtn.hidden = true;
  } else if (readBtn) {
    var queue = [], current = null, reading = false;
    var sprechbar = function (el) {
      var c = el.cloneNode(true);
      Array.prototype.forEach.call(c.querySelectorAll("pre"), function (p) { p.textContent = " Codeblock siehe Bildschirm. "; });
      Array.prototype.forEach.call(c.querySelectorAll("[aria-hidden=true], .sr-only, input, select, textarea, button"), function (x) { x.remove(); });
      return c.textContent.replace(/\s+/g, " ").replace(/·/g, ",").trim();
    };
    var warteschlange = function () {
      var main = document.getElementById("inhalt"), q = [];
      main.querySelectorAll("h1, h2, h3, h4, p, li, blockquote, tr, .hinweis, .card, form.auftrag")
        .forEach(function (el) {
          if (el.closest("li, blockquote, .card") && el.closest("li, blockquote, .card") !== el) return;   // not twice
          var text = el.matches("form.auftrag") ? "Hier folgt das Auftragsformular." : sprechbar(el);
          if (text) q.push({ el: el, text: text });
        });
      return q;
    };
    var deutscheStimme = function () {
      var v = synth.getVoices();
      return v.find(function (x) { return /^de(-|_|$)/i.test(x.lang) && /premium|enhanced|neural/i.test(x.name); })
          || v.find(function (x) { return /^de(-|_|$)/i.test(x.lang); }) || null;
    };
    var markieren = function (el) {
      if (current) current.classList.remove("reading");
      current = el;
      if (el) { el.classList.add("reading"); el.scrollIntoView({ block: "center", behavior: still() ? "auto" : "smooth" }); }
    };
    var stop = function (msg) {
      reading = false; synth.cancel(); markieren(null);
      readBtn.setAttribute("aria-pressed", "false");
      readBtn.querySelector("span").textContent = "Vorlesen";
      if (msg) melden(msg);
    };
    var weiter = function () {
      if (!reading) return;
      var item = queue.shift();
      if (!item) return stop("Vorlesen beendet");
      markieren(item.el);
      var u = new SpeechSynthesisUtterance(item.text);
      u.lang = "de-DE"; var v = deutscheStimme(); if (v) u.voice = v;
      u.onend = weiter; u.onerror = function () { stop(); };
      synth.speak(u);
    };
    readBtn.addEventListener("click", function () {
      if (reading) return stop("Vorlesen gestoppt");
      synth.cancel(); queue = warteschlange(); reading = true;
      readBtn.setAttribute("aria-pressed", "true");
      readBtn.querySelector("span").textContent = "Stopp";
      weiter();
    });
    window.addEventListener("pagehide", function () { stop(); });
  }

  // ===========================================================================
  // 7. Confirmation before dangerous actions (delete) -- instead of onsubmit="",
  //    which the CSP (no inline script) would block.
  // ===========================================================================
  document.querySelectorAll("form[data-bestaetigen]").forEach(function (f) {
    f.addEventListener("submit", function (ev) {
      if (!window.confirm(f.getAttribute("data-bestaetigen"))) ev.preventDefault();
    });
  });

  // ===========================================================================
  // 8. Two-click map (ADR-0109): until the click not a single request goes to
  //    Google. The button is hidden without JavaScript (hidden) -- then only
  //    the normal link "In Google Maps öffnen" remains.
  // ===========================================================================
  document.querySelectorAll("[data-karte-src]").forEach(function (box) {
    var knopf = box.querySelector("[data-karte-laden]");
    if (!knopf) return;
    knopf.hidden = false;
    knopf.addEventListener("click", function () {
      var rahmen = document.createElement("iframe");
      rahmen.src = box.getAttribute("data-karte-src");
      rahmen.title = "Karte (Google Maps)";
      rahmen.loading = "lazy";
      rahmen.referrerPolicy = "no-referrer-when-downgrade";
      rahmen.className = "karte-rahmen";
      knopf.replaceWith(rahmen);
      melden("Karte geladen");
    });
  });
})();
