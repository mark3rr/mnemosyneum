#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- Host-Transkript-Dienst (YouTube/Medien -> Text via Whisper)
# -----------------------------------------------------------------------------
# Datei : services/ki/transkript/transkript_dienst.py
# Zweck : Kleiner HTTP-Dienst, der zu einer Medien-URL (vor allem YouTube) ein
#         Transkript liefert. Audio wird per yt-dlp geholt und lokal mit
#         faster-whisper transkribiert. Der YouTube-Curator der Wissens-
#         Pipeline (n8n, workflows/Knowledge-Curator-YouTube-V1.json) ruft
#         diesen Dienst, weil der n8n-Container weder yt-dlp/ffmpeg noch
#         Whisper hat. Muster wie scripts/jobs/job_api.py / der Wakeword-
#         recorder (eigenstaendiger Host-Dienst hinter einem festen Port).
# Lauf  : systemd-Unit mnemo-transkript.service, Benutzer mnemo-transkript
#         (eigener, unprivilegierter Benutzer -- Fremddaten-Kapselung), auf
#         0.0.0.0:5072. n8n erreicht ihn ueber host.docker.internal:5072
#         (extra_hosts in compose/ki/ollama.yml, Sprint 040).
# Abh.  : yt-dlp, ffmpeg (im PATH), Python-Paket faster-whisper; Whisper-Modell
#         "small" im HF-Cache (HF_HOME). Siehe docs/wiki/03-wissenssystem/
#         curatoren.md und docs/wiki/04-betrieb/ (YouTube-Transkript-Dienst).
# ADR   : ADR-0020/0021 (neutraler Controller, austauschbare Curatoren),
#         globale Regel "Fremde Daten strikt abkapseln".
#
# Fremddaten-Kapselung (zentrale Entscheidung dieser Datei):
#   * Das heruntergeladene Audio ist Drittinhalt. Es liegt nur voruebergehend
#     in einem eigenen Arbeitsverzeichnis und wird SOFORT nach dem
#     Transkribieren geloescht (finally-Block) -- nichts Rohes bleibt liegen,
#     landet in Logs, Git oder Paket. Geloggt werden nur URL-Host und Laenge,
#     nie Audio oder Volltext.
#   * Der Dienst laeuft unter eigenem, unprivilegiertem Benutzer in einer
#     gehaerteten Unit (NoNewPrivileges, ProtectSystem, PrivateTmp, ...).
# =============================================================================

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# --- Abschnitt 1: Konfiguration ---------------------------------------------
HOST = "0.0.0.0"            # von Containern via host.docker.internal erreichbar
PORT = 5072
MODELL_STD = os.environ.get("TRANSKRIPT_MODELL", "small")   # wie WHISPER_MODEL
MAX_DAUER_S = int(os.environ.get("TRANSKRIPT_MAX_DAUER_S", "5400"))  # 90 min Deckel
YTDLP = shutil.which("yt-dlp")
FFMPEG = shutil.which("ffmpeg")

# faster-whisper-Modell wird einmalig beim ersten Bedarf geladen und behalten
# (Laden kostet Sekunden; pro Anfrage neu laden waere Verschwendung).
_MODELL_CACHE: dict = {}


def _log(*teile) -> None:
    """Knappes Log auf stderr -- bewusst OHNE Transkriptinhalt (Fremddaten)."""
    print("[transkript]", *teile, file=sys.stderr, flush=True)


# --- Abschnitt 2: URL-Pruefung ----------------------------------------------
# Nur http(s). Kein localhost/private Zieladresse -- der Dienst laedt sonst auf
# Zuruf beliebige interne Ressourcen (SSRF). Fuer den Hausgebrauch reicht die
# Scheme- und Host-Pruefung; die eigentliche Medien-Erkennung macht yt-dlp.
_PRIVAT = re.compile(
    r"^(localhost|127\.|0\.0\.0\.0|10\.|192\.168\.|169\.254\.|"
    r"172\.(1[6-9]|2\d|3[01])\.|\[::1\]|host\.docker\.internal)", re.I)


def url_ok(url: str) -> tuple[bool, str]:
    try:
        p = urlparse(url)
    except Exception:
        return False, "URL nicht lesbar"
    if p.scheme not in ("http", "https"):
        return False, "nur http(s)-URLs erlaubt"
    if not p.hostname:
        return False, "kein Host in der URL"
    if _PRIVAT.match(p.hostname):
        return False, "interne/lokale Adressen sind nicht erlaubt"
    return True, ""


# --- Abschnitt 3: Audio holen + transkribieren ------------------------------
def _audio_laden(url: str, arbeit: str) -> str:
    """Laedt die beste Audiospur nach <arbeit>/audio.* und gibt den Pfad zurueck.
    Kein Playlist-Download, kein Cache -- jedes Audio ist Wegwerf-Fremddaten."""
    vorlage = os.path.join(arbeit, "audio.%(ext)s")
    cmd = [YTDLP, "-f", "bestaudio/best", "--no-playlist", "--no-cache-dir",
           "--no-progress", "--quiet", "--max-filesize", "300M",
           "-o", vorlage, "--", url]
    subprocess.run(cmd, check=True, timeout=600,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    treffer = [f for f in os.listdir(arbeit) if f.startswith("audio.")]
    if not treffer:
        raise RuntimeError("yt-dlp lieferte keine Audiodatei")
    return os.path.join(arbeit, treffer[0])


def _modell(name: str):
    """Laedt das faster-whisper-Modell (CPU, int8) einmalig und merkt es sich."""
    if name not in _MODELL_CACHE:
        from faster_whisper import WhisperModel          # erst hier importieren
        kerne = max(2, (os.cpu_count() or 4) // 2)
        _MODELL_CACHE[name] = WhisperModel(
            name, device="cpu", compute_type="int8", cpu_threads=kerne)
    return _MODELL_CACHE[name]


def _absaetze(stuecke: list[str]) -> str:
    """Segment-Texte zu lesbaren Absaetzen verbinden (einfacher Join)."""
    text = " ".join(s.strip() for s in stuecke if s and s.strip())
    return re.sub(r"\s+", " ", text).strip()


def transkribieren(url: str, modell: str) -> dict:
    """Vollablauf: Audio holen -> Whisper -> Audio loeschen -> Transkript.
    Das Arbeitsverzeichnis (inkl. Roh-Audio) wird IMMER wieder entfernt."""
    arbeit = tempfile.mkdtemp(prefix="transkript_")
    try:
        audio = _audio_laden(url, arbeit)
        wm = _modell(modell)
        segmente, info = wm.transcribe(audio, vad_filter=True, beam_size=1)
        teile = [seg.text for seg in segmente]
        dauer = int(info.duration or 0)
        if dauer and dauer > MAX_DAUER_S:
            _log("Hinweis: Medium laenger als Deckel", f"{dauer}s")
        text = _absaetze(teile)
        return {
            "text": text,
            "zeichen": len(text),
            "dauer": f"{dauer // 60}:{dauer % 60:02d} min",
            "sprache": info.language,
            "methode": f"Whisper {modell} ({info.language})",
        }
    finally:
        # Fremddaten-Kapselung: Roh-Audio sofort weg, komme was wolle.
        shutil.rmtree(arbeit, ignore_errors=True)


# --- Abschnitt 4: HTTP-Schnittstelle ----------------------------------------
class Handler(BaseHTTPRequestHandler):
    # Zugriffslog des http.server unterdruecken; wir loggen selbst knapp.
    def log_message(self, *_a):  # noqa: D401
        pass

    def _json(self, code: int, obj: dict) -> None:
        roh = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def do_GET(self) -> None:
        teile = urlparse(self.path)
        if teile.path == "/health":
            self._json(200, {"status": "ok", "yt_dlp": bool(YTDLP),
                             "ffmpeg": bool(FFMPEG), "modell_geladen": list(_MODELL_CACHE)})
            return
        if teile.path != "/transkript":
            self._json(404, {"fehler": "unbekannter Pfad"})
            return

        q = parse_qs(teile.query)
        url = (q.get("url") or [""])[0].strip()
        modell = (q.get("modell") or [MODELL_STD])[0].strip() or MODELL_STD

        if not YTDLP or not FFMPEG:
            self._json(503, {"fehler": "yt-dlp/ffmpeg auf dem Host nicht verfuegbar"})
            return
        ok, grund = url_ok(url)
        if not ok:
            self._json(400, {"fehler": grund})
            return

        host = urlparse(url).hostname
        _log("Anfrage", host, "modell", modell)
        t0 = time.time()
        try:
            erg = transkribieren(url, modell)
        except subprocess.TimeoutExpired:
            self._json(504, {"fehler": "Zeitueberschreitung beim Audio-Download"})
            return
        except subprocess.CalledProcessError as e:
            msg = (e.stderr or b"").decode("utf-8", "replace")[:200]
            self._json(502, {"fehler": "Audio-Download fehlgeschlagen", "detail": msg})
            return
        except Exception as e:  # noqa: BLE001 -- sauber als 500 zurueckgeben
            self._json(500, {"fehler": f"Transkription fehlgeschlagen: {e}"})
            return
        _log("fertig", host, f"{erg['zeichen']} Zeichen", f"{time.time()-t0:.0f}s")
        self._json(200, erg)


# --- Abschnitt 5: Start ------------------------------------------------------
def main() -> None:
    if not YTDLP or not FFMPEG:
        _log("WARNUNG: yt-dlp oder ffmpeg fehlt -- Anfragen scheitern mit 503")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    _log(f"laeuft auf {HOST}:{PORT} (Modell-Standard: {MODELL_STD})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
