#!/usr/bin/env python3
# =============================================================================
# mnemo_mcp.py -- MCP-Server über der Job-API (ADR-0186)
# -----------------------------------------------------------------------------
# Stellt Mnemosyneum-Fähigkeiten als Werkzeuge des Model Context Protocol (MCP)
# bereit, damit MCP-Clients (lokaler Chat über mcpo, Claude Desktop, Claude Code,
# der Mac) eine einheitliche Schnittstelle nutzen -- statt je Fähigkeit eine
# eigene Anbindung. Vereint die Bereiche 5/6 der Agentenplattform-Analyse
# (docs/architecture/AUSBAU-AGENTENPLATTFORM.md).
#
# Transport: stdio, JSON-RPC 2.0 (ein Objekt je Zeile), wie der Mac-MCP
# (apps/apple/MnemoMac/Sources/MCPStdio.swift). Der Client startet diesen Prozess
# und spricht über Standard-Ein/Ausgabe.
#
# Anbindung (lokal, kein TLS nötig -- Caddy macht TLS, diese Dienste hören als
# reines HTTP auf localhost):
#   Ask-Dienst   POST http://127.0.0.1:5060/v1/ask, /v1/search  (Schlüssel nötig,
#                aus config/mnemo/api-clients.json)
#   Job-API      GET  http://127.0.0.1:5070/v1/stats  (keyless Statusabfrage)
#   SearXNG      GET  http://127.0.0.1:8888/search?format=json  (keyless, lokal,
#                die eigene Suchmaschine aus ADR-0102/0174 -- kein externes Konto)
# Überschreibbar über die Umgebung (so setzt ein Client Adresse/Schlüssel):
#   MNEMO_ASK_URL, MNEMO_JOB_URL, MNEMO_API_KEY, MNEMO_SEARXNG
# Der Schlüssel (MNEMO_API_KEY) wird den Ask-Werkzeugen mitgegeben; der
# Statusabruf braucht keinen. Es werden nur LESENDE Werkzeuge angeboten --
# nichts wird verändert. (Karte/Erinnerungen folgen in v2, eigener Schlüsselraum.)
#
# Abhängigkeiten: nur die Python-Standardbibliothek.
# Start durch den Client, z. B.:  python3 scripts/mcp/mnemo_mcp.py
# =============================================================================
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

# --- Konfiguration (aus der Umgebung) ----------------------------------------
ASK_URL = os.environ.get("MNEMO_ASK_URL", "http://127.0.0.1:5060").rstrip("/")
JOB_URL = os.environ.get("MNEMO_JOB_URL", "http://127.0.0.1:5070").rstrip("/")
API_KEY = os.environ.get("MNEMO_API_KEY", "").strip()
# Die eigene Suchmaschine; gleiche Vorgabe wie der Recherche-Worker
# (scripts/jobs/wissen_worker.py), damit es nur eine Adresse gibt.
SEARXNG_URL = os.environ.get("MNEMO_SEARXNG", "http://127.0.0.1:8888").rstrip("/")

PROTOCOL = "2024-11-05"                      # von Claude Desktop/mcpo unterstützt
SERVER_INFO = {"name": "mnemosyneum", "version": "0.1.0"}


# --- HTTP (localhost, reines HTTP) -------------------------------------------
def _http(method: str, url: str, body=None, headers=None, timeout=90):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict(headers or {}))
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as antwort:
        roh = antwort.read()
    return json.loads(roh or b"{}")


# --- Werkzeuge (geben Text zurück) -------------------------------------------
def _ask_kopf():
    return {"X-Mnemo-Api-Key": API_KEY} if API_KEY else {}


def _wissen_fragen(args) -> str:
    frage = str(args.get("question", "")).strip()
    if not frage:
        return "Keine Frage angegeben."
    r = _http("POST", ASK_URL + "/v1/ask", {"question": frage, "kurz": bool(args.get("kurz", False))},
              headers=_ask_kopf())
    text = str(r.get("answer", "")).strip() or "(keine Antwort)"
    quellen = r.get("sources") or []
    if quellen:
        text += "\n\nQuellen:\n" + "\n".join(
            "- " + str(q.get("title") or q.get("uri") or "?") for q in quellen[:8])
    return text


def _wissen_suchen(args) -> str:
    anfrage = str(args.get("query", "")).strip()
    if not anfrage:
        return "Keine Suchanfrage angegeben."
    try:
        top_k = max(1, min(20, int(args.get("top_k", 5))))
    except (TypeError, ValueError):
        top_k = 5
    r = _http("POST", ASK_URL + "/v1/search", {"query": anfrage, "top_k": top_k}, headers=_ask_kopf())
    treffer = r.get("hits") or r.get("results") or r.get("sources") or []
    if not treffer:
        return "Keine Treffer."
    zeilen = []
    for q in treffer[:top_k]:
        titel = str(q.get("title") or q.get("source_uri") or q.get("uri") or "?")
        text = str(q.get("chunk_text") or q.get("text") or q.get("snippet") or "").strip().replace("\n", " ")
        zeilen.append(f"- {titel}" + (f": {text[:200]}" if text else ""))
    return "\n".join(zeilen)


def _web_suchen(args) -> str:
    """Live-Websuche über die eigene SearXNG-Instanz.

    Gibt die Treffer SOFORT zurück (Titel · Adresse · Auszug) -- im Gegensatz zur
    „Recherche" (wissen_worker.py), die Seiten in die Wissensbasis ingestiert.
    Keyless: SearXNG hört nur auf localhost. Nichts wird gespeichert.
    """
    anfrage = str(args.get("query", "")).strip()
    if not anfrage:
        return "Keine Suchanfrage angegeben."
    try:
        max_n = max(1, min(10, int(args.get("max", 5))))
    except (TypeError, ValueError):
        max_n = 5
    sprache = str(args.get("language", "de")).strip() or "de"
    url = SEARXNG_URL + "/search?" + urllib.parse.urlencode(
        {"q": anfrage, "format": "json", "language": sprache})
    try:
        r = _http("GET", url, timeout=20)
    except Exception as exc:  # noqa: BLE001 -- als Ergebnis melden, nicht abstürzen
        return f"Suchmaschine nicht erreichbar ({exc}) -- läuft der Container searxng?"
    zeilen: list[str] = []
    gesehen: set[tuple[str, str]] = set()
    for t in r.get("results") or []:
        ziel = str(t.get("url") or "")
        teile = urllib.parse.urlsplit(ziel)
        # Manche Engines (z. B. Brave) liefern nur eine hostlose Weiterleitung
        # (http:///go/v1/...); solche Treffer sind unbrauchbar -> überspringen.
        if teile.scheme not in ("http", "https") or not teile.netloc:
            continue
        schluessel = (teile.netloc, teile.path)      # grobe Dublettenprüfung
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        titel = str(t.get("title") or ziel).strip()
        auszug = str(t.get("content") or "").strip().replace("\n", " ")
        zeilen.append(f"- {titel}\n  {ziel}" + (f"\n  {auszug[:200]}" if auszug else ""))
        if len(zeilen) >= max_n:
            break
    return "\n".join(zeilen) if zeilen else "Keine Treffer."


def _system_status(_args) -> str:
    r = _http("GET", JOB_URL + "/v1/stats")
    cpu = r.get("cpu") or {}
    mem = r.get("mem") or {}
    gpus = r.get("gpus") or ([r["gpu"]] if r.get("gpu") else [])
    gb = lambda v: round((v or 0) / 1e9, 1)                     # noqa: E731
    zeilen = [f"Host: {r.get('hostname', '?')} · Uptime: {int((r.get('uptime') or 0) / 3600)} h",
              f"CPU: {cpu.get('pct', '?')} % · RAM: {mem.get('pct', '?')} % "
              f"({gb(mem.get('used'))}/{gb(mem.get('total'))} GB)"]
    for i, g in enumerate(gpus):
        if not g:
            continue
        zeilen.append(f"GPU {g.get('index', i)}: {g.get('util', '?')} % · {g.get('temp', '?')} °C · "
                      f"{round(g.get('mem_used') or 0)}/{round(g.get('mem_total') or 0)} MB · {g.get('name', '')}".rstrip())
    c = r.get("containers") or {}
    if c:
        zeilen.append(f"Container: {c.get('healthy', '?')}/{c.get('total', '?')} gesund")
    return "\n".join(zeilen)


# --- Werkzeugliste (nur lesend) ----------------------------------------------
def werkzeuge() -> list[dict]:
    liste = [
        {"name": "wissen_fragen",
         "description": "Stellt eine Frage an die Mnemosyneum-Wissensbasis und gibt die Antwort mit Quellen zurück.",
         "inputSchema": {"type": "object",
                         "properties": {"question": {"type": "string", "description": "Die Frage"},
                                        "kurz": {"type": "boolean", "description": "Kurze Antwort für Sprachgeräte"}},
                         "required": ["question"]},
         "_run": _wissen_fragen},
        {"name": "wissen_suchen",
         "description": "Durchsucht die Wissensbasis und listet passende Quellen (ohne generierte Antwort).",
         "inputSchema": {"type": "object",
                         "properties": {"query": {"type": "string"},
                                        "top_k": {"type": "integer", "description": "Anzahl Treffer (1–20)"}},
                         "required": ["query"]},
         "_run": _wissen_suchen},
        {"name": "web_suchen",
         "description": "Sucht live im Web über die eigene Suchmaschine (SearXNG) und gibt "
                        "Titel, Adresse und Auszug der besten Treffer zurück. Kein externes "
                        "Konto, nichts wird gespeichert. Für aktuelle/externe Fragen, die nicht "
                        "in der Wissensbasis stehen.",
         "inputSchema": {"type": "object",
                         "properties": {"query": {"type": "string", "description": "Suchbegriff"},
                                        "max": {"type": "integer", "description": "Anzahl Treffer (1–10)"},
                                        "language": {"type": "string",
                                                     "description": "Sprachcode, z. B. de oder en"}},
                         "required": ["query"]},
         "_run": _web_suchen},
        {"name": "system_status",
         "description": "Live-Systemzustand des Servers: CPU, RAM, GPUs und Container.",
         "inputSchema": {"type": "object", "properties": {}},
         "_run": _system_status},
    ]
    return liste


# --- JSON-RPC ----------------------------------------------------------------
def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _fehler(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(msg):
    """Antwort-Objekt für eine Anfrage, oder None für eine Benachrichtigung."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return None
    method = msg["method"]
    mid = msg.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return _ok(mid, {"protocolVersion": PROTOCOL,
                         "capabilities": {"tools": {"listChanged": False}},
                         "serverInfo": SERVER_INFO})
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": [{k: v for k, v in t.items() if k != "_run"} for t in werkzeuge()]})
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        werkzeug = next((t for t in werkzeuge() if t["name"] == name), None)
        if werkzeug is None:
            return _fehler(mid, -32602, f"Unbekanntes Werkzeug: {name}")
        try:
            text = werkzeug["_run"](args)
            return _ok(mid, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:  # noqa: BLE001 -- ein Werkzeugfehler ist ein Ergebnis, kein Absturz
            return _ok(mid, {"content": [{"type": "text", "text": f"Fehler: {exc}"}], "isError": True})
    if mid is not None:
        return _fehler(mid, -32601, f"Unbekannte Methode: {method}")
    return None


def main() -> int:
    for zeile in sys.stdin:
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            msg = json.loads(zeile)
        except ValueError:
            continue
        antwort = handle(msg)
        if antwort is not None:
            sys.stdout.write(json.dumps(antwort, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
