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
#                POST http://127.0.0.1:5070/v1/web/rendern  (keyless; rendert eine
#                öffentliche Seite mit JS auf dem Host, ADR-0193)
#   SearXNG      GET  http://127.0.0.1:8888/search?format=json  (keyless, lokal,
#                die eigene Suchmaschine aus ADR-0102/0174 -- kein externes Konto)
#   Web-Seite    GET  beliebige ÖFFENTLICHE http(s)-Seite (web_seite_lesen), mit
#                SSRF-Schutz: private/lokale Ziele sind blockiert (ADR-0188)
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

import ipaddress
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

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
    # ADR-0210: private topics must not leave the house even via this tool (the
    # chat's default web path is guarded in rag/core; this is defence in depth
    # for when the owner enables this tool server in a chat by hand).
    _tabu = ("gesund", "krank", "arzt", "ärzt", "diagnos", "symptom", "medikament",
             "therapie", "psych", "depress", "schmerz", "blutdruck", "diabetes",
             "schwanger", "krankheit", "passwort", "iban", "kontostand", "gehalt",
             "health", "medic", "doctor", "disease")
    if any(w in anfrage.lower() for w in _tabu):
        return "Diese Frage wirkt privat (z. B. Gesundheit/Finanzen) -- dafür wird nicht im Web gesucht."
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


# --- Seite lesen: sicheres Holen + HTML→Text --------------------------------
class _NurText(HTMLParser):
    """Zieht sichtbaren Text aus HTML. Skript/Style werden übersprungen, der
    <title> getrennt gemerkt. Stdlib-only -- kein Browser, kein JavaScript."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.teile: list[str] = []
        self.titel = ""
        self._ueberspringen = 0            # >0: in script/style/noscript
        self._im_titel = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "template"):
            self._ueberspringen += 1
        elif tag == "title":
            self._im_titel = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template") and self._ueberspringen:
            self._ueberspringen -= 1
        elif tag == "title":
            self._im_titel = False

    def handle_data(self, data):
        if self._ueberspringen:
            return
        if self._im_titel:
            self.titel += data
        else:
            self.teile.append(data)


def _ist_oeffentlich(host: str) -> bool:
    """True nur, wenn der Host zu ausschließlich öffentlichen IPs auflöst.
    Schützt vor SSRF: die eigenen localhost-Dienste (5060/5070/8888) und das
    Heimnetz dürfen über dieses Werkzeug nicht erreichbar sein."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for *_, sockaddr in infos:
        try:
            ip = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            return False
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False
    return True


# Ein Opener, der Weiterleitungen NICHT selbst folgt -- wir prüfen jedes Ziel
# erneut gegen _ist_oeffentlich, sonst könnte ein Redirect den Schutz umgehen.
class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):
        return None


_OPENER = urllib.request.build_opener(_KeineWeiterleitung)


def _seite_holen(url: str, max_bytes: int = 2_000_000, hops: int = 3):
    """Holt eine öffentliche Seite mit SSRF-Schutz, Größen- und Zeitlimit.
    Folgt bis zu `hops` Weiterleitungen und prüft jedes Ziel erneut."""
    for _ in range(hops + 1):
        teile = urllib.parse.urlsplit(url)
        if teile.scheme not in ("http", "https") or not teile.hostname:
            raise ValueError("nur http(s)-Adressen")
        if not _ist_oeffentlich(teile.hostname):
            raise ValueError("Adresse nicht öffentlich erreichbar (blockiert)")
        req = urllib.request.Request(url, headers={"User-Agent": "Mnemosyneum/1.0"})
        try:
            with _OPENER.open(req, timeout=20) as resp:
                roh = resp.read(max_bytes + 1)[:max_bytes]
                return roh, resp.headers.get_content_type(), url
        except urllib.error.HTTPError as exc:
            ort = exc.headers.get("Location") if exc.headers else None
            if exc.code in (301, 302, 303, 307, 308) and ort:
                url = urllib.parse.urljoin(url, ort)     # nächste Runde prüft erneut
                continue
            raise ValueError(f"HTTP {exc.code}")
    raise ValueError("zu viele Weiterleitungen")


def _web_seite_lesen(args) -> str:
    url = str(args.get("url", "")).strip()
    if not url:
        return "Keine Adresse angegeben."
    try:
        roh, ctype, ziel = _seite_holen(url)
    except Exception as exc:  # noqa: BLE001 -- als Ergebnis melden, nicht abstürzen
        return f"Konnte die Seite nicht lesen: {exc}"
    inhalt = roh.decode("utf-8", "replace")
    if ctype == "text/html":
        p = _NurText()
        p.feed(inhalt)
        titel = re.sub(r"\s+", " ", p.titel).strip()
        text = " ".join(p.teile)
    else:
        titel, text = "", inhalt
    text = re.sub(r"\s+", " ", text).strip()
    try:
        grenze = max(200, min(8000, int(args.get("max_zeichen", 4000))))
    except (TypeError, ValueError):
        grenze = 4000
    kopf = (f"{titel}\n{ziel}\n\n" if titel else f"{ziel}\n\n")
    return kopf + text[:grenze] + ("…" if len(text) > grenze else "")


def _web_seite_rendern(args) -> str:
    """Render a public page WITH JavaScript via the Job API (ADR-0193).

    Unlike web_seite_lesen (a plain fetch, no JS), this loads the page in a real
    browser on the host and returns the rendered text. The browser lives only on
    the host (Job API /v1/web/rendern), so this works from the mcpo container too.
    """
    url = str(args.get("url", "")).strip()
    if not url:
        return "Keine Adresse angegeben."
    try:
        maxz = max(200, min(8000, int(args.get("max_zeichen", 4000))))
    except (TypeError, ValueError):
        maxz = 4000
    try:
        r = _http("POST", JOB_URL + "/v1/web/rendern", {"url": url, "max": maxz}, timeout=70)
    except Exception as exc:  # noqa: BLE001 -- als Ergebnis melden, nicht abstürzen
        return f"Konnte die Seite nicht rendern: {exc}"
    if r.get("error"):
        return f"Konnte die Seite nicht rendern: {r['error']}"
    titel = str(r.get("title") or "").strip()
    text = str(r.get("text") or "").strip()
    ziel = str(r.get("url") or url)
    return (f"{titel}\n{ziel}\n\n" if titel else f"{ziel}\n\n") + text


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


# --- Changing tools: propose, confirmed in the app (ADR-0213) ----------------
# These do NOT act. They post to the Job API's shared tool gate, which queues a
# proposal; the owner approves it in the iPhone app (Face ID / Touch ID) and only
# then does the real action run. So the chat can offer "create a note" / "send an
# iMessage" without the model ever applying a change on its own -- the ADR-0191
# line (chat may propose, only an administrator applies). The Job API route is
# key-less from localhost, exactly like web_seite_rendern above.
def _vorschlagen(name: str, parameter: dict) -> str:
    try:
        r = _http("POST", JOB_URL + f"/v1/werkzeug/{name}",
                  {"parameter": parameter, "bereich": "chat"}, timeout=30)
    except urllib.error.HTTPError as exc:
        # The Job API says why it refused (wrong folder, too long): pass that on.
        try:
            grund = json.loads(exc.read())["error"]["message"]
        except (ValueError, KeyError, TypeError):
            grund = str(exc)
        return f"Kein Vorschlag angelegt: {grund}"
    except Exception as exc:  # noqa: BLE001 -- report as a result, do not crash
        return f"Konnte den Vorschlag nicht einreihen: {exc}"
    if r.get("error"):
        return f"Konnte den Vorschlag nicht einreihen: {r.get('message') or r['error']}"
    return (r.get("hinweis")
            or "Als Vorschlag in deine App gelegt – bitte dort bestätigen.")


def _notiz_anlegen(args) -> str:
    titel = str(args.get("titel") or "").strip()
    text = str(args.get("text") or "").strip()
    if not titel and not text:
        return "Bitte Titel oder Text der Notiz angeben."
    return _vorschlagen("notiz_anlegen", {
        "ordner": str(args.get("ordner") or "").strip(),
        "titel": titel, "text": text})


def _nachricht_senden(args) -> str:
    ziel = str(args.get("ziel") or "").strip()
    text = str(args.get("text") or "").strip()
    if not ziel or not text:
        return "Bitte Empfänger und Text angeben."
    return _vorschlagen("nachricht_senden", {"ziel": ziel, "text": text})


# --- Werkzeugliste -----------------------------------------------------------
# Read-only tools (knowledge, web, status) run straight away. The changing tools
# (note, iMessage) only PROPOSE -- the owner confirms them in the app (ADR-0213).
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
        {"name": "web_seite_lesen",
         "description": "Holt eine öffentliche Webseite und gibt ihren lesbaren Text zurück "
                        "(Titel + Inhalt, ohne JavaScript). Mit SSRF-Schutz: private/lokale "
                        "Adressen sind blockiert. Für das Nachlesen eines Treffers aus web_suchen.",
         "inputSchema": {"type": "object",
                         "properties": {"url": {"type": "string", "description": "http(s)-Adresse"},
                                        "max_zeichen": {"type": "integer",
                                                        "description": "Textlänge (200–8000)"}},
                         "required": ["url"]},
         "_run": _web_seite_lesen},
        {"name": "web_seite_rendern",
         "description": "Rendert eine öffentliche Webseite MIT JavaScript in einem echten Browser "
                        "und gibt den sichtbaren Text zurück. Für JS-aufgebaute Seiten, die "
                        "web_seite_lesen (reiner Abruf, ohne JS) leer lässt. Mit SSRF-Schutz: "
                        "private/lokale Adressen sind blockiert.",
         "inputSchema": {"type": "object",
                         "properties": {"url": {"type": "string", "description": "http(s)-Adresse"},
                                        "max_zeichen": {"type": "integer",
                                                        "description": "Textlänge (200–8000)"}},
                         "required": ["url"]},
         "_run": _web_seite_rendern},
        {"name": "system_status",
         "description": "Live-Systemzustand des Servers: CPU, RAM, GPUs und Container.",
         "inputSchema": {"type": "object", "properties": {}},
         "_run": _system_status},
        # --- Changing tools: a request only PROPOSES; the owner confirms in the app
        {"name": "notiz_anlegen",
         "description": "Schlägt eine Notiz in Apple Notes vor. Legt NICHTS sofort an: der "
                        "Vorschlag landet in der iPhone-App und wird erst nach Bestätigung "
                        "(Face ID / Touch ID) geschrieben. Für „Notier dir …“, Merkzettel, Ideen, Rezepte.",
         "inputSchema": {"type": "object",
                         "properties": {"titel": {"type": "string", "description": "Titel der Notiz"},
                                        "text": {"type": "string", "description": "Inhalt der Notiz"},
                                        "ordner": {"type": "string",
                                                   "enum": ["Mnemo", "Rezepte"],
                                                   "description": "Mnemo (Standard) oder Rezepte, nur für Kochrezepte"}},
                         "required": ["text"]},
         "_run": _notiz_anlegen},
        {"name": "nachricht_senden",
         "description": "Schlägt eine iMessage vor, die der Mac sendet. Sendet NICHTS sofort: der "
                        "Vorschlag landet in der iPhone-App und wird erst nach Bestätigung "
                        "(Face ID / Touch ID) gesendet.",
         "inputSchema": {"type": "object",
                         "properties": {"ziel": {"type": "string",
                                                 "description": "Empfänger (Name, Telefonnummer oder E-Mail)"},
                                        "text": {"type": "string", "description": "Nachrichtentext"}},
                         "required": ["ziel", "text"]},
         "_run": _nachricht_senden},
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
