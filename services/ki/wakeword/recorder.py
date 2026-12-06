#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- wake word recording page (record your own wake words)
# -----------------------------------------------------------------------------
# File   : services/ki/wakeword/recorder.py (rolled out to generated/wakeword/ by the installer)
# Purpose: a small web page for the home network where anyone records a wake word via
#         phone/browser. Each clip is stored as 16 kHz mono WAV
#         under samples_real/<wort>/<person>/, so the wake word model becomes more
#         robust with REAL voices + real rooms -- and so later anyone
#         can train their OWN wake word (free word field).
#         Second mode "Negativ-Beispiel": normal talk/everyday noises
#         (NOT the wake word) land under samples_real_negativ/<person>/ and
#         go into training as negative data -- this reduces false triggers
#         ("springt zu oft an"), because the model learns to ignore exactly these
#         household noises.
# Runs   : standalone on 0.0.0.0:5071, the Caddy proxy serves it under
#         https://<server>:1443/nemo-sammeln/ (HTTPS needed for the microphone).
# Start  : nohup python3 recorder.py > recorder.log 2>&1 &   (stdlib + ffmpeg only)
# Note   : home network/VPN only. No password protection (deliberate). Only audio
#         lands in the training folder, nothing sensitive.
# =============================================================================
import json, re, subprocess, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE = Path("/Mnemosyneum/generated/wakeword")
ZIEL = BASE / "samples_real"          # samples_real/<wort>/<person>/*.wav  (positives)
# Negative examples: normal talk/everyday noises that are NOT the wake word.
# They reduce false triggers ("springt zu oft an"), because the model learns
# to ignore exactly THESE household/voice noises. Deliberately WITHOUT a word folder
# (a negative belongs to no particular wake word): samples_real_negativ/<person>/
ZIEL_NEG = BASE / "samples_real_negativ"
TMP = BASE / "recorder_tmp"
ZIEL.mkdir(exist_ok=True); ZIEL_NEG.mkdir(exist_ok=True); TMP.mkdir(exist_ok=True)
PORT = 5071
MAX_BYTES = 8 * 1024 * 1024


def _slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", (text or "").strip().lower())[:40].strip("_")
    return s or fallback


def _ziel_dir(wort: str, person: str) -> Path:
    d = ZIEL / _slug(wort, "nemo") / _slug(person, "familie")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _count(d: Path) -> int:
    return len(list(d.glob("*.wav")))


def _gesamt(wort: str) -> int:
    w = ZIEL / _slug(wort, "nemo")
    return sum(_count(p) for p in w.glob("*")) if w.exists() else 0


# --- Negative examples (without word folder) ---------------------------------
def _ziel_neg_dir(person: str) -> Path:
    d = ZIEL_NEG / _slug(person, "familie")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _gesamt_neg() -> int:
    return sum(_count(p) for p in ZIEL_NEG.glob("*")) if ZIEL_NEG.exists() else 0


# --- The page (self-contained, commented) ------------------------------------
SEITE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weckwort einsprechen</title>
<style>
  :root{--bg:#060912;--fg:#e6ecff;--muted:#8593b8;--card:#101a30;--border:#2a3858;--accent:#48e0ff;--accent-fg:#04121a;--ok:#4ade80;--rec:#fb7185;}
  *{box-sizing:border-box} body{margin:0 auto;max-width:560px;padding:18px 16px 60px;background:var(--bg);color:var(--fg);
    font-family:-apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif}
  h1{font-size:1.3rem;margin:4px 0} .sub{color:var(--muted);font-size:.9rem;line-height:1.5;margin:0 0 16px}
  .card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:16px;margin-bottom:16px}
  label{display:block;font-size:.85rem;color:var(--muted);margin:0 0 6px}
  input{width:100%;padding:11px 12px;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--fg);font-size:1rem}
  .reihe{display:flex;gap:10px} .reihe>div{flex:1}
  .knopf{width:100%;padding:26px;border:none;border-radius:16px;background:var(--accent);color:var(--accent-fg);
    font-size:1.2rem;font-weight:700;cursor:pointer;touch-action:none;user-select:none}
  .knopf.rec{background:var(--rec);color:#fff}
  .zaehler{font-size:2.2rem;font-weight:800;text-align:center;margin:6px 0} .zaehler small{font-size:.9rem;color:var(--muted);font-weight:500}
  .hint{font-size:.82rem;color:var(--muted);line-height:1.5;margin-top:10px}
  .ok{color:var(--ok)} .warn{color:var(--rec)} b.wort{color:var(--accent)}
  .pegel{height:8px;background:var(--bg);border-radius:999px;overflow:hidden;margin:12px 0} .pegel>div{height:100%;width:0;background:var(--accent);transition:width .06s}
  /* Modus-Umschalter: segmentierte, große Knöpfe (watch-/handyfreundlich) */
  .modus{display:flex;gap:8px;margin-bottom:16px}
  .modus button{flex:1;padding:14px 8px;border-radius:12px;border:1px solid var(--border);background:var(--card);
    color:var(--muted);font-size:1rem;font-weight:600;cursor:pointer}
  .modus button.aktiv{background:var(--accent);color:var(--accent-fg);border-color:var(--accent)}
  body.neg{--accent:#f4b942;--accent-fg:#1a1203}  /* Negativ-Modus: andere Farbe, nicht zu verwechseln */
</style></head><body>
  <h1 id="titel">Weckwort einsprechen 🎙️</h1>
  <p class="sub" id="einfuehrung">Sprich ein Weckwort ein paar Dutzend Mal ein — verschiedene Personen, Abstände und Tonlagen.
    Je mehr echte Beispiele, desto zuverlässiger erkennt das Mnemosyneum es. So kann sich später auch jede*r ein
    <b>eigenes</b> Weckwort antrainieren.</p>

  <!-- Umschalter: Weckwort (Positiv) vs. Negativ-Beispiel -->
  <div class="modus">
    <button id="modusPos" class="aktiv" type="button">🎙️ Weckwort</button>
    <button id="modusNeg" type="button">🗣️ Negativ-Beispiel</button>
  </div>

  <div class="card">
    <div class="reihe">
      <div id="wortFeld"><label for="wort">Weckwort</label><input id="wort" value="Nemo" autocomplete="off"></div>
      <div><label for="person">Wer spricht?</label><input id="person" placeholder="z. B. Vorname" autocomplete="off"></div>
    </div>
  </div>

  <div class="card">
    <div class="zaehler"><span id="n">0</span> <small id="zaehlerText">von dir · <span id="ng">0</span> für „<b class="wort" id="wortAnzeige">Nemo</b>" gesamt</small></div>
    <div class="pegel"><div id="pegel"></div></div>
    <button class="knopf" id="rec">🎤 Gedrückt halten und Wort sagen</button>
    <div class="hint" id="status">Knopf drücken, das Weckwort <b>einmal</b> deutlich sagen, loslassen. Ruhige Umgebung hilft.</div>
  </div>

  <div class="card"><div class="hint" id="tipp">Nimm gern <b>20–50</b> pro Person auf, auch mal leiser/lauter, näher/weiter.
    Fertig? Seite schließen — alles ist gespeichert. Audio bleibt im Haus und geht nur ins Training.</div></div>

<script>
  "use strict";
  var $=function(i){return document.getElementById(i)};
  var recBtn=$("rec"),statusEl=$("status"),nEl=$("n"),ngEl=$("ng"),pegel=$("pegel"),wortAnzeige=$("wortAnzeige");
  var wort=$("wort"),person=$("person");
  var stream=null,mediaRec=null,chunks=[],mime="",audioCtx=null,analyser=null,pegelTimer=null;
  var modus="pos";   // "pos" = Weckwort, "neg" = Negativ-Beispiel
  try{ wort.value=localStorage.getItem("wwWort")||"Nemo"; person.value=localStorage.getItem("wwPerson")||"";
       modus=localStorage.getItem("wwModus")||"pos"; }catch(e){}
  function merken(){ try{localStorage.setItem("wwWort",wort.value);localStorage.setItem("wwPerson",person.value);
       localStorage.setItem("wwModus",modus);}catch(e){} }
  wort.addEventListener("input",function(){ wortAnzeige.textContent=wort.value||"Nemo"; });
  [wort,person].forEach(function(el){ el.addEventListener("change",function(){ merken(); ladeStand(); }); });

  // --- Modus-Umschaltung: Oberfläche an Positiv/Negativ anpassen -------------
  function setModus(m){ modus=m; merken();
    var neg=(m==="neg");
    document.body.classList.toggle("neg",neg);
    $("modusPos").classList.toggle("aktiv",!neg); $("modusNeg").classList.toggle("aktiv",neg);
    $("wortFeld").style.display=neg?"none":"";   // Negativ gehört zu keinem Wort
    $("titel").textContent=neg?"Negativ-Beispiel aufnehmen 🗣️":"Weckwort einsprechen 🎙️";
    $("einfuehrung").innerHTML=neg
      ? "Rede einfach <b>irgendetwas Normales</b> — nur <b>nicht</b> das Weckwort: ein paar Sätze, vorlesen, plaudern, auch TV/Küchengeräusche. Das bringt dem Mnemosyneum bei, solche Alltagsgeräusche zu <b>ignorieren</b>, damit es seltener fälschlich anspringt."
      : "Sprich ein Weckwort ein paar Dutzend Mal ein — verschiedene Personen, Abstände und Tonlagen. Je mehr echte Beispiele, desto zuverlässiger erkennt das Mnemosyneum es. So kann sich später auch jede*r ein <b>eigenes</b> Weckwort antrainieren.";
    recBtn.textContent=neg?"🎤 Gedrückt halten und reden (ruhig ein paar Sekunden)":"🎤 Gedrückt halten und Wort sagen";
    statusEl.innerHTML=neg?"Knopf drücken, <b>ein paar Sekunden normal reden</b> (nicht das Weckwort), loslassen."
                          :"Knopf drücken, das Weckwort <b>einmal</b> deutlich sagen, loslassen. Ruhige Umgebung hilft.";
    $("tipp").innerHTML=neg?"Nimm gern <b>10–30</b> solcher Schnipsel auf, verschiedene Personen und Geräusche. Audio bleibt im Haus und geht nur ins Training."
                           :"Nimm gern <b>20–50</b> pro Person auf, auch mal leiser/lauter, näher/weiter. Fertig? Seite schließen — alles ist gespeichert. Audio bleibt im Haus und geht nur ins Training.";
    ladeStand();
  }
  $("modusPos").addEventListener("click",function(){ setModus("pos"); });
  $("modusNeg").addEventListener("click",function(){ setModus("neg"); });

  function mikro(){ if(stream)return Promise.resolve(stream);
    return navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
      .then(function(s){ stream=s; audioCtx=new (window.AudioContext||window.webkitAudioContext)();
        var src=audioCtx.createMediaStreamSource(s); analyser=audioCtx.createAnalyser(); analyser.fftSize=256; src.connect(analyser); return s; }); }
  function besterMime(){ var k=["audio/webm;codecs=opus","audio/webm","audio/mp4","audio/ogg;codecs=opus"];
    for(var i=0;i<k.length;i++){ if(window.MediaRecorder&&MediaRecorder.isTypeSupported(k[i]))return k[i]; } return ""; }
  function pegelAn(){ var buf=new Uint8Array(analyser.frequencyBinCount); pegelTimer=setInterval(function(){ analyser.getByteTimeDomainData(buf);
    var max=0; for(var i=0;i<buf.length;i++){ var v=Math.abs(buf[i]-128); if(v>max)max=v; } pegel.style.width=Math.min(100,max/128*180)+"%"; },60); }
  function pegelAus(){ clearInterval(pegelTimer); pegel.style.width="0"; }

  function start(ev){ ev.preventDefault(); if(mediaRec&&mediaRec.state==="recording")return; merken();
    mikro().then(function(){ if(audioCtx&&audioCtx.state==="suspended")audioCtx.resume();
      mime=besterMime(); chunks=[]; mediaRec=new MediaRecorder(stream,mime?{mimeType:mime}:undefined);
      mediaRec.ondataavailable=function(e){ if(e.data&&e.data.size)chunks.push(e.data); };
      mediaRec.onstop=hochladen; mediaRec.start();
      recBtn.classList.add("rec"); recBtn.textContent="● Aufnahme … jetzt sagen"; pegelAn();
    }).catch(function(e){ statusEl.innerHTML='<span class="warn">Kein Mikrofon-Zugriff: '+e.message+'</span>'; }); }
  function stop(ev){ if(ev)ev.preventDefault(); if(mediaRec&&mediaRec.state==="recording")mediaRec.stop();
    recBtn.classList.remove("rec"); recBtn.textContent="🎤 Gedrückt halten und Wort sagen"; pegelAus(); }

  function params(){ return "modus="+modus+"&wort="+encodeURIComponent(wort.value||"Nemo")
      +"&person="+encodeURIComponent(person.value||"familie"); }
  // Zählerzeile je nach Modus (Negativ gehört zu keinem Wort)
  function zaehlerAktualisieren(person_n,gesamt){ nEl.textContent=person_n;
    $("zaehlerText").innerHTML=(modus==="neg")
      ? "von dir · <span id=\\"ng\\">"+gesamt+"</span> Negativ-Aufnahmen gesamt"
      : "von dir · <span id=\\"ng\\">"+gesamt+"</span> für „<b class=\\"wort\\">"+(wort.value||"Nemo")+"</b>“ gesamt"; }
  function hochladen(){ var blob=new Blob(chunks,{type:mime||"audio/webm"});
    if(blob.size<800){ statusEl.innerHTML='<span class="warn">Zu kurz – etwas länger halten.</span>'; return; }
    statusEl.textContent="Speichere …";
    fetch("upload?"+params()+"&mime="+encodeURIComponent(mime),{method:"POST",body:blob})
      .then(function(r){return r.json();}).then(function(j){ if(!j.ok)throw new Error(j.error||"Fehler");
        zaehlerAktualisieren(j.person,j.gesamt);
        statusEl.innerHTML='<span class="ok">Gespeichert ✓</span> – nächstes bitte.'; })
      .catch(function(e){ statusEl.innerHTML='<span class="warn">Fehler: '+e.message+'</span>'; }); }
  function ladeStand(){ fetch("status?"+params()).then(function(r){return r.json();})
    .then(function(j){ zaehlerAktualisieren(j.person,j.gesamt); }).catch(function(){}); }

  recBtn.addEventListener("pointerdown",start); recBtn.addEventListener("pointerup",stop);
  recBtn.addEventListener("pointerleave",stop); recBtn.addEventListener("pointercancel",stop);
  wortAnzeige.textContent=wort.value||"Nemo"; setModus(modus);
</script>
</body></html>"""


# Back/start button as on the other Mnemosyneum pages (shared
# snippet). On the app origin (:1443) it hides itself and loads the
# tab bar, otherwise it shows the floating "Start" button.
try:
    _home = Path("/Mnemosyneum/services/system/mnemo-tools/shared/home-button.html").read_text()
    SEITE = SEITE.replace("</body>", _home + "\n</body>")
except OSError:
    pass


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def log_message(self, *a):
        pass

    def _q(self, name, default):
        return (parse_qs(urlparse(self.path).query).get(name) or [default])[0]

    def do_GET(self):
        p = self.path.split("?", 1)[0].rstrip("/")
        if p in ("", "/"):
            b = SEITE.encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if p == "/status":
            person = self._q("person", "familie")
            if self._q("modus", "pos") == "neg":
                return self._json(200, {"ok": True, "person": _count(_ziel_neg_dir(person)), "gesamt": _gesamt_neg()})
            wort = self._q("wort", "Nemo")
            return self._json(200, {"ok": True, "person": _count(_ziel_dir(wort, person)), "gesamt": _gesamt(wort)})
        self._json(404, {"ok": False, "error": "unbekannt"})

    def do_POST(self):
        if self.path.split("?", 1)[0].rstrip("/") != "/upload":
            return self._json(404, {"ok": False, "error": "unbekannt"})
        laenge = int(self.headers.get("Content-Length") or 0)
        if laenge <= 0 or laenge > MAX_BYTES:
            return self._json(413, {"ok": False, "error": "Audio fehlt oder zu groß"})
        roh = self.rfile.read(laenge)
        person = self._q("person", "familie")
        negativ = self._q("modus", "pos") == "neg"
        wort = self._q("wort", "Nemo")
        d = _ziel_neg_dir(person) if negativ else _ziel_dir(wort, person)
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time()*1000) % 1000:03d}"
        tmp = TMP / f"{stamp}.bin"; tmp.write_bytes(roh)
        ziel = d / f"{stamp}.wav"
        # ffmpeg -> 16 kHz mono WAV, exactly the microWakeWord training format.
        r = subprocess.run(["ffmpeg", "-y", "-i", str(tmp), "-ac", "1", "-ar", "16000",
                            "-sample_fmt", "s16", str(ziel)], capture_output=True)
        tmp.unlink(missing_ok=True)
        if r.returncode != 0 or not ziel.exists():
            return self._json(500, {"ok": False, "error": "Umwandlung fehlgeschlagen"})
        gesamt = _gesamt_neg() if negativ else _gesamt(wort)
        return self._json(200, {"ok": True, "person": _count(d), "gesamt": gesamt})


if __name__ == "__main__":
    print(f"Wake-Word-Recorder auf 0.0.0.0:{PORT} -> {ZIEL}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
