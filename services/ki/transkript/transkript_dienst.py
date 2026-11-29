#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- host transcript service (YouTube/media -> text via Whisper)
# -----------------------------------------------------------------------------
# File  : services/ki/transkript/transkript_dienst.py
# Purpose: small HTTP service that returns a transcript for a media URL (mainly
#         YouTube). Audio is fetched via yt-dlp and transcribed locally with
#         faster-whisper. The YouTube curator of the knowledge
#         pipeline (n8n, workflows/Knowledge-Curator-YouTube-V1.json) calls
#         this service, because the n8n container has neither yt-dlp/ffmpeg nor
#         Whisper. Pattern like scripts/jobs/job_api.py / the wake word
#         recorder (standalone host service behind a fixed port).
# Runs  : systemd unit mnemo-transkript.service, user mnemo-transkript
#         (own unprivileged user -- third-party data isolation), on
#         0.0.0.0:5072. n8n reaches it via host.docker.internal:5072
#         (extra_hosts in compose/ki/ollama.yml, sprint 040).
# Deps  : yt-dlp, ffmpeg (in PATH), Python package faster-whisper; Whisper model
#         "small" in the HF cache (HF_HOME). See docs/wiki/03-wissenssystem/
#         curatoren.md and docs/wiki/04-betrieb/ (YouTube transcript service).
# ADR   : ADR-0020/0021 (neutral controller, interchangeable curators),
#         global rule "isolate third-party data strictly".
#
# Third-party data isolation (central decision of this file):
#   * The downloaded audio is third-party content. It only lives temporarily
#     in its own work directory and is deleted IMMEDIATELY after
#     transcribing (finally block) -- nothing raw stays behind,
#     ends up in logs, Git or the package. Only URL host and length are logged,
#     never audio or full text.
#   * The service runs under its own unprivileged user in a
#     hardened unit (NoNewPrivileges, ProtectSystem, PrivateTmp, ...).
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

# --- Section 1: configuration ------------------------------------------------
HOST = "0.0.0.0"            # reachable from containers via host.docker.internal
PORT = 5072
MODELL_STD = os.environ.get("TRANSKRIPT_MODELL", "small")   # like WHISPER_MODEL
MAX_DAUER_S = int(os.environ.get("TRANSKRIPT_MAX_DAUER_S", "5400"))  # 90 min cap
YTDLP = shutil.which("yt-dlp")
FFMPEG = shutil.which("ffmpeg")

# The faster-whisper model is loaded once on first need and kept
# (loading costs seconds; reloading per request would be wasteful).
_MODELL_CACHE: dict = {}


def _log(*teile) -> None:
    """Knappes Log auf stderr -- bewusst OHNE Transkriptinhalt (Fremddaten)."""
    print("[transkript]", *teile, file=sys.stderr, flush=True)


# --- Section 2: URL check ----------------------------------------------------
# Only http(s). No localhost/private target address -- otherwise the service loads
# arbitrary internal resources on request (SSRF). For home use the
# scheme and host check suffices; yt-dlp does the actual media detection.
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


# --- Section 3: fetch audio + transcribe -------------------------------------
def _audio_laden(url: str, arbeit: str) -> str:
    """Downloads the best audio track to <arbeit>/audio.* and returns the path.
    No playlist download, no cache -- every audio is throwaway third-party data."""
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
        from faster_whisper import WhisperModel          # import only here
        kerne = max(2, (os.cpu_count() or 4) // 2)
        _MODELL_CACHE[name] = WhisperModel(
            name, device="cpu", compute_type="int8", cpu_threads=kerne)
    return _MODELL_CACHE[name]


def _absaetze(stuecke: list[str]) -> str:
    """Segment-Texte zu lesbaren Absaetzen verbinden (einfacher Join)."""
    text = " ".join(s.strip() for s in stuecke if s and s.strip())
    return re.sub(r"\s+", " ", text).strip()


def transkribieren(url: str, modell: str) -> dict:
    """Full flow: fetch audio -> Whisper -> delete audio -> transcript.
    The work directory (incl. raw audio) is ALWAYS removed."""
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
        # Third-party data isolation: raw audio gone immediately, come what may.
        shutil.rmtree(arbeit, ignore_errors=True)


# --- Section 4: HTTP interface -----------------------------------------------
class Handler(BaseHTTPRequestHandler):
    # Suppress http.server's access log; we log briefly ourselves.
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
        except Exception as e:  # noqa: BLE001 -- return cleanly as 500
            self._json(500, {"fehler": f"Transkription fehlgeschlagen: {e}"})
            return
        _log("fertig", host, f"{erg['zeichen']} Zeichen", f"{time.time()-t0:.0f}s")
        self._json(200, erg)


# --- Section 5: start --------------------------------------------------------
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
