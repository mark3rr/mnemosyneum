#!/usr/bin/env python3
"""Mnemosyneum Ask API (ADR-0042/ADR-0045, Sprint 012/013).

The "Universal Interface Layer" (Aufgabe 7): a thin HTTP wrapper around
core.py's search()/answer(), for callers that cannot import Python
modules directly -- Home Assistant's conversation agent (ADR-0043),
Apple Watch Shortcuts, and a future Alexa bridge (ADR-0039's design).
Open WebUI still uses core.py in-process (its own Filter function,
ADR-0037); `mnemo` still calls core.py directly on the host. This
server exists only for genuinely out-of-process callers -- not a
second retrieval implementation, the exact same core.py underneath
every one of them.

Sprint 013 hardening (ADR-0045): per-client API keys (not one shared
secret), rate limiting, request IDs, structured JSON logging and
errors, a real dependency-checking health endpoint, and a versioned
API surface (/v1/...). Still stdlib-only (http.server), matching
core.py's/tts_server.py's dependency-minimalism -- a production HTTP
framework was considered and rejected as unnecessary weight for this
server's actual traffic (a handful of home-network clients, not a
public API).
"""
from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import core
from rag import sprachbefehle
from rag import vorlesen

# --- Konfiguration -----------------------------------------------------------
HOST = "0.0.0.0"
PORT = 5060
API_VERSION = "v1"

CLIENTS_FILE = core.REPO_ROOT / "config" / "mnemo" / "api-clients.json"
LOG_FILE = core.REPO_ROOT / "generated" / "reports" / "ask-api.log"
# ADR-0208: marker so the night shift knows the terminal/voice/Assist is in use
# (those questions go through this Ask API, not Open WebUI). Its mtime = last
# question; bedingungen.py pauses the shift while it is recent.
AKTIVITAET_FILE = core.REPO_ROOT / "generated" / "reports" / "last-ask-activity"
DEFAULT_RATE_LIMIT_PER_MINUTE = 60


def _markiere_aktivitaet() -> None:
    """Touch the activity marker (mtime); content is irrelevant, no text stored."""
    try:
        AKTIVITAET_FILE.parent.mkdir(parents=True, exist_ok=True)
        AKTIVITAET_FILE.touch()
    except OSError:
        pass

# Bound on 0.0.0.0 so Home Assistant's/an Alexa bridge's container can
# reach it -- that also means every other device on the LAN can reach
# it, so a per-client key is required on every request (Aufgabe 9: an
# unauthenticated retrieval/answer endpoint reachable from the whole
# LAN would be a real gap, not a hypothetical one). Same secrets
# convention as Home Assistant's secrets.yaml: a local, gitignored
# file, never in the repository.


# --- API-Clients, Privat-Freigabe, Rate-Limit, Protokoll ---------------------
def _load_clients() -> dict:
    if not CLIENTS_FILE.exists():
        return {}
    return json.loads(CLIENTS_FILE.read_text())


_CLIENTS = _load_clients()
_KEY_TO_CLIENT_ID = {c["key"]: client_id for client_id, c in _CLIENTS.items() if c.get("enabled", True)}
_CLIENTS_STAND = CLIENTS_FILE.stat().st_mtime_ns if CLIENTS_FILE.exists() else 0


def _clients_auffrischen() -> None:
    """A permission withdrawn on the page "Datenschutz" (ADR-0221) must count from the next
    question on, without a restart. An unreadable file keeps the last good state."""
    global _CLIENTS, _KEY_TO_CLIENT_ID, _CLIENTS_STAND
    try:
        stand = CLIENTS_FILE.stat().st_mtime_ns
        if stand != _CLIENTS_STAND:
            neu = _load_clients()
            _KEY_TO_CLIENT_ID = {c["key"]: cid for cid, c in neu.items() if c.get("enabled", True)}
            _CLIENTS, _CLIENTS_STAND = neu, stand
    except (OSError, ValueError, KeyError) as exc:
        sys.stderr.write(f"[ask-api] api-clients.json: {type(exc).__name__}\n")



def _nur_fragen(client_id: str | None) -> bool:
    """"nur_fragen": true in api-clients.json: this client gets answers and nothing else -- no
    custom commands (they start programs), no shopping list or recipes read out. For ways that
    several people use, such as the Telegram bot (ADR-0187)."""
    return _CLIENTS.get(client_id or "", {}).get("nur_fragen") is True


# Speaks into a room, but comes in through another device's access (the voice satellite over the
# relay, see _RAUM_MARKE in jobs/job_api.py). What that access may see does not count for it.
RAUM_GERAETE = {"mnemo-voice"}


def _client_may_see_private(client_id: str | None, geraet: object = None) -> bool:
    """ADR-0106: private knowledge objects only for clients that explicitly carry
    "include_private": true in config/mnemo/api-clients.json
    (the device belongs to the owner alone). Default: no --
    Home Assistant/Alexa answer questions for everyone in the household.
    ``geraet``: Home Assistant names the device that was asked; "geraete" in its entry may
    decide differently for single ones (page "Datenschutz", ADR-0221)."""
    c = _CLIENTS.get(client_id or "", {})
    einzeln = (c.get("geraete") or {}).get(geraet) if isinstance(geraet, str) else None
    if isinstance(geraet, str) and geraet in RAUM_GERAETE:
        return einzeln is True
    return (c.get("include_private") if einzeln is None else einzeln) is True


_rate_lock = threading.Lock()
_rate_windows: dict[str, deque] = defaultdict(deque)


# Every device may do everything, only private knowledge is allowed one by one (owner's rule,
# ADR-0221). So reminders (ADR-0218) are open to all but clients that merely may ask.


def _zeiterinnerung(frage: str, client_id: str | None) -> str | None:
    if _nur_fragen(client_id):
        return None
    jobs = str(Path(__file__).resolve().parents[1] / "jobs")
    if jobs not in sys.path:
        sys.path.insert(0, jobs)
    import zeit_erinnerungen
    return zeit_erinnerungen.antwort(frage, client_id)


def _check_rate_limit(client_id: str) -> bool:
    """Sliding 60-second window, per client_id. Returns True if the
    request is allowed."""
    limit = _CLIENTS.get(client_id, {}).get("rate_limit_per_minute", DEFAULT_RATE_LIMIT_PER_MINUTE)
    now = time.monotonic()
    with _rate_lock:
        window = _rate_windows[client_id]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True


def _log_request(**fields) -> None:
    fields.setdefault("timestamp", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    line = json.dumps(fields)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a") as f:
            f.write(line + "\n")
    except OSError:
        pass  # logging must never break a request
    sys.stderr.write(f"[ask-api] {line}\n")


# --- Antwortformat -----------------------------------------------------------
def _hit_dict(h) -> dict:
    return {
        "title": h.title,
        "source_uri": h.source_uri,
        "origin_url": core.origin_url(h.source_uri),
        "sammlung": h.sammlung,
        "score": h.score,
        "chunk_text": h.chunk_text,
    }


# --- HTTP-Handler ------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # superseded by _log_request's structured logging

    def _error(self, status: int, code: str, message: str) -> None:
        body = {"error": {"code": code, "message": message, "request_id": self.request_id}}
        self._json_response(status, body)

    def _json_response(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", self.request_id)
        self.send_header("X-Api-Version", API_VERSION)
        self.end_headers()
        self.wfile.write(data)
        duration_ms = round((time.monotonic() - self._start_time) * 1000, 1)
        _log_request(
            request_id=self.request_id, client_id=getattr(self, "client_id", None),
            method=self.command, path=self.path, status=status, duration_ms=duration_ms,
            ip=self.client_address[0],
        )

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def _authenticate(self) -> bool:
        key = self.headers.get("X-Mnemo-Api-Key")
        _clients_auffrischen()
        client_id = _KEY_TO_CLIENT_ID.get(key) if key else None
        if client_id is None:
            return False
        self.client_id = client_id
        return True

    def _versioned_path(self) -> str | None:
        """Strips the /v1 prefix; returns None for an unversioned path
        (rejected -- Aufgabe 3 requires explicit API versioning, no
        silent unversioned fallback)."""
        p = self.path.split("?", 1)[0].rstrip("/")
        prefix = f"/{API_VERSION}"
        if p == prefix:
            return ""
        if p.startswith(prefix + "/"):
            return p[len(prefix):]
        return None

    # --- Routing und Endpunkte -----------------------------------------------
    def _dispatch(self):
        self.request_id = str(uuid.uuid4())
        self._start_time = time.monotonic()
        self.client_id = None

        route = self._versioned_path()
        if route is None:
            # /health is the one deliberate exception: a monitoring
            # probe (mnemo doctor, a future uptime check) shouldn't
            # need to know the API version to ask "are you alive."
            if self.path.rstrip("/") in ("", "/health"):
                return self._handle_health()
            self._error(404, "not_found", f"unknown or unversioned path (expected /{API_VERSION}/...)")
            return

        if route == "/health":
            return self._handle_health()

        if not self._authenticate():
            self._error(401, "unauthorized", "missing or invalid X-Mnemo-Api-Key")
            return
        if not _check_rate_limit(self.client_id):
            self._error(429, "rate_limited", "too many requests, slow down")
            return

        if self.command == "POST" and route == "/ask":
            return self._handle_ask()
        if self.command == "POST" and route == "/ask/stream":
            return self._handle_ask_stream()
        if self.command == "POST" and route == "/search":
            return self._handle_search()
        self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    def _handle_health(self):
        checks = {}
        try:
            r = __import__("requests").get(f"{core.OLLAMA_URL}/api/tags", timeout=3)
            checks["ollama"] = "ok" if r.ok else f"http_{r.status_code}"
        except Exception as exc:
            checks["ollama"] = f"unreachable: {exc}"
        try:
            r = __import__("requests").get(f"{core.QDRANT_URL}/collections", timeout=3)
            checks["qdrant"] = "ok" if r.ok else f"http_{r.status_code}"
        except Exception as exc:
            checks["qdrant"] = f"unreachable: {exc}"
        healthy = all(v == "ok" for v in checks.values())
        self._json_response(200 if healthy else 503, {
            "status": "ok" if healthy else "degraded",
            "version": API_VERSION,
            "checks": checks,
        })

    def _handle_ask(self):
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            self._error(400, "invalid_json", "request body is not valid JSON")
            return
        question = payload.get("question", "")
        if not question:
            self._error(400, "missing_field", "missing 'question'")
            return
        top_k = int(payload.get("top_k", 5))
        spoken = bool(payload.get("spoken", False))
        kurz = bool(payload.get("kurz", False))   # ADR-0115: short answer for voice devices
        # ADR-0210: recent conversation turns (e.g. the terminal's follow-up memory)
        # so a question like "ein Rezept dafür" can be resolved before searching.
        verlauf = payload.get("vorlauf") if isinstance(payload.get("vorlauf"), list) else None
        # Custom voice command ("Drucke den Einkaufszettel")? Then start the stored
        # command and only return its answer -- no knowledge lookup.
        nur_fragen = _nur_fragen(self.client_id)
        eigene_antwort = None if nur_fragen else sprachbefehle.antwort_fuer(question)
        if eigene_antwort is None:   # "Erinnere mich um 18 Uhr an …" (ADR-0218)
            eigene_antwort = _zeiterinnerung(question, self.client_id)
        if eigene_antwort is None and not nur_fragen:   # "Sprich: …", "Lies mir … vor" (ADR-0215)
            eigene_antwort = vorlesen.antwort_fuer(question, _client_may_see_private(self.client_id, payload.get("geraet")))
        if eigene_antwort is not None:
            self._json_response(200, {"answer": eigene_antwort, "sources": [], "request_id": self.request_id})
            return
        _markiere_aktivitaet()   # terminal/voice/Assist is in use -> pause night shift
        result = core.answer(question, top_k=top_k, spoken=spoken, kurz=kurz,
                             include_private=_client_may_see_private(self.client_id, payload.get("geraet")),
                             verlauf=verlauf)
        self._json_response(200, {
            "answer": result["answer"],
            "sources": [_hit_dict(h) for h in result["hits"]],
            # So a device can decide not to keep the answer (the Mnemo-Terminal's SD card).
            # A personal question (health, money, the owner's own words) counts as well.
            "privat": any(h.private for h in result["hits"]) or core._frage_web_tabu(question),
            "request_id": self.request_id,
        })

    def _handle_ask_stream(self):
        """Server-Sent Events variant of /ask (Sprint 013, ADR-0045,
        Prioritaet 2): each event is `data: <json>\\n\\n`, mirroring
        core.answer_stream()'s event shape exactly ({"type": "chunk"|
        "no_match"|"done", ...}) -- no separate protocol invented here,
        the wire format is just SSE-wrapped JSON around the same
        generator every other streaming caller (mnemo ask) already
        uses."""
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            self._error(400, "invalid_json", "request body is not valid JSON")
            return
        question = payload.get("question", "")
        if not question:
            self._error(400, "missing_field", "missing 'question'")
            return
        top_k = int(payload.get("top_k", 5))
        spoken = bool(payload.get("spoken", False))
        kurz = bool(payload.get("kurz", False))   # ADR-0115: short answer for voice devices
        sprache = str(payload.get("language") or "")[:10] or None   # ADR-0157: language of the voice pipeline

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Request-Id", self.request_id)
        self.send_header("X-Api-Version", API_VERSION)
        self.end_headers()

        final_hits = []
        _markiere_aktivitaet()   # terminal/voice/Assist is in use -> pause night shift
        # Custom voice command? Send as one text piece + completion -- the same
        # event sequence as a normal answer, just without sources.
        nur_fragen = _nur_fragen(self.client_id)
        eigene_antwort = None if nur_fragen else sprachbefehle.antwort_fuer(question)
        if eigene_antwort is None:   # "Erinnere mich um 18 Uhr an …" (ADR-0218)
            eigene_antwort = _zeiterinnerung(question, self.client_id)
        if eigene_antwort is None and not nur_fragen:   # "Sprich: …", "Lies mir … vor" (ADR-0215)
            eigene_antwort = vorlesen.antwort_fuer(question, _client_may_see_private(self.client_id, payload.get("geraet")))
        if eigene_antwort is not None:
            ereignisse = iter([{"type": "chunk", "text": eigene_antwort},
                               {"type": "done", "answer": eigene_antwort, "hits": []}])
        else:
            ereignisse = core.answer_stream(question, top_k=top_k, spoken=spoken, kurz=kurz,
                                            include_private=_client_may_see_private(self.client_id, payload.get("geraet")),
                                            sprache=sprache)
        try:
            for event in ereignisse:
                if event["type"] == "done":
                    final_hits = event["hits"]
                    payload_out = {
                        "type": "done",
                        "answer": event["answer"],
                        "sources": [_hit_dict(h) for h in final_hits],
                        "request_id": self.request_id,
                    }
                else:
                    payload_out = event
                self.wfile.write(f"data: {json.dumps(payload_out)}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # client disconnected mid-stream -- not a server error

        duration_ms = round((time.monotonic() - self._start_time) * 1000, 1)
        _log_request(
            request_id=self.request_id, client_id=self.client_id,
            method=self.command, path=self.path, status=200, duration_ms=duration_ms,
            ip=self.client_address[0],
        )

    def _handle_search(self):
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            self._error(400, "invalid_json", "request body is not valid JSON")
            return
        query = payload.get("query", "")
        if not query:
            self._error(400, "missing_field", "missing 'query'")
            return
        top_k = int(payload.get("top_k", 5))
        hits = core.search(query, top_k=top_k, include_private=_client_may_see_private(self.client_id))
        self._json_response(200, {"hits": [_hit_dict(h) for h in hits], "request_id": self.request_id})

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()


# --- Start -------------------------------------------------------------------
def main() -> int:
    if not _CLIENTS:
        print(f"WARNING: no clients configured in {CLIENTS_FILE} -- every request will be rejected.", file=sys.stderr)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"mnemo Ask API ({API_VERSION}) listening on {HOST}:{PORT}, {len(_CLIENTS)} client(s) configured")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
