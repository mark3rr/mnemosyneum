#!/usr/bin/env python3
"""Token counter in front of Ollama: tokens per second, per day, per week, in total (ADR-0164).

Runs as container "ollama-zaehler" in the network namespace of the ollama
container (compose/ki/ollama.yml, network_mode "service:ollama"). Ollama itself
listens on 127.0.0.1:11435 there; this proxy takes over port 11434. So EVERY
caller -- host tools via localhost:11434, Open WebUI via ollama:11434, the image
bridge, the night shift, the webflyer agent -- passes through it without a
single address being changed.

Why a proxy: Ollama keeps no counters and logs no token numbers; the numbers
exist only in each answer (prompt_eval_count, eval_count, eval_duration in the
last NDJSON line of /api/chat and /api/generate, prompt_eval_count of /api/embed).
The proxy streams every answer through unchanged, chunk by chunk, and only
reads those fields along the way.

Writes (at most every 2 s, atomically) DATEN, default /daten/tokens.json:
  gesamt / tage[YYYY-MM-DD]: {"ein", "aus", "einbettung", "anfragen", "modelle": {name: {...}}}
  live: {"tok_s", "modell", "seit"} while a model is generating (rate of the last 3 s)
  letzte: {"tok_s", "modell", "aus", "zeit"} of the last finished generation
Read by scripts/jobs/system_stats.py for the dashboard.

Standard library only (python:3.12-alpine). Environment: ZIEL (127.0.0.1:11435),
PORT (11434), DATEN (/daten/tokens.json). Day buckets use local time
(/etc/localtime is mounted into the container).
"""
from __future__ import annotations

import collections
import datetime
import http.client
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# --- Configuration -----------------------------------------------------------
ZIEL_HOST, ZIEL_PORT = os.environ.get("ZIEL", "127.0.0.1:11435").split(":")
PORT = int(os.environ.get("PORT", "11434"))
DATEN = Path(os.environ.get("DATEN", "/daten/tokens.json"))
SCHREIB_ABSTAND = 2.0          # s; the dashboard polls every few seconds
LIVE_FENSTER = 3.0             # s of streamed tokens for the live rate
LIVE_MIN_TOKEN = 5             # fewer chunks give no meaningful rate yet
TAGE_BEHALTEN = 400            # daily history (a year and a bit)
ZIEL_TIMEOUT = 900             # s; long generations / model loading
ZAEHL_PFADE = ("/api/chat", "/api/generate", "/api/embed", "/api/embeddings")
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade",
       "proxy-authenticate", "proxy-authorization", "content-length"}


# --- Counters ----------------------------------------------------------------
class Zaehler:
    """All numbers in one place, one lock; persisted to DATEN."""

    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.d = json.loads(DATEN.read_text())
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("gesamt", {})
        self.d.setdefault("tage", {})
        self.live = collections.deque()       # (time, model) per streamed token chunk
        self.zuletzt_geschrieben = 0.0
        self.geaendert = False

    @staticmethod
    def _addieren(ziel: dict, modell: str, ein: int, aus: int, einbettung: int) -> None:
        for feld, wert in (("ein", ein), ("aus", aus), ("einbettung", einbettung), ("anfragen", 1)):
            ziel[feld] = ziel.get(feld, 0) + wert
        m = ziel.setdefault("modelle", {}).setdefault(modell or "?", {})
        for feld, wert in (("ein", ein), ("aus", aus), ("einbettung", einbettung), ("anfragen", 1)):
            m[feld] = m.get(feld, 0) + wert

    def fertig(self, modell: str, ein: int, aus: int, dauer_ns: int, einbettung: int = 0) -> None:
        """One finished request (generation or embedding)."""
        heute = datetime.date.today().isoformat()
        with self.lock:
            self._addieren(self.d["gesamt"], modell, ein, aus, einbettung)
            self._addieren(self.d["tage"].setdefault(heute, {}), modell, ein, aus, einbettung)
            if aus and dauer_ns:
                self.d["letzte"] = {"tok_s": round(aus / (dauer_ns / 1e9), 1), "modell": modell, "aus": aus,
                                    "zeit": int(time.time())}
            for alt in sorted(self.d["tage"])[:-TAGE_BEHALTEN]:
                del self.d["tage"][alt]
            self.geaendert = True
        self.schreiben()

    def token(self, modell: str) -> None:
        """One streamed generation chunk (= about one token) for the live rate."""
        jetzt = time.time()
        with self.lock:
            self.live.append((jetzt, modell))
        if jetzt - self.zuletzt_geschrieben > SCHREIB_ABSTAND:
            self.schreiben()

    def schreiben(self, erzwingen: bool = False) -> None:
        jetzt = time.time()
        with self.lock:
            while self.live and jetzt - self.live[0][0] > LIVE_FENSTER:
                self.live.popleft()
            if len(self.live) >= LIVE_MIN_TOKEN:
                # Tokens over the time they actually span -- dividing by the whole
                # window showed a third of the real rate in the first second of an
                # answer (tested 2026-12-06: 26 instead of ~73 tok/s).
                spanne = max(self.live[-1][0] - self.live[0][0], 0.2)
                self.d["live"] = {"tok_s": round((len(self.live) - 1) / spanne, 1), "modell": self.live[-1][1],
                                  "seit": int(jetzt)}
                self.geaendert = True
            elif self.d.pop("live", None) is not None:
                self.geaendert = True
            # At most every SCHREIB_ABSTAND; unwritten changes stay flagged and the
            # clock thread (_uhr) writes them on its next tick.
            if not erzwingen and (not self.geaendert or jetzt - self.zuletzt_geschrieben < SCHREIB_ABSTAND):
                return
            daten = json.dumps(self.d, ensure_ascii=False)
            self.zuletzt_geschrieben, self.geaendert = jetzt, False
        DATEN.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATEN.with_suffix(".tmp")
        tmp.write_text(daten)
        tmp.replace(DATEN)


ZAEHLER = Zaehler()


def _auswerten(pfad: str, obj: dict, modell_anfrage: str) -> None:
    """Count a finished answer object (last NDJSON line or whole JSON body)."""
    modell = obj.get("model") or modell_anfrage
    if pfad in ("/api/embed", "/api/embeddings"):
        ZAEHLER.fertig(modell, 0, 0, 0, einbettung=int(obj.get("prompt_eval_count") or 0))
    elif obj.get("done"):
        ZAEHLER.fertig(modell, int(obj.get("prompt_eval_count") or 0), int(obj.get("eval_count") or 0),
                       int(obj.get("eval_duration") or 0))


def _hat_text(obj: dict) -> bool:
    """A streamed chunk that carries generated text. "thinking" counts too:
    reasoning models stream it first, and eval_count includes it."""
    nachricht = obj.get("message") or {}
    return bool(nachricht.get("content") or nachricht.get("thinking") or obj.get("response") or obj.get("thinking"))


# --- Proxy -------------------------------------------------------------------
class Durchgang(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"     # keep-alive for Open WebUI and the host tools

    def log_message(self, fmt, *args):  # Ollama logs every request already
        pass

    def _weiter(self):
        laenge = int(self.headers.get("Content-Length") or 0)
        koerper = self.rfile.read(laenge) if laenge else None
        pfad = self.path.split("?")[0]
        modell = ""
        if koerper and pfad in ZAEHL_PFADE:
            try:
                modell = json.loads(koerper).get("model", "")
            except ValueError:
                pass
        kopf = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "host"}
        ziel = http.client.HTTPConnection(ZIEL_HOST, int(ZIEL_PORT), timeout=ZIEL_TIMEOUT)
        try:
            ziel.request(self.command, self.path, body=koerper, headers=kopf)
            antwort = ziel.getresponse()
        except OSError as exc:
            self.send_error(502, f"Ollama nicht erreichbar: {exc}")
            return
        self.send_response(antwort.status, antwort.reason)
        for k, v in antwort.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        stueckweise = antwort.getheader("Transfer-Encoding", "").lower() == "chunked" or \
            antwort.getheader("Content-Length") is None
        if stueckweise:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Content-Length", antwort.getheader("Content-Length"))
        self.end_headers()
        if self.command == "HEAD":
            ziel.close()
            return
        zaehlen = pfad in ZAEHL_PFADE and antwort.status == 200
        rest, ganz = b"", []
        try:
            while True:
                stueck = antwort.read1(65536) if stueckweise else antwort.read(65536)
                if not stueck:
                    break
                if stueckweise:
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(stueck), stueck))
                else:
                    self.wfile.write(stueck)
                self.wfile.flush()
                if zaehlen:
                    if stueckweise:              # NDJSON stream: one object per line
                        rest += stueck
                        *zeilen, rest = rest.split(b"\n")
                        for zeile in zeilen:
                            self._zeile(pfad, zeile, modell)
                    else:
                        ganz.append(stueck)
            if stueckweise:
                self.wfile.write(b"0\r\n\r\n")
            if zaehlen:
                if rest.strip():
                    self._zeile(pfad, rest, modell)
                if ganz:
                    self._zeile(pfad, b"".join(ganz), modell)
        except (BrokenPipeError, ConnectionResetError):
            pass                                  # the caller hung up (e.g. "stop" in the chat)
        finally:
            ziel.close()

    def _zeile(self, pfad: str, zeile: bytes, modell: str) -> None:
        try:
            obj = json.loads(zeile)
        except ValueError:
            return
        if not isinstance(obj, dict):
            return
        if obj.get("done") or pfad in ("/api/embed", "/api/embeddings"):
            _auswerten(pfad, obj, modell)
        elif _hat_text(obj):
            ZAEHLER.token(obj.get("model") or modell)

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_PATCH = _weiter


def _uhr():
    """Clears the live rate after a generation ends (no more chunks arrive)."""
    while True:
        time.sleep(SCHREIB_ABSTAND)
        try:
            ZAEHLER.schreiben()
        except OSError:
            pass


def main() -> None:
    threading.Thread(target=_uhr, daemon=True).start()
    ZAEHLER.schreiben(erzwingen=True)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Durchgang)
    server.daemon_threads = True
    print(f"ollama-zaehler: :{PORT} -> {ZIEL_HOST}:{ZIEL_PORT}, Daten {DATEN}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
