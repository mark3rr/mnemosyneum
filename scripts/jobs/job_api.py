#!/usr/bin/env python3
"""Mnemosyneum Job API (ADR-0075, Sprint 035).

A thin, authenticated HTTP wrapper around `scripts/mnemo sprint`/`task`
(via the hidden `_api-start-job` entry point) -- lets a Sprint/Task be
triggered without an SSH/Termius session, from any client that can make
an HTTPS request (a Shortcut, a small web form, a future dedicated app).

Deliberately a SEPARATE service from scripts/rag/api_server.py (the Ask
API): that one is read-only retrieval (ADR-0042/0045), scoped on its own
terms to "answer a question." This one can trigger real, repo-modifying
Coding Agent jobs -- a materially higher trust tier, so it gets its own
client-key file (config/mnemo/job-api-clients.json, not api-clients.json)
and its own port, even though the two files share almost all of their
HTTP-serving code by convention, not by import (copy-paste is correct
here: a bug in one must never silently change the other's behaviour).

Does not choose an autonomy_mode for the caller -- every request must
say supervised or autonomous explicitly (see `_handle_create_job`). The
"ask each time" decision belongs to whatever's on the other end of this
API (a Shortcut prompt, a form), not to this server.

Exposure: bound on 0.0.0.0 so mnemo-proxy's container can reach it via
host.docker.internal (same reasoning as the Ask API) -- actual exposure
is "home network + VPN only" by not port-forwarding mnemo-proxy's new
:9443 to the public Internet, the same model already used for
Vaultwarden's :6443. See docs/wiki/01-systemueberblick/job-api.md.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import urllib.parse
import mimetypes
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import yaml

import llm_import  # same directory (scripts/jobs/), see there
import backup_manager  # likewise, ADR-0079
import publish_manager  # likewise, ADR-0081
import system_stats  # likewise, ADR-0089 (live values for the dashboard)
import web_render  # ADR-0193: render a public web page (JS) for web_seite_rendern
import ha_tts  # ADR-0192: speak in the Assist voice (OmniVoice via Home Assistant)
import morgenbriefing  # ADR-0197: per-person configurable morning briefing
import workflow  # ADR-0198: named recipe/workflow register
import icloud_manager  # likewise, ADR-0092 (iCloud without a Mac)
import health_manager  # likewise, ADR-0099 (health data)
import webflyer_manager  # ADR-0142: flyer -> small website (customer data sandboxed)
import wissen_manager  # likewise, ADR-0102 (audio/video/research)
import wissenskarte_manager  # likewise, ADR-0122 (semantic knowledge map: refresh/forget)
import push_notify  # likewise, ADR-0105 (Web Push for the Mnemosyneum app)
import sprache  # ADR-0149: server texts German/English per request
from sprache import t
import nachtschicht_manager  # likewise, ADR-0107/0108 (night shift, test service overview)
import kamera_manager  # likewise, ADR-0117 (view your own cameras in the dashboard)
import dreid_manager  # likewise, ADR-0119 (3D from photos, isolated jobs)
import alarme_manager  # likewise, ADR-0123 (alarm agent: price alarm etc. via push)
import dashboard_gruppen  # ADR-0156: named, collapsible tile groups of the dashboard
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sprachen"))
import sprachpakete  # ADR-0157: language packs (voices, HA pipelines) for page /sprachen
import logo_manager  # ADR-0153: logo & SVG page (picture -> vector with sliders, sandboxed vectorizer)
import studio_manager  # ADR-0183: private video drafts
import spiele_manager  # ADR-0227: games for the handheld
import ton_manager  # ADR-0225: sound library
import ton_sammeln  # ADR-0225: collect words from podcasts
import slicer_manager  # ADR-0201: isolated STL conversion
import rezept_manager  # ADR-0206: save a recipe link as a note
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.vorlesen import ist_fuers_haus, musikbitte, vorlesebitte  # noqa: E402  -- ADR-0215: "Sprich: …", "Lies mir … vor"; ADR-0223: "Spiel …"
import pegel  # ADR-0212: one loudness for every voice
import stimmen_manager  # ADR-0212: own voices cloned from a recording (OmniVoice)
import mnemo_name  # noqa: E402  -- ADR-0226: freely chosen name of this installation
import mac_agent  # ADR-0172: Mac agent ("Nemo für den Mac"), tools run by the macOS app
import musik_import  # ADR-0224: purchased music from the Mac
import nachrichten  # ADR-0173: message module (mailboxes, 30-minute sessions)
import erinnerungen  # ADR-0173: shared reminder lists, changes only after the owner's yes on the phone
import werkzeuge  # ADR-0213: shared tool list for chat/voice/terminal/mnemo
import hinweise  # ADR-0207: short notices for the terminal, no private content
import hoerkorrektur  # ADR-0220: repair what speech recognition misheard
import gedaechtnis  # ADR-0219: the terminal remembers earlier conversations
import zeit_erinnerungen  # ADR-0218: "Erinnere mich um 18 Uhr an …"
import vorlesefluss  # ADR-0207: the voice starts with the first sentence
import anmeldung  # ADR-0222: password for the dashboard in the browser
import kommandozeile  # ADR-0232: a shell of this server in the dashboard
import datenschutz  # ADR-0221: every privacy setting in one place
import terminal_seiten  # ADR-0229: calendar, notes and lists on the Mnemo-Terminal
import terminal_zustand  # ADR-0217: lock and last contact of the Mnemo-Terminal
import mitteilungen  # ADR-0216: per service, whether and where notifications arrive
import vorschlaege  # ADR-0213: "propose, then confirm in the app" queue for changing tools
import verlauf  # ADR-0179: shared, configurable limit for histories/messages, with clear

# --- Configuration: paths, port, files ---------------------------------------
REPO_ROOT = Path("/Mnemosyneum")
MNEMO = REPO_ROOT / "scripts" / "mnemo"
JOBS_DIR = REPO_ROOT / "generated" / "mnemo-jobs"

# 2026-10-23 addendum: config/mnemo/deployment.yml externalized what
# used to be a literal user name in the sudo call below --
# first found while extracting a generic starter from
# this project (the literal string would have broken there at once).
# Fails loudly/immediately instead of falling back to a guessed
# default.
_deployment_file = REPO_ROOT / "config" / "mnemo" / "deployment.yml"
if not _deployment_file.exists():
    sys.exit(f"job_api: {_deployment_file} fehlt.")
_deployment = yaml.safe_load(_deployment_file.read_text()) or {}
SERVICE_USER = _deployment.get("service_user")
if not SERVICE_USER:
    sys.exit(f"job_api: {_deployment_file}: service_user ist nicht gesetzt.")

# 2026-10-23: "Wissen per URL hinzufügen" -- a small, deterministic
# (no Coding Agent involved) complement to the sprint/task triggers
# above. Lives in this same service/API key tier rather than a new one:
# it's repo-modifying (writes docs/externe-quellen/, knowledge/sources/,
# knowledge/topics/) but, unlike a sprint/task, never invokes `claude`
# -- a third trust tier of its own, closer to this service's existing
# one than to the read-only Ask API's. See
# docs/wiki/03-wissenssystem/wissensquellen-hinzufuegen.md for the
# manual version of exactly what this automates.
EXTERNE_QUELLEN_DIR = REPO_ROOT / "docs" / "externe-quellen"
KNOWLEDGE_SOURCES_DIR = REPO_ROOT / "knowledge" / "sources"
KNOWLEDGE_TOPICS_DIR = REPO_ROOT / "knowledge" / "topics"
PIPELINE_LOG_DIR = REPO_ROOT / "generated" / "reports"

HOST = "0.0.0.0"
PORT = 5070
API_VERSION = "v1"

CLIENTS_FILE = REPO_ROOT / "config" / "mnemo" / "job-api-clients.json"
# ADR-0207: the Ask service uses its own client file. The terminal's /frage route
# proxies there with a server-side key (the device itself never carries one).
ASK_CLIENTS_FILE = REPO_ROOT / "config" / "mnemo" / "api-clients.json"
_ask_key_cache = None


def _terminal_ask_key():
    """The Ask key for the terminal's /frage proxy (client 'terminal' in
    api-clients.json). Cached once found."""
    global _ask_key_cache
    if _ask_key_cache:
        return _ask_key_cache
    try:
        c = (json.loads(ASK_CLIENTS_FILE.read_text()) or {}).get("terminal") or {}
        if c.get("enabled", True) and c.get("key"):
            _ask_key_cache = c["key"]
    except (OSError, ValueError):
        pass
    return _ask_key_cache


# ADR-0207: the same house/knowledge split the HA Assist agent makes in
# weiche.py, so a FAILED house command on the terminal stays a (truthful) house
# answer instead of falling through to the knowledge base. Real bug it fixes: a
# command HA can't carry out ("Schalte die Nachttischlampe ein" when no such
# entity exists) used to reach the RAG, which then answered with a plain-wrong
# essay ("the light can only be controlled via Home Assistant", "I have no
# connection to Home Assistant", "I can't control physical devices"). Mirror of
# weiche.py, minus the live area list -- command/house words are enough here.
_BEFEHLSWOERTER = (
    "schalte", "mach", "mache", "stelle", "dimme", "setze", "aktiviere",
    "deaktiviere", "öffne", "oeffne", "schließe", "schliesse", "starte",
    "stoppe", "spiele", "pausiere",
)
# A leading question word means a how-to/knowledge question ("Wie steuere ich das
# Licht?") -- that one SHOULD reach the knowledge base, so it is not a command.
_FRAGEWOERTER = (
    "wie", "was", "warum", "wieso", "weshalb", "wozu", "wo", "woher",
    "welche", "welcher", "welches", "kann", "kannst", "könnte", "koennte",
    "darf", "gibt",
)
_HAUSWOERTER = (
    "licht", "lampe", "leuchte", "temperatur", "warm", "kalt", "grad", "heiz",
    "heizung", "thermostat", "feucht", "luftfeucht", "steckdose", "schalter",
    "rollladen", "rollo", "jalousie", "fenster", "tür", "tuer", "garage",
    "ventilator", "lüft", "lueft", "klima", "strom", "verbrauch", "fernseher",
)


def _ist_musik(frage: str) -> bool:
    """"Spiel Queen", "Musik aus" (ADR-0223); a bare "Weiter" means the conversation here."""
    musik = musikbitte(frage)
    return bool(musik and musik["ausdruecklich"])


def _ist_hausbefehl(frage: str) -> bool:
    """True if the sentence is a command/request to the house (not a how-to
    question). Used to keep a failed house command in the house domain instead of
    letting it fall through to the knowledge RAG."""
    woerter = re.findall(r"\w+", (frage or "").lower())
    if not woerter:
        return False
    if woerter[0] in _BEFEHLSWOERTER:
        return True
    if _ist_musik(frage):                    # no follow-up, no conversation to keep
        return True
    if woerter[0] in _FRAGEWOERTER:          # how-to question -> knowledge base
        return False
    return any(w.startswith(_HAUSWOERTER) for w in woerter)


TEXT_MAX = 4000            # characters of one terminal answer; the device reads this length


# A question TYPED on the terminal that wants a spoken answer (firmware 1.0.54+) uses the
# voice route: this mark instead of a WAV, the text as UTF-8, then the usual ADPCM marker.
_TEXT_MARKE = b"mnmoTEXT"
_IMA_MARKE = b"mnmo\x08\x00\x00\x00ton=ima\x00"
# Away from home the voice satellite Mnemo-Voice comes in with the terminal's access, but it speaks
# into a room. Its recordings carry this mark right before the ADPCM one, so that private knowledge
# is decided for it separately and the terminal's memory stays closed (ADR-0221, addendum).
_RAUM_MARKE = b"mnmo\x08\x00\x00\x00ort=raum"
_RAUM_GERAET = "mnemo-voice"            # the same name in rag/api_server.py and datenschutz.py


def _getippte_frage(koerper: bytes) -> str | None:
    """The typed question of such an upload, or None when it is a recording."""
    if not koerper.startswith(_TEXT_MARKE):
        return None
    return koerper[len(_TEXT_MARKE):].removesuffix(_IMA_MARKE).decode("utf-8", "replace").strip()[:1000]


def _kuerzen(text: str, grenze: int = TEXT_MAX) -> str:
    """Limit an answer without ending in the middle of a sentence (or, failing that, a word)."""
    if len(text) <= grenze:
        return text
    kopf = text[:grenze]
    enden = [m.end() for m in re.finditer(r"(?<!\b\w)(?<!\d)[.!?…][\"“”»)]*(?=\s)", kopf)]
    return kopf[:enden[-1]] if enden else kopf.rsplit(" ", 1)[0] + " …"


def _ha_antwort(frage: str):
    """ADR-0207: route the terminal's question through the SAME conversation
    agent as the voice assistant, `conversation.mnemosyneum` (ADR-0115). That
    agent answers weather itself from the HA forecast entity (wetter.py), sends
    house commands to the built-in agent, and knowledge questions to the RAG --
    so the terminal gets real weather forecasts instead of "no weather in the
    context" (which happened when the default agent, unable to forecast, errored
    and the question fell through to the RAG). Returns the spoken answer, or None
    on an error/failure so the direct RAG below can still serve as a fallback
    (a HOUSE command that errors returns HA's own truthful message instead)."""
    try:
        token = (REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret").read_text().strip()
    except OSError:
        return None
    if not token:
        return None
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8123/api/conversation/process",
            # agent_id: the Mnemosyneum assistant agent, not HA's default built-in
            # one (which can't forecast weather and errors on knowledge questions).
            data=json.dumps({"text": frage, "language": "de",
                             "agent_id": "conversation.mnemosyneum"}).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        # Up to 60 s: a knowledge question routed through the agent reaches the RAG,
        # which can take a while (same budget as the direct RAG call below).
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = (json.loads(r.read() or b"{}") or {}).get("response") or {}
    except Exception:  # noqa: BLE001
        return None
    speech = (((resp.get("speech") or {}).get("plain") or {}).get("speech") or "").strip()
    if resp.get("response_type") == "error":        # no_intent_match / no_valid_targets
        # House command HA couldn't carry out: speak HA's truthful reason, do NOT
        # fall through to the RAG (which answers wrongly). Only genuine knowledge
        # questions return None and reach the RAG below.
        if _ist_hausbefehl(frage):
            return speech or t("Das habe ich im Zuhause nicht gefunden.",
                               "I couldn't find that in your home.")
        return None
    return speech or None


# ADR-0210: short-term follow-up memory for the terminal. The device sends no
# conversation id; one ring buffer per API client (typed + spoken, direct + via
# the webspace relay all use the same "terminal" client) is enough. Kept in RAM
# only (never logged), expires after a short window. A follow-up with a
# back-reference ("ein Rezept dafür") is resolved against these turns before any
# search -- so the web-/private-rules act on the resolved question.
_TERMINAL_VERLAUF: dict[str, list] = {}
_VERLAUF_FENSTER_S = 600          # 10 minutes count as one conversation
_VERLAUF_MAX = 4                  # recent turns kept per client
_BEZUG_WOERTER = ("dafür", "dafuer", "dazu", "davon", "damit", "darauf", "darueber",
                  "darüber", "dabei", "stattdessen", "das gleiche", "dasselbe")


# Question words at the start mark a STANDALONE question -> not a follow-up,
# so a short real question ("Wie spät ist es") still goes to the assistant agent.
_FRAGEWORT = ("wie", "was", "wann", "wo", "woher", "wohin", "warum", "wieso",
              "weshalb", "welche", "welcher", "welches", "wer", "kann", "kannst",
              "gibt", "ist", "sind", "hast", "habe", "hat")


def _ist_rezeptfrage(frage: str) -> bool:
    """Cheap pre-check so the recipe store is only touched for recipe questions
    (ADR-0206: own recipes from chat/voice/terminal)."""
    q = frage.lower()
    return "rezept" in q or "kochen" in q or "zubereit" in q


def _ist_folgefrage(frage: str) -> bool:
    """Trigger the follow-up memory for clear back-references AND for short replies
    right after an answer (e.g. "Gehen wir", "ja gerne", "ganz einfache
    Pfannkuchen") -- but never for a standalone question (leading question word).
    House commands are excluded by the caller via _ist_hausbefehl."""
    q = frage.lower().strip().rstrip("?.! ")
    if q.startswith("und ") or any(w in q for w in _BEZUG_WOERTER):
        return True
    woerter = q.split()
    return bool(woerter) and len(woerter) <= 4 and woerter[0] not in _FRAGEWORT


def _verlauf_recent(client_id: str) -> list:
    jetzt = time.time()
    eintraege = [(ts, f, a) for (ts, f, a) in _TERMINAL_VERLAUF.get(client_id, [])
                 if jetzt - ts <= _VERLAUF_FENSTER_S]
    _TERMINAL_VERLAUF[client_id] = eintraege
    return [(f, a) for (_, f, a) in eintraege[-_VERLAUF_MAX:]]


def _verlauf_merken(client_id: str, frage: str, antwort: str) -> None:
    eintraege = _TERMINAL_VERLAUF.setdefault(client_id, [])
    eintraege.append((time.time(), frage, antwort))
    _TERMINAL_VERLAUF[client_id] = eintraege[-_VERLAUF_MAX:]


# ADR-0207: speech-to-text for the terminal's /sprache route. faster-whisper is
# in the system Python; the model is loaded lazily and reused across requests
# (base/int8/CPU, German, with a hint so "Mnemosyneum" is transcribed correctly).
_whisper_model = None
_WHISPER_ADDR = ("127.0.0.1", 10300)   # wyoming-whisper (GPU, medium-int8 + vocab prompt)


def _whisper():
    """CPU fallback model (small) -- only used when the GPU Whisper service is
    unreachable. Loaded lazily and reused."""
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper_model


def _wyoming_transcribe(pcm: bytes, rate: int = 16000) -> str:
    """Minimal Wyoming ASR client for the GPU Whisper service (medium-int8 on an
    L4, with the household vocabulary prompt). Raises on any connection/protocol
    error so the caller can fall back to the CPU model."""
    import socket as _socket

    def ev(sock, typ, data=None, payload=None):
        raw = json.dumps(data or {}).encode()
        header = {"type": typ, "data_length": len(raw)}
        if payload is not None:
            header["payload_length"] = len(payload)
        sock.sendall(json.dumps(header).encode() + b"\n" + raw + (payload or b""))

    meta = {"rate": rate, "width": 2, "channels": 1}
    with _socket.create_connection(_WHISPER_ADDR, timeout=120) as sock:
        stream = sock.makefile("rb")
        ev(sock, "transcribe", {"language": "de"})
        ev(sock, "audio-start", meta)
        for i in range(0, len(pcm), 32000):      # ~1 s chunks
            ev(sock, "audio-chunk", meta, pcm[i:i + 32000])
        ev(sock, "audio-stop", {})
        while True:
            line = stream.readline()
            if not line:
                return ""
            header = json.loads(line)
            data = header.get("data") or {}
            if header.get("data_length"):
                data = json.loads(stream.read(header["data_length"]))
            if header.get("payload_length"):
                stream.read(header["payload_length"])
            if header.get("type") == "transcript":
                return str(data.get("text", "")).strip()


def _wyoming_synthesize(text: str, voice: str | None = None, port: int = 10201, timeout: int = 60) -> bytes:
    """Minimal Wyoming TTS client -> OmniVoice (10201). `voice` selects the named
    voice so the fallback matches Voice Assist (e.g. "lena"). Returns a WAV; raises
    on any failure so the caller can fall back to ha_tts."""
    import socket as _socket, wave as _wave, io as _io
    audio, rate, width, ch = b"", 24000, 2, 1
    with _socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        stream = sock.makefile("rb")
        data = {"text": text}
        if voice:
            data["voice"] = {"name": voice}
        raw = json.dumps(data).encode()
        sock.sendall(json.dumps({"type": "synthesize", "data_length": len(raw)}).encode() + b"\n" + raw)
        while True:
            line = stream.readline()
            if not line:
                break
            header = json.loads(line)
            data = header.get("data") or {}
            if header.get("data_length"):
                data = json.loads(stream.read(header["data_length"]))
            payload = stream.read(header["payload_length"]) if header.get("payload_length") else b""
            typ = header.get("type")
            if typ == "audio-start":
                rate, width, ch = data.get("rate", rate), data.get("width", width), data.get("channels", ch)
            elif typ == "audio-chunk":
                audio += payload
            elif typ == "audio-stop":
                break
    if not audio:
        raise RuntimeError("OmniVoice: keine Audiodaten")
    buf = _io.BytesIO()
    with _wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(audio)
    return buf.getvalue()
# ADR-0173: download links for files the chat shows (written by the Open WebUI tool).
DATEILINK_ORDNER = REPO_ROOT / "config" / "mnemo" / "dateilinks"
DATEILINK_WURZELN = {   # container path of the tool -> host path
    "/daten/private": "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private",
    "/daten/public": "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Public",
    "/daten/archive": "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive",
    "/daten/mnemo": str(REPO_ROOT),
    "/daten/system": "/etc",
}
DATEILINK_GESPERRT = ["*/config/mnemo/zugaenge/*", "*/config/mnemo/api-clients.json", "*/config/mnemo/job-api-clients.json",
                      "*.secret", "*/.ssh/*", "*/id_rsa*", "*/id_ed25519*", "*.pem", "*.key", "/etc/shadow*", "/etc/gshadow*",
                      "*/config/mnemo/dateilinks/*"]
LOG_FILE = REPO_ROOT / "generated" / "reports" / "job-api.log"
DEFAULT_RATE_LIMIT_PER_MINUTE = 10  # lower than the Ask API's 60 -- these are expensive, slow operations

# Sprint 035 follow-up: a minimal, same-origin mobile web UI, so a phone
# browser (the actual complaint that prompted this) doesn't need raw
# curl. Deliberately served from this same service, not an externally
# hosted page -- keeps the whole thing inside the already-decided
# "home network + VPN only" boundary (ADR-0075) rather than routing a
# live API key through a third-party-hosted page.
UI_FILE = Path(__file__).resolve().parent / "static" / "job_ui.html"
WISSEN_UI_FILE = Path(__file__).resolve().parent / "static" / "wissen_ui.html"

IMPORT_UI_FILE = Path(__file__).resolve().parent / "static" / "import_ui.html"
THEME_CSS_FILE = Path(__file__).resolve().parent / "static" / "theme.css"
# ADR-0136: language switch DE/EN. The file lives in the dashboard folder (served there
# by Caddy on the app origin); this route makes it reachable when the Job API
# pages are opened directly (mnemo-jobs.*, port 9443).
I18N_JS_FILE = Path(__file__).resolve().parents[2] / "services" / "system" / "mnemo-tools" / "dashboard" / "mnemo-i18n.js"
ICLOUD_UI_FILE = Path(__file__).resolve().parent / "static" / "icloud_ui.html"
HEALTH_UI_FILE = Path(__file__).resolve().parent / "static" / "health_ui.html"
WEBFLYER_UI_FILE = Path(__file__).resolve().parent / "static" / "webflyer_ui.html"  # ADR-0142
LOGO_UI_FILE = Path(__file__).resolve().parent / "static" / "logo_ui.html"  # ADR-0153
SPRACHEN_UI_FILE = Path(__file__).resolve().parent / "static" / "sprachen_ui.html"  # ADR-0157
ANMELDEN_UI_FILE = Path(__file__).resolve().parent / "static" / "anmelden_ui.html"   # ADR-0222
MAC_UI_FILE = Path(__file__).resolve().parent / "static" / "mac_ui.html"  # ADR-0172
WERKSTATT_UI_FILE = Path(__file__).resolve().parent / "static" / "werkstatt_ui.html"  # ADR-0175
WERKSTATT_SKRIPT = REPO_ROOT / "scripts" / "agents" / "werkstatt.py"                 # ADR-0175
WERKSTATT_ZUSTAND = REPO_ROOT / "generated" / "werkstatt"
WERKSTATT_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
NETZSCAN_UI_FILE = Path(__file__).resolve().parent / "static" / "netzscan_ui.html"  # ADR-0176
NETZSCAN_SKRIPT = Path(__file__).resolve().parent / "netzscan.py"                   # ADR-0176
NETZSCAN_ZUSTAND = REPO_ROOT / "generated" / "netzscan"
NETZSCAN_ID_RE = re.compile(r"[0-9a-f]{8,32}")
KARTE_UI_FILE = Path(__file__).resolve().parent / "static" / "karte_ui.html"            # ADR-0177
KARTE_DATEI = REPO_ROOT / "config" / "mnemo" / "karte" / "daten.json"                   # places/routes, private
LEAFLET_DIR = Path(__file__).resolve().parent / "static" / "vendor" / "leaflet-1.9.4"   # map library, vendored
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
KARTE_WISSEN_SKRIPT = Path(__file__).resolve().parent / "karte_wissen.py"           # ADR-0177
KARTE_WISSEN_STATUS = REPO_ROOT / "generated" / "karte" / "wissen-status.json"
_sprach_auftraege: dict = {}   # ADR-0157: running installs {code: "läuft" | "fehler: …" | hint}
BACKUP_UI_FILE = Path(__file__).resolve().parent / "static" / "backup_ui.html"
NACHTSCHICHT_UI_FILE = Path(__file__).resolve().parent / "static" / "nachtschicht_ui.html"  # ADR-0107
KAMERAS_UI_FILE = Path(__file__).resolve().parent / "static" / "kameras_ui.html"  # ADR-0117
DREID_UI_FILE = Path(__file__).resolve().parent / "static" / "dreid_ui.html"  # ADR-0119
EXTLLM_UI_FILE = Path(__file__).resolve().parent / "static" / "externes_llm_ui.html"  # external LLM
ALARME_UI_FILE = Path(__file__).resolve().parent / "static" / "alarme_ui.html"  # ADR-0123 (Alarm-Agent)
# Secret config of the external LLM (0600, config/mnemo/zugaenge/ is gitignored).
EXTLLM_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "externes-llm.json"
EXTLLM_ANWENDEN = REPO_ROOT / "scripts" / "ki" / "externes-llm-anwenden.sh"
# <model-viewer> (Google, Apache-2.0) served locally instead of via CDN: version 4.4.0
# fetched once from cdnjs, checksum (SRI sha512) in the page and in
# static/vendor/model-viewer-4.4.0.min.js.sha512 -- no fetch at runtime.
MODEL_VIEWER_FILE = Path(__file__).resolve().parent / "static" / "vendor" / "model-viewer-4.4.0.min.js"
# ADR-0145: the same vendored WYSIWYG editor as the CMS admin area (one copy, in the CMS).
TOASTUI_DIR = Path(__file__).resolve().parents[2] / "services" / "website" / "assets" / "vendor" / "toastui"
HOME_BUTTON_FILE = REPO_ROOT / "services" / "system" / "mnemo-tools" / "shared" / "home-button.html"


# --- Helpers: background threads and HTML delivery ---------------------------
def _safe(fn, *args):
    """Hintergrund-Aufgaben: Fehler protokollieren statt den Thread sterben zu lassen."""
    try:
        fn(*args)
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"[job-api] Hintergrundaufgabe {getattr(fn, '__name__', fn)}: {exc}\n")


def _with_home_button(data: bytes) -> bytes:
    """Insert the start button back to the dashboard before </body> (sprint 036)."""
    try:
        snippet = HOME_BUTTON_FILE.read_bytes()
    except OSError:
        return data
    i = data.rfind(b"</body>")
    return data[:i] + snippet + data[i:] if i >= 0 else data + snippet

# --- Constants: LLM import and job validation --------------------------------
# 2026-11-04: LLM chat import (ChatGPT/Claude data export as ZIP, uploadable
# from a phone). The upload lands under generated/ (gitignored) -- only
# the Markdown sources generated from it go, like any other external
# source, to docs/externe-quellen/llm-import/ and knowledge/sources/.
IMPORTS_DIR = REPO_ROOT / "generated" / "llm-imports"
IMPORT_MD_DIR = EXTERNE_QUELLEN_DIR / "llm-import"
MAX_UPLOAD_BYTES = 4 * 1024 ** 3
_imports_lock = threading.Lock()
_imports: dict[str, dict] = {}  # import_id -> status (also saved as state.json)

VALID_KINDS = ("sprint", "task")
VALID_MODES = ("supervised", "autonomous")

ID_LINE_RE = re.compile(r"^ID:\s+(\S+)\s*$", re.MULTILINE)


# --- API clients, permissions, user management -------------------------------
def _load_clients() -> dict:
    if not CLIENTS_FILE.exists():
        return {}
    return json.loads(CLIENTS_FILE.read_text())


_CLIENTS = _load_clients()
_KEY_TO_CLIENT_ID = {c["key"]: client_id for client_id, c in _CLIENTS.items() if c.get("enabled", True)}
_CLIENTS_MTIME = CLIENTS_FILE.stat().st_mtime if CLIENTS_FILE.exists() else 0.0
_clients_lock = threading.Lock()


def _reload_clients_if_changed() -> None:
    """Pick up new users (ADR-0100) without a restart."""
    global _CLIENTS, _KEY_TO_CLIENT_ID, _CLIENTS_MTIME
    try:
        m = CLIENTS_FILE.stat().st_mtime
    except OSError:
        return
    if m != _CLIENTS_MTIME:
        with _clients_lock:
            _CLIENTS = _load_clients()
            _KEY_TO_CLIENT_ID = {c["key"]: cid for cid, c in _CLIENTS.items() if c.get("enabled", True)}
            _CLIENTS_MTIME = m


def _mask_path(path: str) -> str:
    """Never write a key from the URL (?key=..., for apps without custom headers) into the log."""
    if path.startswith(f"/{API_VERSION}/slicer"):
        return f"/{API_VERSION}/slicer"
    if path.startswith(f"/{API_VERSION}/studio"):
        return f"/{API_VERSION}/studio"  # No media IDs or rejected query strings in the log.
    if path.startswith(f"/{API_VERSION}/stimme"):
        return f"/{API_VERSION}/stimme"  # ADR-0212: holds the spoken sentence and the voice's name.
    path = re.sub(r"(/health/apple/auto/)[A-Za-z0-9_-]{20,}", r"\1***", path)
    return re.sub(r"([?&]key=)[^&]*", r"\1***", path)


def _is_admin(client_id: str) -> bool:
    """Clients without "scopes" are administrators (full access); with scopes only the areas named."""
    return not _CLIENTS.get(client_id, {}).get("scopes")


def _scope_allows(client_id: str, route: str) -> bool:
    scopes = _CLIENTS.get(client_id, {}).get("scopes")
    if not scopes:
        return True
    # /me and /tts are allowed for every authenticated client regardless of scope:
    # /tts (ADR-0192) just turns text into speech (the Assist voice) and is how the
    # scoped Mac app ("mac") voices its answers.
    return route in ("/me", "/tts") or any(route == f"/{sc}" or route.startswith(f"/{sc}/") for sc in scopes)


def _add_user(uid: str, name: str, scopes: list) -> dict:
    import secrets as _secrets
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", uid or ""):
        raise ValueError(t("Nutzername: nur Kleinbuchstaben, Ziffern, - und _ (z. B. nura)", "user name: only lower-case letters, digits, - and _ (e.g. nura)"))
    with _clients_lock:
        data = _load_clients()
        if uid in data:
            raise ValueError(t(f"Nutzer {uid} gibt es schon", f"user {uid} already exists"))
        key = _secrets.token_urlsafe(32)
        data[uid] = {"key": key, "enabled": True, "rate_limit_per_minute": 10, "name": name or uid, "scopes": scopes}
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()
    return {"id": uid, "name": name or uid, "scopes": scopes, "key": key}


def _bind_message_address(uid: str, adresse: str) -> None:
    """ADR-0173: the only message address a scoped key may bind (field "nachrichten_adresse")."""
    with _clients_lock:
        data = _load_clients()
        if uid not in data:
            raise ValueError(t(f"Nutzer {uid} unbekannt", f"unknown user {uid}"))
        data[uid]["nachrichten_adresse"] = adresse
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()


def _set_user_enabled(uid: str, enabled: bool) -> None:
    with _clients_lock:
        data = _load_clients()
        if uid not in data:
            raise ValueError(t(f"Nutzer {uid} unbekannt", f"unknown user {uid}"))
        if not enabled and not data[uid].get("scopes"):
            raise ValueError(t("Verwalter-Zugänge lassen sich hier nicht sperren", "administrator access can't be blocked here"))
        data[uid]["enabled"] = enabled
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()


def _remove_user(uid: str) -> None:
    """Remove a scoped client (e.g. the Mac agent's old key, ADR-0172).
    Administrator access is never removed here."""
    with _clients_lock:
        data = _load_clients()
        if uid not in data:
            return
        if not data[uid].get("scopes"):
            raise ValueError(t("Verwalter-Zugänge lassen sich hier nicht entfernen", "administrator access can't be removed here"))
        del data[uid]
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()


# --- Saving knowledge sources ------------------------------------------------
def _save_wissen_source(title: str, markdown: str, meta: dict, job: dict) -> str:
    """Store the result of a knowledge job as a source (like "Wissen per URL")."""
    sub = "recherche" if job["kind"] == "crawl" else "medien"
    folder = EXTERNE_QUELLEN_DIR / sub
    folder.mkdir(parents=True, exist_ok=True)
    host = urlparse(meta.get("origin_url") or "").netloc
    slug = _slugify(title, _slugify(host, "quelle"))[:80]
    base, n = slug, 2
    while (folder / f"{slug}.md").exists() or (KNOWLEDGE_SOURCES_DIR / f"{slug}.json").exists():
        slug, n = f"{base}-{n}", n + 1
    md_path = folder / f"{slug}.md"
    md_path.write_text(markdown)
    _chown_mnemo_agent(md_path)
    what = {"crawl": f"Recherche „{job.get('query')}“", "video": "Video", "audio": "Audio/Podcast"}.get(
        meta.get("kind") or job.get("kind"), "Medium")
    tags = list(job.get("tags") or []) + ([f"recherche:{_slugify(job['query'], 'x')}"] if job["kind"] == "crawl" else [])
    # Knowledge hub content is public material (video, podcast, web page):
    # without the "privat" checkbox explicitly public -- otherwise a private
    # topic (e.g. health, ADR-0106) would hide it automatically.
    if "privat" not in tags and "oeffentlich" not in tags:
        tags.append("oeffentlich")
    source = {
        "id": slug, "name": title[:200], "description": f"{what}: {meta.get('origin_url')}",
        "source_type": "markdown", "uri": str(md_path.relative_to(REPO_ROOT)),
        "active": True, "topics": [job["topic_id"]], "tags": tags, "priority": "low",
        "update_interval": None if job["kind"] == "media" else "P180D", "schedule": None,
        "last_successful_run": None, "last_error": None, "last_wissensobjekt_id": None, "version": 1,
        "last_known_checksum": None, "owner": job.get("client") or "admin", "config": {"encoding": "utf-8"},
        "origin_url": meta.get("origin_url"), "ingest": {k: v for k, v in meta.items() if k != "origin_url"},
    }
    KNOWLEDGE_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    f = KNOWLEDGE_SOURCES_DIR / f"{slug}.json"
    f.write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")
    _chown_mnemo_agent(f)
    return slug


# One-off: assign single-user health data (before ADR-0100) to the first administrator.
try:
    _first_admin = next((cid for cid, c in _CLIENTS.items() if not c.get("scopes")), None)
    if _first_admin and health_manager.migrate_legacy(_first_admin):
        sys.stderr.write(f"[job-api] Gesundheitsdaten nach users/{_first_admin} verschoben (ADR-0100)\n")
except Exception as _exc:  # noqa: BLE001
    sys.stderr.write(f"[job-api] Migration Gesundheitsdaten: {_exc}\n")

_rate_lock = threading.Lock()
_rate_windows: dict[tuple[str, str], deque] = defaultdict(deque)


# --- Rate limit and request log ----------------------------------------------
# Minimum per minute for the cheap buckets. The client's own limit (usually 10) is
# meant for expensive jobs; the phone alone polls four notices every 30 s.
_BUCKET_MINDESTENS = {"notification": 30, "owner_action": 30, "voice": 40, "speech": 40, "settings": 60, "music_upload": 120, "sound": 180, "games": 300, "keys": 1500}


def _extllm_anwenden() -> bool:
    """Open WebUI reads the external model from its environment: apply it in the background."""
    if not EXTLLM_ANWENDEN.exists():
        return False
    try:
        subprocess.Popen(["bash", str(EXTLLM_ANWENDEN)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def _rate_bucket(method: str, route: str) -> str:
    """Which requests share one allowance (ADR-0178/0213). Separate buckets keep
    background polling from using up what the owner taps: on 2026-12-26 a "Ja" was
    refused with 429 because opening the app had spent the shared 10 requests.
    Returns fixed names only -- never derive a bucket from user input."""
    if method == "GET" and route in ("/erinnerungen/hinweis", "/vorschlaege/hinweis", "/terminal/hinweise",
                                     "/nachrichten/hinweis/mac", "/nachrichten/hinweis/iphone",
                                     "/nachrichten/hinweis/watch"):
        return "notification"
    if method == "POST" and route in ("/erinnerungen/listen", "/mac/erinnerungen"):
        return "reminder_upload"
    # The page asks for the state of a recording every second (ADR-0225).
    if route.startswith("/ton"):
        return "sound"
    # One request per file when a whole folder of games is added (ADR-0227).
    if route.startswith("/spiele"):
        return "games"
    # One request per purchased song (ADR-0224).
    if route.startswith("/mac/musik/"):
        return "music_upload"
    # Unlocking, reading and answering inside the app.
    if route.startswith(("/nachrichten/", "/vorschlaege/", "/erinnerungen/")):
        return "owner_action"
    # The Mac reads long answers piece by piece; a refusal in between would switch to
    # the Apple voice in the middle of an answer (ADR-0192).
    if route == "/tts":
        return "speech"
    # Fast typing is several requests a second (ADR-0232); guessing the password is slowed down elsewhere.
    if route in ("/cli/eingabe", "/cli/groesse"):
        return "keys"
    # Recording a few sentences in a row takes three requests each (ADR-0212).
    if route == "/stimmen" or route.startswith("/stimme"):
        return "voice"
    # Every tap on the notifications page saves at once (ADR-0216).
    if route.startswith(("/anmeldung", "/datenschutz", "/mitteilungen", "/zeit-erinnerungen", "/gedaechtnis")):
        return "settings"
    return "general"


def _check_rate_limit(client_id: str, *, bucket: str = "general") -> bool:
    limit = max(_CLIENTS.get(client_id, {}).get("rate_limit_per_minute", DEFAULT_RATE_LIMIT_PER_MINUTE),
                _BUCKET_MINDESTENS.get(bucket, 0))
    now = time.monotonic()
    with _rate_lock:
        window = _rate_windows[(client_id, bucket)]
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
        pass
    sys.stderr.write(f"[job-api] {line}\n")


# --- General helpers ---------------------------------------------------------
def _b64(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def _slugify(text: str, fallback: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:80].rstrip("-") or fallback


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# --- Topics (knowledge/topics/) ----------------------------------------------
def _list_topics() -> list[dict]:
    topics = []
    if not KNOWLEDGE_TOPICS_DIR.exists():
        return topics
    for f in sorted(KNOWLEDGE_TOPICS_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        topics.append({"id": d.get("id", f.stem), "name": d.get("name", f.stem), "category": d.get("category", "")})
    topics.sort(key=lambda t: t["name"].lower())
    return topics


def _list_topics_full() -> list[dict]:
    """Like _list_topics(), but with description (for the AI assignment), active ones only."""
    out = []
    for f in sorted(KNOWLEDGE_TOPICS_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if d.get("active", True):
            out.append({"id": d.get("id", f.stem), "name": d.get("name", f.stem), "description": d.get("description", ""),
                        "tags": d.get("tags") or []})  # ADR-0106: [PRIVAT] marker in the AI prompt
    return out


PRIVATE_TAG = "privat"  # ADR-0082: topics/sources with this tag belong to the owner only


def _topic_is_private(topic_id: str | None) -> bool:
    """True if the topic carries the tag 'privat' -- imported sources inherit it (ADR-0082)."""
    if not topic_id:
        return False
    try:
        return PRIVATE_TAG in json.loads((KNOWLEDGE_TOPICS_DIR / f"{topic_id}.json").read_text()).get("tags", [])
    except (OSError, json.JSONDecodeError):
        return False


def _create_topic(name: str, description: str, category: str = "Domain") -> tuple[str, bool]:
    """Create a topic; returns (topic_id, newly_created). An existing id is reused."""
    topic_id = _slugify(name, "thema")
    topic_file = KNOWLEDGE_TOPICS_DIR / f"{topic_id}.json"
    if topic_file.exists():
        return topic_id, False
    now = _now_iso()
    topic = {
        "id": topic_id, "name": name, "description": description, "category": category,
        "parent_topic": None, "child_topics": [], "active": True, "tags": [topic_id],
        "priority": "medium", "version": 1, "created": now, "modified": now,
        "owner": "admin", "default_sammlung": "it",
        "default_embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "default_prompt": None, "default_llm_model": None,
    }
    KNOWLEDGE_TOPICS_DIR.mkdir(parents=True, exist_ok=True)
    topic_file.write_text(json.dumps(topic, indent=2, ensure_ascii=False) + "\n")
    _chown_mnemo_agent(topic_file)
    return topic_id, True


# --- File permissions and triggering the knowledge pipeline ------------------
def _chown_mnemo_agent(path: Path) -> None:
    # The Pipeline Controller's container runs as uid 1000 and cannot
    # write status updates to root-owned files -- same fix as
    # scripts/mnemo's cmd_wiki (this service also runs as root, see
    # module docstring).
    try:
        subprocess.run(["chown", "1000:1000", str(path)], check=False)
    except OSError:
        pass


def _trigger_pipeline_and_index() -> Path:
    # Identical background chain to `mnemo wiki publish` (scripts/mnemo,
    # cmd_wiki): Pipeline Controller, then the Qdrant index step --
    # copy-paste is deliberate here (see scripts/mnemo's own comment on
    # the Ask API/Job API split), not a shared import, so a change to
    # one path can never silently change the other's behaviour.
    PIPELINE_LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = PIPELINE_LOG_DIR / f"knowledge-url-pipeline-{time.strftime('%Y%m%d-%H%M%S')}.log"
    # ADR-0082: in batches (max. 20 sources per controller run, index after
    # each batch) -- a single run over hundreds of chats was really lost
    # completely after 3 h. The script serializes parallel calls
    # (flock), e.g. chat import + `mnemo wiki publish` at the same time.
    cmd = f"'{REPO_ROOT}/scripts/knowledge-pipeline-run.sh' > '{log_path}' 2>&1"
    subprocess.run(
        ["systemd-run", f"--unit=knowledge-url-{int(time.time())}", "--collect",
         f"--working-directory={REPO_ROOT}", "bash", "-c", cmd],
        check=False,
    )
    return log_path


# --- LLM import --------------------------------------------------------------
# Flow: upload (ZIP) -> analysis + AI suggestions (background) -> user
# confirms the mapping in the browser -> write sources (background)
# -> one pipeline round for everything. Each step runs in its
# own thread, so a locked phone/aborted request
# breaks nothing; the status is also stored as state.json on
# disk (survives a service restart, see _load_import_states).

def _save_import_state(state: dict) -> None:
    d = IMPORTS_DIR / state["id"]
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(d / "state.json")


def _update_import(import_id: str, **fields) -> dict:
    with _imports_lock:
        state = _imports[import_id]
        state.update(fields)
        _save_import_state(state)
        return state


def _load_import_states() -> None:
    if not IMPORTS_DIR.exists():
        return
    for f in IMPORTS_DIR.glob("*/state.json"):
        try:
            state = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if state.get("status") in ("analysing", "suggesting"):
            state["status"] = "failed"
            state["error"] = "Dienst wurde während der Analyse neu gestartet -- bitte erneut hochladen."
        elif state.get("status") == "importing":
            # The import is idempotent (duplicate chats are detected) -- simply start again.
            state["status"] = "interrupted"
        _imports[state["id"]] = state


def _run_import_analysis(import_id: str) -> None:
    session = IMPORTS_DIR / import_id
    try:
        parsed = llm_import.parse_export(session / "upload.zip")
    except Exception as exc:  # noqa: BLE001 -- show every kind of error to the user
        _update_import(import_id, status="failed", error=str(exc))
        return
    (session / "parsed.json").write_text(json.dumps(parsed, ensure_ascii=False))
    groups = llm_import.summarize_groups(parsed, min_messages=2)
    to_suggest = [g for g in groups if g["key"] != llm_import.UNGROUPED and g["conversations"] + g["doc_count"] > 0]
    _update_import(
        import_id, status="suggesting", provider=parsed["provider"],
        provider_label=llm_import.PROVIDER_LABELS.get(parsed["provider"], parsed["provider"]),
        total_conversations=len(parsed["conversations"]), groups=groups,
        suggest_progress={"done": 0, "total": len(to_suggest)},
    )
    topics = _list_topics_full()
    for i, g in enumerate(to_suggest, 1):
        g["suggestion"] = llm_import.suggest_for_group(g, topics)
        _update_import(import_id, groups=groups, suggest_progress={"done": i, "total": len(to_suggest)})
    _update_import(import_id, status="ready")


def _resolve_mapping_topic(entry: dict, created: list) -> str | None:
    if entry.get("new_topic") and (entry["new_topic"].get("name") or "").strip():
        nt = entry["new_topic"]
        tid, was_new = _create_topic(nt["name"].strip(), (nt.get("description") or "").strip() or nt["name"].strip(),
                                     nt.get("category") or "Domain")
        if was_new:
            created.append(tid)
        return tid
    tid = entry.get("topic_id")
    return tid if tid and (KNOWLEDGE_TOPICS_DIR / f"{tid}.json").exists() else None


def _run_import_commit(import_id: str, body: dict) -> None:
    session = IMPORTS_DIR / import_id
    try:
        parsed = json.loads((session / "parsed.json").read_text())
        provider = parsed["provider"]
        min_messages = max(1, int(body.get("min_messages", 2)))
        mapping = body.get("groups") or {}

        # 1. Determine topics (create new ones)
        created_topics: list[str] = []
        group_topic: dict[str, str | None] = {}
        group_name: dict[str, str] = {}
        auto_keys = set()
        for key, entry in mapping.items():
            if entry.get("action") == "skip":
                continue
            group_topic[key] = _resolve_mapping_topic(entry, created_topics)
            group_name[key] = (entry.get("project_name") or "").strip()
            if entry.get("auto"):
                auto_keys.add(key)
        topics_for_auto = _list_topics_full() if auto_keys else []

        index = llm_import.existing_import_index(KNOWLEDGE_SOURCES_DIR)
        now = _now_iso()
        result = {"written": 0, "updated": 0, "unchanged": 0, "skipped_short": 0, "skipped_group": 0,
                  "no_topic": 0, "auto_classified": 0, "auto_fallback": 0, "docs": 0,
                  "topics_created": created_topics}

        # Work list: conversations + project documents
        items = []
        for c in parsed["conversations"]:
            items.append(("conv", c.get("project_key") or llm_import.UNGROUPED, c))
        for key, p in parsed["projects"].items():
            for doc in p.get("docs", []):
                items.append(("doc", key, {**doc, "project_key": key}))
        _update_import(import_id, status="importing", import_progress={"done": 0, "total": len(items)}, result=result)

        for i, (kind, key, item) in enumerate(items, 1):
            if i % 20 == 0:
                _update_import(import_id, import_progress={"done": i, "total": len(items)}, result=result)
            if key not in group_topic:
                result["skipped_group"] += 1
                continue
            if kind == "conv" and len(item["messages"]) < min_messages:
                result["skipped_short"] += 1
                continue
            project_name = group_name.get(key) or ""
            if key == llm_import.UNGROUPED:
                project_name = ""
            if kind == "conv":
                item_id = item["id"]
                title = item["title"]
                content = llm_import.conversation_markdown(item, provider, project_name)
            else:
                item_id = f"doc-{key}-{item['filename']}"
                title = f"{item['filename']} ({project_name or 'Projekt'})"
                content = llm_import.project_doc_markdown(item, provider, project_name or "Projekt")

            existing = index.get(f"{provider}:{item_id}")
            if existing:
                # Re-import: only update the content (checksum
                # changes -> pipeline creates a new version), topic stays.
                try:
                    md_path = REPO_ROOT / json.loads(existing.read_text())["uri"]
                    if md_path.exists() and md_path.read_text() == content:
                        result["unchanged"] += 1
                    else:
                        md_path.parent.mkdir(parents=True, exist_ok=True)
                        md_path.write_text(content)
                        _chown_mnemo_agent(md_path)
                        result["updated"] += 1
                except (OSError, json.JSONDecodeError, KeyError):
                    result["unchanged"] += 1
                continue

            topic_id = group_topic[key]
            if kind == "conv" and key in auto_keys:
                auto_tid = llm_import.classify_conversation(item, topics_for_auto)
                if auto_tid:
                    topic_id = auto_tid
                    result["auto_classified"] += 1
                else:
                    result["auto_fallback"] += 1
            if not topic_id:
                result["no_topic"] += 1
                continue

            short_id = re.sub(r"[^a-z0-9]", "", str(item_id).lower())[-8:] or "x"
            source_id = f"{provider}-{llm_import.slugify(title, 'chat')}-{short_id}"
            folder = llm_import.slugify(project_name, "projekt") if project_name else "ohne-projekt"
            md_dir = IMPORT_MD_DIR / provider / folder
            md_dir.mkdir(parents=True, exist_ok=True)
            md_path = md_dir / f"{source_id}.md"
            md_path.write_text(content)
            _chown_mnemo_agent(md_path)
            label = llm_import.PROVIDER_LABELS.get(provider, provider)
            source = llm_import.build_source(
                source_id, title,
                f"Importiert aus {label}-Export" + (f", Projekt \"{project_name}\"" if project_name else ""),
                str(md_path.relative_to(REPO_ROOT)), topic_id,
                [t for t in (provider, "llm-import", llm_import.slugify(project_name, "") if project_name else "",
                             PRIVATE_TAG if _topic_is_private(topic_id) else "") if t],
                {"provider": provider, "item_id": item_id, "kind": kind, "project": project_name or None,
                 "import_id": import_id, "imported_at": now},
                now,
            )
            source_file = KNOWLEDGE_SOURCES_DIR / f"{source_id}.json"
            source_file.write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")
            _chown_mnemo_agent(source_file)
            index[f"{provider}:{item_id}"] = source_file
            result["docs" if kind == "doc" else "written"] += 1

        log_file = None
        if result["written"] + result["updated"] + result["docs"] > 0:
            log_file = str(_trigger_pipeline_and_index().relative_to(REPO_ROOT))
        _update_import(import_id, status="done", import_progress={"done": len(items), "total": len(items)},
                       result=result, log_file=log_file, finished=_now_iso())
    except Exception as exc:  # noqa: BLE001
        _update_import(import_id, status="failed_import", error=f"{type(exc).__name__}: {exc}")


# --- HTTP handler: basics and authentication ---------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _error(self, status: int, code: str, message: str, **extra) -> None:
        body = {"error": {"code": code, "message": message, "request_id": self.request_id}, **extra}
        self._json_response(status, body)

    def _json_response(self, status: int, body: dict, cache: bool = True) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if not cache or self.path.startswith((f"/{API_VERSION}/studio", f"/{API_VERSION}/slicer")):
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", self.request_id)
        self.send_header("X-Api-Version", API_VERSION)
        self.end_headers()
        self.wfile.write(data)
        if not cache and status == 200:
            return  # ADR-0089: dashboard polls /v1/stats every 2 s per viewer -- keep logs readable
        duration_ms = round((time.monotonic() - self._start_time) * 1000, 1)
        _log_request(
            request_id=self.request_id, client_id=getattr(self, "client_id", None),
            method=self.command, path=_mask_path(self.path), status=status, duration_ms=duration_ms,
            ip=self.client_address[0],
        )

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def _ist_intern(self) -> bool:
        """True for callers on this machine: loopback or a Docker network. A request
        that came through the proxy also arrives from a Docker address, but carries
        X-Forwarded-For -- it may stem from any device and does not count."""
        if self.headers.get("X-Forwarded-For"):
            return False
        ip = ipaddress.ip_address(self.client_address[0])
        return ip.is_loopback or ip in ipaddress.ip_network("172.16.0.0/12")

    def _authenticate(self) -> bool:
        _reload_clients_if_changed()
        key = (self.headers.get("X-Mnemo-Api-Key") or "").strip()
        if not key:   # apps that can only send "Authorization: Bearer …"
            auth = (self.headers.get("Authorization") or "").strip()
            key = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not key and "/health/apple/auto" in self.path and "?" in self.path:
            # Health Auto Export doesn't always send custom headers -> key allowed as ?key=…
            from urllib.parse import parse_qs
            key = (parse_qs(self.path.split("?", 1)[1]).get("key") or [""])[0].strip()
        m_k = re.search(r"/health/apple/auto/([A-Za-z0-9_-]{20,})", self.path)
        if not key and m_k:          # variant: key as last path segment (in case the app cuts off ?…)
            key = m_k.group(1)
            self.path = self.path.replace("/" + key, "", 1)
        if not key and "/health/apple/auto" in self.path:
            sys.stderr.write("[job-api] apple/auto ohne Schlüssel, Header: " + ", ".join(sorted(self.headers.keys())) + "\n")
        if key == anmeldung.MARKE and (self.headers.get("X-Mnemo-Api-Key") or "").strip() == key:
            # A signed-in browser (ADR-0222): the word alone is worth nothing, the cookie decides.
            # Other sites cannot send this header, so the cookie cannot be used behind the owner's back.
            key = next((c["key"] for cid, c in _CLIENTS.items() if _is_admin(cid) and c.get("enabled", True)), "") \
                if anmeldung.gueltig(self._sitzung()) else ""
        client_id = _KEY_TO_CLIENT_ID.get(key) if key else None
        if client_id is None:
            return False
        self.client_id = client_id
        return True

    def _versioned_path(self) -> str | None:
        p = self.path.split("?", 1)[0]
        while p.endswith(("%20", " ", "/")):   # e.g. an accidental trailing space in the URL in apps
            p = p[:-3] if p.endswith("%20") else p[:-1]
        prefix = f"/{API_VERSION}"
        if p == prefix:
            return ""
        if p.startswith(prefix + "/"):
            return p[len(prefix):]
        return None

    # --- Mnemo band (read-only shopping list, ADR-0204) ----------------------
    def _handle_band_einkaufen(self):
        """GET /v1/band/einkaufen -> open items of the "Einkaufen" list.

        Titles only, open entries only, capped and shortened so a narrow
        wristband display -- and the scoped "band" key -- never carry more than
        the one thing the device is for. The list name is matched case-
        insensitively and reported back as stored.
        """
        return self._json_response(200, self._einkaufsliste(), cache=False)

    def _einkaufsliste(self, max_titel: int = 40, max_eintraege: int = 40) -> dict:
        """Open items of the "Einkaufen" list, titles only, capped and shortened
        (ADR-0204/0207). Shared by the band and the Cardputer terminal. On a read
        error it returns an empty list rather than faulting the device.

        Call listen() directly, not via _safe(): _safe runs a background task and
        always returns None."""
        LISTE = "Einkaufen"
        try:
            alle = erinnerungen.listen() or {}
        except Exception:       # noqa: BLE001 -- never let a read error fault the device
            alle = {}
        name, daten = next(
            ((n, d) for n, d in alle.items() if str(n).strip().lower() == LISTE.lower()),
            (LISTE, {}))
        offen = [str(r.get("titel", "")).strip()[:max_titel]
                 for r in (daten.get("eintraege") or [])
                 if not r.get("erledigt")][:max_eintraege]
        return {"liste": name, "stand": int(daten.get("stand", 0) or 0), "eintraege": offen}

    def _handle_terminal(self, route):
        """ADR-0207: M5 Cardputer "Mnemo-Terminal", scoped client "terminal" only.

        GET  /v1/terminal/einkaufen  -> open shopping items (like the band).
        POST /v1/terminal/einkaufen {titel} -> SUGGEST an item (erinnerungen.
             vorschlagen; the owner confirms it as usual in the iPhone app --
             nothing is written to the list here).
        GET  /v1/terminal/hinweise -> open proposals (kind only), server warnings and
             "timer": [{id, in_s, text}], the running timers to ring on the device.
        POST /v1/terminal/frage {text} -> a short plain-text answer from Mnemo,
             proxied to the Ask service (RAG).
        GET  /v1/terminal/termine -> the next days from the calendar (ADR-0229).
        POST /v1/terminal/notiz {id, text} -> PROPOSE a note; confirmed in the app like
             the shopping items. The same id is accepted once.
        GET  /v1/terminal/listen -> reminder lists shared by the iPhone app, open entries.
        POST /v1/terminal/liste {id, liste, titel, aktion} -> PROPOSE an entry or a tick.
        """
        if route == "/terminal/termine" and self.command == "GET":
            try:
                return self._json_response(200, terminal_seiten.termine(), cache=False)
            except terminal_seiten.SeitenFehler as exc:
                return self._error(exc.code, "calendar_unavailable", str(exc))
        if route == "/terminal/listen" and self.command == "GET":
            return self._json_response(200, terminal_seiten.listen(), cache=False)
        if route == "/terminal/einkaufen" and self.command == "GET":
            liste = self._einkaufsliste()
            return self._json_response(200, {**liste, "wartet": terminal_seiten.einkauf_wartet(liste["liste"])}, cache=False)
        if route == "/terminal/hinweise" and self.command == "GET":
            hier = {d: mitteilungen.weg_offen(d, "terminal") for d in ("vorschlaege", "erinnerungen", "system", "backup")}
            liste = hinweise.sammeln(
                vorschlaege.offen() if hier["vorschlaege"] else [],
                erinnerungen.offene_aenderungen("iphone") if hier["erinnerungen"] else [],
                system_stats.snapshot() if hier["system"] else {},
                push_notify._read_json(push_notify.BACKUP_STATE_FILE, {}) if hier["backup"] else {},
                mitteilungen=mitteilungen.terminal_eintraege()
                + (zeit_erinnerungen.fuer_terminal() if mitteilungen.weg_offen(zeit_erinnerungen.DIENST, "terminal") else []))
            # Running timers, so the device can ring on time by itself, also without a network.
            timer = zeit_erinnerungen.laufende_timer() if mitteilungen.weg_offen(zeit_erinnerungen.TIMER_DIENST, "terminal") else []
            return self._json_response(200, {**liste, "timer": timer}, cache=False)
        if route == "/terminal/sprache" and self.command == "POST":   # push-to-talk (WAV)
            return self._handle_terminal_sprache()
        if route in ("/terminal/einkaufen", "/terminal/frage", "/terminal/notiz", "/terminal/liste") and self.command == "POST":
            if int(self.headers.get("Content-Length", 0) or 0) > (12288 if route == "/terminal/notiz" else 4096):
                return self._error(413, "too_large", t("Anfrage zu groß.", "Request too large."))
            try:
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ValueError
            except (json.JSONDecodeError, ValueError, TypeError):
                return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
            if route == "/terminal/notiz":
                try:
                    return self._json_response(201, {"notiz": terminal_seiten.notiz(body)}, cache=False)
                except (terminal_seiten.SeitenFehler, werkzeuge.WerkzeugFehler, vorschlaege.VorschlagFehler) as exc:
                    return self._error(exc.code, "invalid_request", str(exc))
            if route == "/terminal/liste":
                try:
                    return self._json_response(201, {"liste": terminal_seiten.liste_aendern(body)}, cache=False)
                except (terminal_seiten.SeitenFehler, erinnerungen.ErinnerungFehler) as exc:
                    return self._error(exc.code, "invalid_request", str(exc))
            if route == "/terminal/einkaufen":
                titel = str(body.get("titel", "")).strip()
                if not titel:
                    return self._error(400, "invalid_request", t("Titel fehlt.", "Title missing."))
                try:
                    v = erinnerungen.vorschlagen("Einkaufen", titel[:200], "hinzufuegen")
                except erinnerungen.ErinnerungFehler as exc:
                    return self._error(400, "invalid_request", str(exc))
                # A suggestion only -- the owner confirms it; push "proposal waits"
                # is sent by the Job API's reminder watcher, as for the app.
                return self._json_response(201, {"vorschlag": {"id": v.get("id"), "titel": v.get("titel")}}, cache=False)
            frage = str(body.get("text", "")).strip()[:1000]
            if not frage:
                return self._error(400, "invalid_request", t("Keine Frage.", "No question."))
            return self._json_response(200, {"antwort": self._ask_kurz(frage)}, cache=False)
        return self._error(404, "not_found", t("Unbekannte Terminal-Adresse.", "Unknown terminal address."))

    _raumgeraet = ""                                      # set if the question comes from a device in a room

    def _ask_kurz(self, frage: str) -> str:
        """Answer one terminal question, with short-term follow-up memory
        (ADR-0210). A follow-up with a back-reference ("ein Rezept dafür") is
        resolved against the recent conversation by the RAG directly -- the
        assistant agent's weiche would misroute a question that carries prior
        context. Everything else goes to the assistant agent first (weather,
        time, home AND knowledge; ADR-0115/0207), then the direct RAG."""
        cid = self._raumgeraet or self.client_id or "terminal"
        self._privat = False                              # set if private knowledge or the memory answered
        self._ton = None                                  # a sound file that is the answer (ADR-0225)
        recent = _verlauf_recent(cid)
        # "Nein, ich meinte …" asks again the right way; the misheard question is dropped (ADR-0220).
        richtig = hoerkorrektur.gemeint(frage, recent[-1][0] if recent else None)
        if richtig:
            frage, recent = richtig, recent[:-1]
            if not self._raumgeraet:
                gedaechtnis.letzten_verwerfen()
        # "Sprich: …" and "Lies mir … vor" (ADR-0215) come first, before a word in the text
        # looks like a recipe, house or weather question.
        art, inhalt = vorlesebitte(frage) or (None, "")
        if art == "text":
            _verlauf_merken(cid, frage, inhalt)           # for "Lies das noch mal vor"
            return inhalt                                 # exactly as said
        if art == "letzte":
            return recent[-1][1] if recent else t("Es gibt noch keine Antwort, die ich wiederholen kann.",
                                                  "There is no answer yet that I could repeat.")
        # ADR-0225: a sound of the library plays on the terminal itself, not in the living room.
        if art is None and (wunsch := musikbitte(frage, hoerkorrektur.raeume())) and wunsch.get("ton") and not wunsch["ort"] \
                and (klang := ton_manager.finden(wunsch["ton"])):
            self._ton = ton_manager.datei(klang["id"])
            _verlauf_merken(cid, frage, klang["titel"])
            return klang["titel"]
        # ADR-0223: music before everything that looks at single words of the title.
        if art is None and _ist_musik(frage) and (antwort := _ha_antwort(frage)):
            _verlauf_merken(cid, frage, antwort)
            return antwort
        # ADR-0218/0219: reminders and questions about earlier conversations, before a word
        # in them ("Lampe", "Rezept", "vorlesen") looks like something else. Not kept in the
        # long-term memory: answers about answers would only blur it. A device in a room neither
        # reads nor fills that memory: anybody may be asking there.
        eigene = zeit_erinnerungen.antwort(frage, cid) or (None if self._raumgeraet else gedaechtnis.antwort(frage))
        if eigene:
            self._privat = True
            _verlauf_merken(cid, frage, eigene)
            return eigene
        if art == "dokument":
            antwort = self._ask_rag(frage)                # the Ask API knows the rights of this device
            _verlauf_merken(cid, frage, antwort)
            return antwort
        # ADR-0206: own recipes (Apple Notes + link-saved) come first -- a recipe
        # question is answered from the owner's own recipes, not the web/RAG.
        if _ist_rezeptfrage(frage):
            rez = self._rezept_antwort(frage)
            if rez is not None:
                _verlauf_merken(cid, frage, rez)
                if not self._raumgeraet:
                    gedaechtnis.merken(frage, rez)
                return rez
        if recent and _ist_folgefrage(frage) and not _ist_hausbefehl(frage):
            antwort = self._ask_rag(frage, vorlauf=recent)
        else:
            # A fact the owner asked to keep in mind ("Wo steht mein Auto?") beats every other source.
            antwort = None if self._raumgeraet or _ist_hausbefehl(frage) else gedaechtnis.aus_merksaetzen(frage)
            self._privat = bool(antwort)
            if not antwort:
                # Knowledge goes straight to the Ask API: only the terminal's own key may see
                # private knowledge, Home Assistant answers everybody in the house (ADR-0106).
                ha = _ha_antwort(frage) if ist_fuers_haus(frage, hoerkorrektur.raeume()) else None
                antwort = _kuerzen(ha) if ha else self._ask_rag(frage)
        _verlauf_merken(cid, frage, antwort)
        if not self._raumgeraet and not _ist_hausbefehl(frage):    # "Licht an" is no conversation
            gedaechtnis.merken(frage, antwort)
        return antwort

    def _rezept_antwort(self, frage: str):
        """Answer a recipe question from the OWN recipes (both sources). Returns
        the answer text, or None if it is not actually a recipe lookup (then the
        normal flow continues). ADR-0206."""
        try:
            art, nutzlast = rezept_manager.suche(frage)
        except Exception:  # noqa: BLE001 -- never let the device see a stack trace
            return None
        if art is None:
            return None
        if art == "liste":
            titel = nutzlast
            if not titel:
                return t("Du hast noch keine eigenen Rezepte gespeichert.",
                         "You have no recipes of your own saved yet.")
            return _kuerzen(t(f"Du hast {len(titel)} Rezepte: ", f"You have {len(titel)} recipes: ")
                            + ", ".join(titel) + ".")
        if art == "treffer":
            r = nutzlast
            text = re.sub(r"[*_`#>]", "", r.get("text", "")).strip()
            kopf = (r.get("titel") or t("Rezept", "Recipe")).strip()
            ganz = f"{kopf}:\n{text}".strip()
            # Always in one piece (owner's wish 2026-12-27): the terminal can stop the
            # reading with a key, so a long recipe needs no parts and no "weiter".
            return _kuerzen(ganz)
        # art == "keins": none of the owner's own -> say so, then offer one from the web
        gericht = (nutzlast or "").strip()
        kopf = (t(f"Unter deinen eigenen Rezepten ist keins für {gericht}. ",
                  f"None of your own recipes is for {gericht}. ")
                if gericht else t("Dazu habe ich kein eigenes Rezept. ",
                                  "I have no recipe of your own for that. "))
        web = self._ask_rag(f"einfaches Rezept für {gericht}") if gericht else ""
        return _kuerzen((kopf + web).strip())

    def _ask_rag(self, frage: str, vorlauf: list | None = None) -> str:
        """Direct, short answer from the local Ask service (RAG). `vorlauf` (recent
        (question, answer) turns) lets the RAG resolve a follow-up before searching.
        Uses a server-side Ask key (the device never carries one)."""
        key = _terminal_ask_key()
        if not key:
            return t("Der Wissensdienst ist nicht verfügbar.", "The knowledge service is unavailable.")
        body = {"question": frage, "kurz": True}
        if self._raumgeraet:
            body["geraet"] = self._raumgeraet
        if vorlauf:
            body["vorlauf"] = [[f, a] for f, a in vorlauf]
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:5060/v1/ask",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "X-Mnemo-Api-Key": key})
            with urllib.request.urlopen(req, timeout=60) as r:
                ergebnis = json.loads(r.read() or b"{}")
            antwort = str(ergebnis.get("answer", "")).strip()
            self._privat = bool(ergebnis.get("privat"))
        except Exception:  # noqa: BLE001 -- the device should never see a stack trace
            return t("Konnte gerade nicht antworten.", "Could not answer right now.")
        antwort = re.sub(r"[*_`#>]", "", antwort)          # strip Markdown marks
        antwort = re.sub(r"\n{3,}", "\n\n", antwort).strip()
        return _kuerzen(antwort) or t("(keine Antwort)", "(no answer)")

    def _zu_wav(self, audio: bytes, ima: bool = False):
        """Transcode TTS audio (mp3/…) to a 16 kHz mono WAV for the Cardputer,
        via ffmpeg. Writes to a file (not a pipe) so ffmpeg can back-patch the RIFF
        size header -- a streamed WAV would carry a placeholder length that strict
        parsers misread. Returns the WAV bytes, or None on any failure.

        ima=True (ADR-0207, firmware 1.0.41+): encode the answer as IMA ADPCM
        (`adpcm_ima_wav`) -- about a quarter the size of 16-bit PCM, so long
        spoken answers travel far faster over the hotspot/relay. Only used when
        the device announced ADPCM support in its upload (the "mnmo"/"ton=ima"
        marker); older firmware keeps plain PCM."""
        import shutil as _shutil, subprocess as _subprocess, tempfile as _tempfile, os as _os
        ff = _shutil.which("ffmpeg")
        if not ff:
            return None
        codec = ["-c:a", "adpcm_ima_wav"]
        out = None
        try:
            fd, out = _tempfile.mkstemp(suffix=".wav", prefix="mnemo-tts-")
            _os.close(fd)
            basis = [ff, "-hide_banner", "-loglevel", "error", "-y"]
            p = _subprocess.run([*basis, "-i", "pipe:0", "-ar", "16000", "-ac", "1", out],
                                input=audio, capture_output=True, timeout=30)
            # Every voice equally loud, and enough level for ADPCM's coarse steps.
            if p.returncode == 0:
                try:
                    pegel.wav_angleichen(Path(out))
                except Exception:  # noqa: BLE001 -- better quiet than no answer
                    pass
            if p.returncode == 0 and ima:
                fd, roh = _tempfile.mkstemp(suffix=".wav", prefix="mnemo-tts-")
                _os.close(fd)
                try:
                    _os.replace(out, roh)
                    p = _subprocess.run([*basis, "-i", roh, *codec, out], capture_output=True, timeout=30)
                finally:
                    _os.unlink(roh)
            if p.returncode == 0:
                with open(out, "rb") as f:
                    data = f.read()
                if data[:4] == b"RIFF":
                    return data
        except Exception:  # noqa: BLE001
            pass
        finally:
            if out:
                try:
                    _os.unlink(out)
                except OSError:
                    pass
        return None

    def _dekodiere_pcm(self, data: bytes):
        """Decode any recording to 16 kHz mono 16-bit PCM. ffmpeg handles WAV
        (including non-standard ESP32 headers) and most containers; if it cannot
        and the body is not a RIFF container, treat it as raw 16 kHz mono PCM."""
        import shutil as _shutil, subprocess as _subprocess, tempfile as _tempfile, os as _os
        ff = _shutil.which("ffmpeg")
        if ff:
            fd, src = _tempfile.mkstemp(suffix=".bin", prefix="mnemo-stt-")
            _os.close(fd)
            try:
                with open(src, "wb") as f:
                    f.write(data)
                p = _subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-i", src,
                                     "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1"],
                                    capture_output=True, timeout=30)
                if p.returncode == 0 and len(p.stdout) > 320:
                    return p.stdout
            except Exception:  # noqa: BLE001
                pass
            finally:
                try:
                    _os.unlink(src)
                except OSError:
                    pass
        # Last resort: a headerless raw PCM stream (16 kHz mono 16-bit).
        if data[:4] != b"RIFF" and len(data) >= 320 and len(data) % 2 == 0:
            return data
        return None

    def _transkribiere_pcm(self, pcm: bytes) -> str:
        """Transcribe 16 kHz mono 16-bit PCM. Prefers the GPU Whisper service
        (Wyoming, medium-int8 on an L4, with the household vocabulary prompt ->
        accurate and fast); falls back to an in-process CPU model (small)."""
        try:
            return _wyoming_transcribe(pcm, 16000)
        except Exception:  # noqa: BLE001 -- GPU service down: fall back to the CPU model
            import io as _io, wave as _wave, tempfile as _tempfile
            buf = _io.BytesIO()
            with _wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(pcm)
            with _tempfile.TemporaryDirectory(prefix="mnemo-stt-") as tmp:
                src = str(Path(tmp) / "in.wav")
                with open(src, "wb") as f:
                    f.write(buf.getvalue())
                segments, _info = _whisper().transcribe(
                    src, language="de", initial_prompt="Mnemosyneum ist ein lokales Wissenssystem.")
                return " ".join(s.text.strip() for s in segments).strip()

    def _gesprochene_frage(self, wav: bytes) -> str | None:
        """What was said in the recording ("" = nothing recognised). None when it cannot
        be used -- then the error has already been sent."""
        # Decode WHATEVER the device sent (WAV incl. non-standard ESP32 headers,
        # or raw PCM) to canonical 16 kHz mono 16-bit PCM -- far more tolerant than
        # Python's strict wave parser (which rejected the Cardputer's recordings).
        pcm = self._dekodiere_pcm(wav)
        if not pcm:
            self._error(400, "invalid_audio", t("Aufnahme nicht lesbar.", "Recording not readable."))
            return None
        dauer = len(pcm) / 2 / 16000.0
        if dauer < 0.2:
            self._error(400, "empty", t("Aufnahme ist leer.", "Recording is empty."))
            return None
        if dauer > 62:
            self._error(400, "too_long", t("Aufnahme zu lang (max ~60 s).", "Recording too long (max ~60 s)."))
            return None
        try:
            gehoert = (self._transkribiere_pcm(pcm) or "").strip()
        except Exception:  # noqa: BLE001 -- the device should never see a 500
            self._error(503, "stt", t("Spracherkennung nicht verfügbar.", "Speech recognition unavailable."))
            return None
        vorher = _verlauf_recent(self._raumgeraet or self.client_id or "terminal")
        return hoerkorrektur.korrigieren(gehoert, vorher[-1][0] if vorher else None)      # ADR-0220

    @staticmethod
    def _sprechen(text: str) -> tuple:
        """(audio, content type) in the chosen answer voice, or (None, None)."""
        # Exactly the Voice Assist voice (HA Assist TTS, e.g. OmniVoice "lena"),
        # so the terminal sounds like the rest of the house -- not a second voice.
        try:
            res = ha_tts.synthesize(text, timeout=100)       # a long answer takes a while
            if res:
                return res
        except Exception:  # noqa: BLE001
            pass
        # Fallback: OmniVoice directly, with the SAME named voice as Assist.
        try:
            return _wyoming_synthesize(text, voice=(ha_tts._assist_stimme() or {}).get("voice")), "audio/wav"
        except Exception:  # noqa: BLE001 -- voice is optional; fall back to text
            return None, None

    @staticmethod
    def _stimme_da() -> bool:
        """Is the speech engine up? Asked before the headers promise a sound."""
        import socket as _socket
        try:
            _socket.create_connection(("127.0.0.1", 10201), timeout=1).close()
            return True
        except OSError:
            return False

    def _verbindung_weg(self) -> bool:
        """Has the other side hung up (a key at the terminal stops the reading)?"""
        import select as _select, socket as _socket
        try:
            return bool(_select.select([self.connection], [], [], 0)[0]) and not self.connection.recv(1, _socket.MSG_PEEK)
        except OSError:
            return True

    def _vorlesen_im_fluss(self, frage: str, antwort: str) -> None:
        """Text at once, then the voice sentence by sentence as one endless WAV (vorlesefluss.py,
        firmware 1.0.55+). Chunked, because only a missing last chunk tells the terminal that
        the sound broke off -- with a plain closed connection an error would look like the end."""
        self.protocol_version = "HTTP/1.1"             # for this answer only: 1.0 has no chunks
        self.close_connection = True

        def senden(daten: bytes) -> None:
            self.wfile.write(b"%x\r\n%s\r\n" % (len(daten), daten))
        try:
            self.send_response(200)
            for name, wert in (("Content-Type", "audio/wav"), ("Transfer-Encoding", "chunked"), ("Connection", "close"),
                               ("X-Frage", urllib.parse.quote(frage[:300])), ("X-Antwort", urllib.parse.quote(antwort)), ("X-Privat", "1" if self._privat else "0"),
                               ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Request-Id", self.request_id)):
                self.send_header(name, wert)
            self.end_headers()
            senden(vorlesefluss.kopf())
            for stueck in vorlesefluss.stuecke(antwort):
                if self._verbindung_weg():
                    return
                audio, _ = self._sprechen(stueck)
                wav = self._zu_wav(audio) if audio else None
                if not wav:
                    raise ValueError("keine Stimme")
                senden(vorlesefluss.bloecke(wav))
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass                                       # stopped at the terminal
        except Exception as exc:  # noqa: BLE001 -- no last chunk: the terminal says "Ton unvollständig"
            sys.stderr.write(f"[job-api] Vorlesen abgebrochen: {type(exc).__name__}\n")

    def _terminal_ton(self, frage: str, antwort: str, wav: bytes):
        """The sound itself instead of a spoken answer, with question and name in the headers."""
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(wav)))
        self.send_header("X-Frage", urllib.parse.quote(frage[:300]))
        self.send_header("X-Antwort", urllib.parse.quote(antwort))
        self.send_header("X-Privat", "0")
        self.end_headers()
        self.wfile.write(wav)

    def _handle_terminal_sprache(self):
        """ADR-0207: push-to-talk. WAV in (16 kHz mono 16-bit, <=~15 s) -> Whisper
        -> same RAG answer as /terminal/frage -> {frage, antwort}. A typed question
        (_getippte_frage) skips the recognition. With ?stimme=1
        the answer is also returned as audio (ha_tts), frage/antwort in headers;
        with &fluss=1 (and ADPCM) sentence by sentence while it is being spoken.
        X-Privat: 1 / "privat": true asks the device not to keep question, answer and
        sound: its SD card is readable without the device password.
        Never 500: every failure maps to a short, localized error."""
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch(r"[1-9][0-9]{0,6}", lengths[0])):
            return self._error(400, "invalid_length", t("Ungültige Aufnahme.", "Invalid recording."))
        size = int(lengths[0])
        if size > 2 * 1024 * 1024:        # ~60 s @ 16 kHz mono 16-bit = 1.92 MB; cap 2 MiB
            return self._error(400, "too_long", t("Aufnahme zu lang (max ~60 s).", "Recording too long (max ~60 s)."))
        wav = self.rfile.read(size)
        if len(wav) != size:
            return self._error(400, "incomplete", t("Aufnahme unvollständig.", "Incomplete recording."))
        # ADR-0207 (firmware 1.0.41+): the device announces IMA-ADPCM playback by
        # ending the upload with a "mnmo" chunk carrying "ton=ima". If present, the
        # spoken answer is sent as ADPCM (~1/4 the size); older firmware (no marker)
        # keeps PCM. ffmpeg ignores the unknown chunk when decoding the input.
        will_ima = wav.endswith(_IMA_MARKE)
        self._raumgeraet = _RAUM_GERAET if wav.removesuffix(_IMA_MARKE).endswith(_RAUM_MARKE) else ""
        frage = _getippte_frage(wav)
        if frage is None:
            frage = self._gesprochene_frage(wav)
            if frage is None:
                return                            # the error has been sent
        if not frage:
            return self._error(400, "empty", t("Nichts erkannt. Bitte deutlicher sprechen.",
                                               "Nothing recognised. Please speak more clearly."))
        antwort = self._ask_kurz(frage)
        if "1" in (parse_qs(urlparse(self.path).query).get("stimme") or []):
            if self._ton and (wav := self._zu_wav(self._ton.read_bytes(), ima=will_ima)):
                return self._terminal_ton(frage, antwort, wav)
            if will_ima and "1" in (parse_qs(urlparse(self.path).query).get("fluss") or []) and self._stimme_da():
                return self._vorlesen_im_fluss(frage, antwort)
            audio, ctype = self._sprechen(antwort)
            if audio:
                # The device plays WAV/PCM, not mp3 -> transcode to 16 kHz mono WAV.
                wav_out = self._zu_wav(audio, ima=will_ima)
                if wav_out:
                    audio, ctype = wav_out, "audio/wav"
                self.send_response(200)
                self.send_header("Content-Type", ctype or "audio/wav")
                self.send_header("Content-Length", str(len(audio)))
                self.send_header("X-Frage", urllib.parse.quote(frage[:300]))
                self.send_header("X-Antwort", urllib.parse.quote(antwort))
                self.send_header("X-Privat", "1" if self._privat else "0")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Request-Id", self.request_id)
                self.end_headers()
                return self.wfile.write(audio)
        return self._json_response(200, {"frage": frage[:300], "antwort": antwort, "privat": self._privat}, cache=False)

    # --- Routing -------------------------------------------------------------
    def _dispatch(self):
        self.request_id = str(uuid.uuid4())
        # ADR-0149: language of server texts for this request (UI choice, else browser).
        sprache.setzen(self.headers.get("X-Mnemo-Lang"), self.headers.get("Accept-Language"))
        self._start_time = time.monotonic()
        self.client_id = None

        route = self._versioned_path()
        if route is None:
            bare = self.path.split("?", 1)[0].rstrip("/")
            if bare == "/anmelden":
                return self._serve_static(ANMELDEN_UI_FILE, "text/html; charset=utf-8")
            if not self._seite_erlaubt(bare):
                return self._zur_anmeldung(self.path)
            # 2026-10-23: mnemo-knowledge.local/.fritz.box is a dedicated
            # hostname for the knowledge-adding page -- its root shows
            # that page directly (no /wissen needed), while every other
            # hostname (mnemo-jobs.*, the :9443 port address) keeps
            # showing the sprint/task UI at root, /wissen still works
            # everywhere too (kept for compatibility/bookmarks).
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            if bare == "":
                if host.startswith("mnemo-knowledge"):
                    return self._handle_wissen_ui()
                return self._handle_ui()
            if bare == "/wissen":
                return self._handle_wissen_ui()
            if bare == "/jobs":  # ADR-0105: job page under a fixed path (app origin, "/" is the dashboard there)
                return self._handle_ui()
            if bare == "/import":
                return self._serve_html(IMPORT_UI_FILE)
            if bare == "/backup":
                return self._serve_html(BACKUP_UI_FILE)
            if bare == "/icloud":
                return self._serve_html(ICLOUD_UI_FILE)
            if bare == "/gesundheit":
                return self._serve_html(HEALTH_UI_FILE)
            if bare == "/nachtschicht":  # ADR-0107: night shift + test service overview
                return self._serve_html(NACHTSCHICHT_UI_FILE)
            if bare == "/kameras":  # ADR-0117: view your own cameras (page keyless, data with key)
                return self._serve_html(KAMERAS_UI_FILE)
            if bare == "/3d":  # ADR-0119: 3D from photos (page keyless, jobs with key)
                return self._serve_html(DREID_UI_FILE)
            if bare == "/externes-llm":  # configure external LLM (page keyless, actions with key)
                return self._serve_html(EXTLLM_UI_FILE)
            if bare == "/alarme":  # ADR-0123: alarm agent (page keyless, actions with key)
                return self._serve_html(ALARME_UI_FILE)
            if bare == "/webflyer":  # ADR-0142: webflyer agent (page keyless, actions with key)
                return self._serve_html(WEBFLYER_UI_FILE)
            if bare == "/logo":  # ADR-0153: logo & SVG (page keyless, actions with key)
                return self._serve_html(LOGO_UI_FILE)
            if bare == "/sprachen":  # ADR-0157: language packs (page keyless, actions with key)
                return self._serve_html(SPRACHEN_UI_FILE)
            if bare == "/mac":  # ADR-0172: Mac agent (page keyless, actions with key)
                return self._serve_html(MAC_UI_FILE)
            if bare == "/werkstatt":  # ADR-0175: project workshop (page keyless, data and actions with key)
                return self._serve_html(WERKSTATT_UI_FILE)
            if bare == "/netzscan":  # ADR-0176: network scan (page keyless, data and actions with key)
                return self._serve_html(NETZSCAN_UI_FILE)
            if bare == "/karte":  # ADR-0177: map (page keyless, data and photos with key)
                return self._serve_html(KARTE_UI_FILE)
            if bare.startswith("/vendor/leaflet-1.9.4/"):  # ADR-0177: vendored Leaflet (js/css/images)
                return self._serve_leaflet(bare[len("/vendor/leaflet-1.9.4/"):])
            if bare.startswith("/datei/"):  # ADR-0173: original file from the chat, short-lived token
                return self._handle_datei_link(bare[len("/datei/"):])
            if bare == "/vendor/model-viewer.min.js":  # ADR-0119: 3D preview, embedded locally
                return self._serve_static(MODEL_VIEWER_FILE, "text/javascript; charset=utf-8")
            if bare == "/vendor/toastui-editor-all.min.js":  # ADR-0145: page editor on /webflyer
                return self._serve_static(TOASTUI_DIR / "toastui-editor-all.min.js", "text/javascript; charset=utf-8")
            if bare == "/vendor/toastui-editor.css":
                return self._serve_static(TOASTUI_DIR / "toastui-editor.css", "text/css; charset=utf-8")
            if bare == "/health/strava/callback":
                return self._handle_strava_callback()
            if bare == "/health":
                return self._handle_health()
            if bare == "/vendor/studio-horizon.svg":
                return self._serve_static(THEME_CSS_FILE.with_name("studio-horizon.svg"), "image/svg+xml")
            if bare == "/theme.css":  # ADR-0185: shared studio theme
                return self._serve_static(THEME_CSS_FILE, "text/css; charset=utf-8")
            if bare == "/mnemo-name.js":  # ADR-0226: chosen name of this installation
                return self._serve_static(I18N_JS_FILE.with_name("mnemo-name.js"), "text/javascript; charset=utf-8")
            if bare == "/mnemo-i18n.js":  # ADR-0136: language switch (see I18N_JS_FILE)
                return self._serve_static(I18N_JS_FILE, "text/javascript; charset=utf-8")
            self._error(404, "not_found", f"unknown or unversioned path (expected /{API_VERSION}/...)")
            return

        if route == "/health":
            return self._handle_health()
        # ADR-0089: read-only live values for the dashboard -- no API key
        # (the dashboard is a static page without one), no secrets inside,
        # served from a cached snapshot, so also exempt from the rate limit.
        if route == "/stats" and self.command == "GET":
            return self._json_response(200, system_stats.snapshot(), cache=False)
        # ADR-0226: the name of this installation; the sign-in page needs it before anybody signed in.
        if self.command == "GET" and route == "/name":
            return self._json_response(200, mnemo_name.angaben(), cache=False)
        if self.command == "GET" and route == "/name/manifest.webmanifest":
            return self._send_bytes(mnemo_name.ersetzen(I18N_JS_FILE.with_name("manifest.webmanifest").read_text()).encode(), "application/manifest+json")
        if route in ("/anmeldung", "/anmeldung/pruefen", "/anmeldung/abmelden"):   # ADR-0222
            return self._handle_anmeldung(route)
        # ADR-0193: render a PUBLIC web page with JavaScript and return its text.
        # Key-less like /stats (localhost/ai-network only, not public); the SSRF
        # defense is in the browser helper (private/loopback hosts are aborted),
        # so a URL can never reach the local services. Used by the MCP tool
        # web_seite_rendern, which reaches this from the mcpo container too.
        if route == "/web/rendern" and self.command == "POST":
            try:
                b = self._read_json()
            except (json.JSONDecodeError, ValueError, TypeError):
                return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
            return self._json_response(200, web_render.rendern(str(b.get("url", "")), b.get("max", 4000)), cache=False)
        # ADR-0213: the shared tool catalogue (read) and proposing a CHANGING tool
        # work without a key -- the catalogue reveals nothing private, a proposal
        # changes nothing on its own. Proposing is limited to callers on this
        # machine (_ist_intern: the mcpo container, the CLI); port 5070 and the
        # proxy are open to the whole home network, so anyone else needs a key.
        # Reading or CONFIRMING a proposal stays administrator-only (handled after
        # authentication, see _handle_werkzeuge).
        if (route == "/werkzeuge" and self.command == "GET") or \
                (self.command == "POST" and re.fullmatch(r"/werkzeug/[a-z0-9_]{1,60}", route)
                 and self._ist_intern()):
            return self._handle_werkzeuge(route)
        # ADR-0156: tile groups -- read without a key (the dashboard has none; only
        # group and tile names inside), saving below with an administrator key.
        if route == "/dashboard/gruppen" and self.command == "GET":
            return self._json_response(200, dashboard_gruppen.laden(), cache=False)
        # ADR-0163: tiles already sorted into the groups -- for the native iPhone app
        if route == "/dashboard/kacheln" and self.command == "GET":
            return self._json_response(200, dashboard_gruppen.kacheln(), cache=False)

        # ADR-0225: Home Assistant and Music Assistant on this server ask for a sound, fetch it and
        # pass on spoken orders; <audio src> on the page brings a ticket instead of a key.
        if route.startswith("/ton/") and self._ton_ohne_schluessel(route):
            return
        if route.startswith("/spiele/") and self._spiele_ohne_schluessel(route):      # ADR-0227
            return

        # ADR-0117: camera image/stream via a short-lived ticket in the URL -- an
        # <img src=…> cannot send a key header. The page fetches the ticket
        # beforehand with the API key (GET /v1/kameras/ticket). Without a
        # valid ticket the request falls through to the normal key auth below.
        m_med = re.fullmatch(r"/kameras/(camera\.[a-z0-9_]+)/(bild|stream)", route)
        if m_med and self.command == "GET":
            tk = (parse_qs(urlparse(self.path).query).get("ticket") or [""])[0]
            if kamera_manager.ticket_gueltig(tk):
                return self._kamera_medien(m_med.group(1), m_med.group(2))

        # ADR-0119: 3D model for <model-viewer>/download via ticket (as above;
        # the ticket is bound to the owner and expires after 10 min).
        m_3d = re.fullmatch(r"/3d/([0-9a-f]{32})/(modell\.glb|modell\.obj\.zip)", route)
        if m_3d and self.command == "GET":
            berechtigt = dreid_manager.ticket_pruefen(
                (parse_qs(urlparse(self.path).query).get("ticket") or [""])[0])
            if berechtigt:
                return self._dreid_datei(m_3d.group(1), m_3d.group(2), *berechtigt)

        # ADR-0142/0145: webflyer preview in an iframe -- no API key possible there.
        # The ticket (HMAC of the project) is part of the path: the rendered CMS
        # pages link absolutely below .../vorschau/<ticket>/ (pages, assets), so
        # every request carries it without cookies -- the sandboxed iframe has an
        # opaque origin and would not send them reliably.
        m_wfv = re.fullmatch(r"/webflyer/([0-9a-f]{16})/vorschau/([0-9a-f]{32})(?:/(.*))?", route)
        if m_wfv and self.command == "GET":
            try:
                data, ctype = webflyer_manager.vorschau(m_wfv.group(1), m_wfv.group(3) or "", m_wfv.group(2))
            except webflyer_manager.WebflyerError as exc:
                return self._error(exc.code, "webflyer", str(exc))
            return self._send_bytes(data, ctype)

        if not self._authenticate():
            self._error(401, "unauthorized", "missing or invalid X-Mnemo-Api-Key")
            return
        if not _scope_allows(self.client_id, route):
            self._error(403, "forbidden", t("dieser Zugang ist nur für bestimmte Bereiche freigegeben", "this access is only enabled for certain areas"))
            return
        # ADR-0204: shopping list for the Mnemo band (M5StickC wristband, ESP32).
        # Read-only, open items only, titles only, only the "Einkaufen" list. A
        # dedicated key with scope ["band"] reaches nothing else -- deliberately no
        # admin key on the device. The band polls this over HTTPS (same Caddy CA as
        # the dashboard, X-Mnemo-Api-Key) and shows the open items on its tiny screen.
        if route == "/band/einkaufen" and self.command == "GET":
            return self._handle_band_einkaufen()
        # ADR-0207: M5 Cardputer "Mnemo-Terminal" -- scoped client "terminal".
        if route.startswith("/terminal/"):
            # The relay poller calls from this host and records its contacts itself.
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                terminal_zustand.kontakt("direkt")
            return self._handle_terminal(route)
        if route == "/datenschutz":
            return self._handle_datenschutz()
        if route == "/cli" or route.startswith("/cli/"):                              # ADR-0232
            return self._handle_cli(route)
        if route in ("/anmeldung/passwort", "/anmeldung/beenden"):
            return self._handle_anmeldung_verwalten(route)
        if route == "/geraete/terminal":
            return self._handle_terminal_sperre()
        if route in ("/zeit-erinnerungen", "/zeit-erinnerungen/loeschen", "/gedaechtnis", "/gedaechtnis/loeschen"):
            return self._handle_gemerktes(route)
        # ADR-0192: text -> speech with the Mnemosyneum's own Piper voice (the same
        # voice as Assist), so the Mac voice feature speaks in that voice instead
        # of a macOS system voice. Proxies to the local TTS bridge (127.0.0.1:5050,
        # OpenAI-compatible, ADR-0042/0157); the bridge picks the voice matching the
        # answer language. Authenticated (the app's key); needs a valid client.
        if route == "/tts" and self.command == "POST":
            try:
                b = self._read_json()
            except (json.JSONDecodeError, ValueError, TypeError):
                return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
            text = str(b.get("text") or b.get("input") or "").strip()[:2000]
            if not text:
                return self._error(400, "bad_request", t("kein Text", "no text"))
            wunsch_stimme = str(b["voice"]) if b.get("voice") else None
            # Preferred: the Assist voice (OmniVoice via Home Assistant, ADR-0192).
            assist = ha_tts.synthesize(text, voice=wunsch_stimme)
            if assist is not None:
                return self._send_bytes(assist[0], assist[1])
            # Fallback: the local Piper bridge (de_DE-thorsten-medium).
            nutz = {"input": text}
            if wunsch_stimme:
                nutz["voice"] = wunsch_stimme
            try:
                req = urllib.request.Request("http://127.0.0.1:5050/v1/audio/speech",
                                             headers={"Content-Type": "application/json"},
                                             data=json.dumps(nutz).encode())
                with urllib.request.urlopen(req, timeout=60) as r:
                    return self._send_bytes(r.read(), r.headers.get("Content-Type", "audio/mpeg"))
            except OSError as exc:
                return self._error(503, "tts", t(f"Sprachausgabe nicht erreichbar ({exc})",
                                                 f"text-to-speech unavailable ({exc})"))
        # ADR-0197: Morgenbriefing-Konfiguration (pro Person: Zeit, Kanäle, Inhalte)
        # und ein Testversand. Nur für Verwalter -- es steuert, wer worüber
        # benachrichtigt wird, und kann eine echte Nachricht auslösen.
        if route == "/morgenbriefing/konfig" or route == "/morgenbriefing/test":
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            return self._handle_morgenbriefing(route)
        # ADR-0198: Workflow-Register (Rezepte ansehen, ausführen, planen). Nur für
        # Verwalter -- ein Rezept kann senden und (mit darf_steuern) steuern.
        if route.startswith("/workflow/"):
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            return self._handle_workflow(route)
        if route == "/me" and self.command == "GET":
            c = _CLIENTS.get(self.client_id, {})
            return self._json_response(200, {"id": self.client_id, "name": c.get("name") or self.client_id,
                                             "admin": _is_admin(self.client_id), "scopes": c.get("scopes") or []})
        if route == "/users" or route.startswith("/users/"):
            return self._handle_users(route)
        m_imp = re.fullmatch(r"/imports/([a-f0-9]{32})(/commit)?", route)
        # The page polls an import's status every few seconds --
        # exempt from the rate limit (meant for expensive actions).
        is_import_poll = self.command == "GET" and m_imp and not m_imp.group(2)
        # Backup page: read requests (overview, log, folder
        # browser) are polled/clicked often -- also exempt.
        is_backup_read = self.command == "GET" and route.startswith("/backup/")
        # Publishing: several files = several upload requests in a row.
        m_site_up = re.fullmatch(r"/backup/sites/([a-z0-9][a-z0-9-]{0,47})/upload", route)
        is_backup_read = is_backup_read or (self.command == "POST" and m_site_up is not None)
        # The iCloud page polls its status (ADR-0092).
        is_backup_read = is_backup_read or (self.command == "GET" and route == "/icloud/status")
        # Health (ADR-0099): reading and the (large) upload without rate limit.
        is_backup_read = is_backup_read or (route.startswith("/health/") and
                                            (self.command == "GET" or route in ("/health/apple/upload", "/health/apple/auto") or route.startswith("/health/apple/auto/")))
        # Pure status polls (job page and knowledge page poll every 4 s =
        # 15/min) -- observed 2026-11-11: they failed with 429 mid-poll.
        is_status_poll = self.command == "GET" and (
            re.fullmatch(r"/jobs/[a-z0-9][a-z0-9._-]*", route) is not None
            or route == "/knowledge/jobs" or route.startswith("/knowledge/jobs/")
            or route == "/nachtschicht"  # ADR-0107: the page polls the status every 5 s
            or self.path == f"/{API_VERSION}/studio"  # ADR-0183: exempt only the status poll
            or route == "/alarme"  # ADR-0123: the alarms page polls the status
            or route == "/kameras" or route.startswith("/kameras/")  # ADR-0117: images every few seconds
            or route == "/3d" or route.startswith("/3d/")  # ADR-0119: poll progress
            or route == "/webflyer" or re.fullmatch(r"/webflyer/[0-9a-f]{16}", route) is not None  # ADR-0142
            or route == "/logo" or re.fullmatch(r"/logo/[0-9a-f]{12}(?:/vorlage|/skizze|/version/\d+)?", route) is not None  # ADR-0153/0158
            or route == "/sprachen"  # ADR-0157: the page polls while a voice downloads
            or route in ("/mac", "/mac/melden")
            or route == "/werkstatt" or (route.startswith("/werkstatt/") and WERKSTATT_NAME_RE.fullmatch(route[len("/werkstatt/"):]) is not None)  # ADR-0175: page polls
            or route == "/netzscan" or (route.startswith("/netzscan/") and NETZSCAN_ID_RE.fullmatch(route[len("/netzscan/"):]) is not None)  # ADR-0176: page polls
            or route == "/karte" or route.startswith("/karte/"))  # ADR-0177: the map loads many photo thumbnails  # ADR-0172: the Mac app reports every 30 s, the page polls
        # ADR-0119: 3D photos arrive as many single uploads in a row
        is_status_poll = is_status_poll or (self.command == "POST" and re.fullmatch(r"/3d/[0-9a-f]{32}/foto", route) is not None)
        # ADR-0178. The phone polls for notifications in the background. Keep
        # those reads and list uploads independently bounded, so polling cannot
        # consume the next upload (or the owner's answer, see _rate_bucket).
        bucket = _rate_bucket(self.command, route)
        # Locking is never refused: otherwise the session would stay valid until it idles out.
        is_lock = self.command == "DELETE" and route == "/nachrichten/sitzung"
        if not (is_import_poll or is_backup_read or is_status_poll or is_lock) and not _check_rate_limit(self.client_id, bucket=bucket):
            self._error(429, "rate_limited", "too many requests, slow down")
            return

        if route == "/slicer" or route.startswith("/slicer/"):   # ADR-0205: /slicer/profil, /slicer/cura
            return self._handle_slicer()
        if route == "/rezept" or route.startswith("/rezept/"):    # ADR-0206: recipe link -> note
            return self._handle_rezept()
        if route == "/stimmen" or route == "/stimme" or route.startswith("/stimme/"):  # ADR-0212: own voices
            return self._handle_stimme(route)
        if route == "/studio" or route.startswith("/studio/"):
            return self._handle_studio(route)
        if route == "/ton" or route.startswith("/ton/"):                              # ADR-0225
            return self._handle_ton(route)
        if route == "/spiele" or route.startswith("/spiele/"):                        # ADR-0227
            return self._handle_spiele(route)
        if m_site_up and self.command == "POST":
            return self._handle_site_upload(m_site_up.group(1))
        if route.startswith("/backup/"):
            return self._handle_backup(route)
        if route.startswith("/icloud/"):
            return self._handle_icloud(route)
        if route.startswith("/health/"):
            return self._handle_health_api(route)
        if self.command == "POST" and route == "/imports":
            return self._handle_import_upload()
        if self.command == "GET" and route == "/imports":
            return self._handle_import_list()
        if is_import_poll:
            return self._handle_import_status(m_imp.group(1))
        if self.command == "POST" and m_imp and m_imp.group(2):
            return self._handle_import_commit(m_imp.group(1))

        if route == "/mitteilungen" or route.startswith("/mitteilungen/"):   # ADR-0216
            return self._handle_mitteilungen(route)
        if route.startswith("/push/"):
            return self._handle_push(route)
        if route == "/nachtschicht" or route.startswith("/nachtschicht/"):
            return self._handle_nachtschicht(route)
        if route == "/externes-llm" or route.startswith("/externes-llm/"):
            return self._handle_externes_llm(route)
        if route == "/alarme" or route.startswith("/alarme/"):
            return self._handle_alarme(route)
        if route == "/webflyer" or route.startswith("/webflyer/"):
            return self._handle_webflyer(route)
        if route == "/logo" or route.startswith("/logo/"):
            return self._handle_logo(route)
        if route == "/werkstatt" or route.startswith("/werkstatt/"):
            return self._handle_werkstatt(route)
        if route == "/netzscan" or route.startswith("/netzscan/"):
            return self._handle_netzscan(route)
        if route == "/karte" or route.startswith("/karte/"):
            return self._handle_karte(route)
        if route == "/sprachen" or route.startswith("/sprachen/"):
            return self._handle_sprachen(route)
        if route == "/mac" or route.startswith("/mac/"):
            return self._handle_mac(route)
        if route == "/nachrichten" or route.startswith("/nachrichten/"):
            return self._handle_nachrichten(route)
        if route == "/erinnerungen" or route.startswith("/erinnerungen/"):
            return self._handle_erinnerungen(route)
        if route == "/werkzeuge" or route == "/werkzeug" or route.startswith("/werkzeug/") \
                or route == "/vorschlaege" or route.startswith("/vorschlaege/"):
            return self._handle_werkzeuge(route)
        if route == "/name" and self.command == "POST":   # ADR-0226
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            try:
                return self._json_response(200, mnemo_name.setzen(self._read_json().get("name")), cache=False)
            except (ValueError, AttributeError):
                return self._error(400, "name", t("Bitte 1 bis 30 Zeichen: Buchstaben, Ziffern, Leerzeichen, Punkt, Bindestrich", "please 1 to 30 characters: letters, digits, spaces, dot, hyphen"))
        if route == "/dashboard/gruppen" and self.command == "POST":   # ADR-0156
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            try:
                return self._json_response(200, dashboard_gruppen.speichern(self._read_json()), cache=False)
            except dashboard_gruppen.GruppenFehler as exc:
                return self._error(400, "gruppen", str(exc))
        if self.command == "POST" and route == "/jobs":
            return self._handle_create_job()
        m = re.fullmatch(r"/jobs/([a-z0-9][a-z0-9._-]*)", route)
        if self.command == "GET" and m:
            return self._handle_job_status(m.group(1))
        m_cancel = re.fullmatch(r"/jobs/([a-z0-9][a-z0-9._-]*)/cancel", route)
        if self.command == "POST" and m_cancel:
            return self._handle_cancel_job(m_cancel.group(1))
        if self.command == "GET" and route == "/topics":
            return self._handle_list_topics()
        if self.command == "POST" and route == "/topics":
            return self._handle_create_topic()
        if self.command == "POST" and route == "/knowledge/sources":
            return self._handle_add_url_source()
        # ADR-0122: knowledge map (read map + refresh/forget) -- admin only.
        if route == "/knowledge/wissenskarte" or route.startswith("/knowledge/wissenskarte/"):
            return self._handle_wissenskarte(route)
        if route.startswith("/knowledge/"):
            return self._handle_wissen(route)
        if route == "/kameras" or route.startswith("/kameras/"):
            return self._handle_kameras(route)
        if route == "/3d" or route.startswith("/3d/"):
            return self._handle_dreid(route)
        self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    # --- Static pages --------------------------------------------------------
    def _handle_ui(self):
        # No auth required to load the page itself (same reasoning as
        # Vaultwarden's own login page being reachable without a session
        # yet) -- every actual action still requires the API key, which
        # the page's own JS attaches to each /v1/... call.
        try:
            data = _with_home_button(UI_FILE.read_bytes())
        except OSError as exc:
            return self._error(500, "internal_error", f"could not read UI file: {exc}")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        # Browsers (especially Safari/iOS) must never show the UI from cache
        # -- otherwise fixes reach the user only days later.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        _log_request(request_id=self.request_id, client_id=None, method=self.command,
                     path=_mask_path(self.path), status=200, duration_ms=round((time.monotonic() - self._start_time) * 1000, 1),
                     ip=self.client_address[0])

    def _handle_wissen_ui(self):
        try:
            data = _with_home_button(WISSEN_UI_FILE.read_bytes())
        except OSError as exc:
            return self._error(500, "internal_error", f"could not read UI file: {exc}")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        # Browsers (especially Safari/iOS) must never show the UI from cache
        # -- otherwise fixes reach the user only days later.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        _log_request(request_id=self.request_id, client_id=None, method=self.command,
                     path=_mask_path(self.path), status=200, duration_ms=round((time.monotonic() - self._start_time) * 1000, 1),
                     ip=self.client_address[0])

    def _serve_static(self, path: Path, content_type: str):
        try:
            data = path.read_bytes()
        except OSError as exc:
            return self._error(500, "internal_error", f"could not read file: {exc}")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(self, data: bytes, content_type: str):
        """Binary response (e.g. a camera still); never cached."""
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if content_type.startswith("image/svg"):
            # Customer SVGs (webflyer preview, ADR-0170) are cleaned on upload; opened
            # directly on this origin they still must not run anything.
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src data:")
        self.end_headers()
        self.wfile.write(data)

    # --- Cameras (ADR-0117): view your own cameras ---------------------------
    def _handle_kameras(self, route: str):
        """GET /kameras -> list · /kameras/ticket -> short-lived ticket for
        <img> requests · /kameras/<id>/bild|stream -> still image or live MJPEG.
        Read only; the actual work is done by kamera_manager (the HA token stays
        on the server). Image/stream arrive here with a key header; with a
        ticket they are served before auth already (see _dispatch)."""
        try:
            if route == "/kameras" and self.command == "GET":
                return self._json_response(200, {"kameras": kamera_manager.liste()}, cache=False)
            if route == "/kameras/ticket" and self.command == "GET":
                return self._json_response(200, {"ticket": kamera_manager.ticket_neu()}, cache=False)
            m = re.fullmatch(r"/kameras/(camera\.[a-z0-9_]+)/(bild|stream)", route)
            if m and self.command == "GET":
                return self._kamera_medien(m.group(1), m.group(2))
        except kamera_manager.KameraFehler as exc:
            return self._error(502, "kamera_fehler", str(exc))
        self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    # --- 3D from photos (ADR-0119) ---------------------------------------------
    def _handle_webflyer(self, route: str):
        """ADR-0142 -- webflyer agent:
        GET  /webflyer                   -> own projects
        POST /webflyer                   -> new project {name}
        GET  /webflyer/<id>              -> status, pages, contact, style, preview ticket
        POST /webflyer/<id>/flyer?name=  -> flyer as raw body, then the agent reads it
        POST /webflyer/<id>/inhalt       -> save {seiten: {slug: markdown}, kontakt, stil, loeschen}, rebuild
        POST /webflyer/<id>/bild?name=&logo=1 -> picture (PNG/JPG/WebP/SVG) as raw body; logo=1 = site logo (ADR-0170)
        POST /webflyer/<id>/bildloeschen -> {name} delete a picture, "logo" = back to the monogram
        POST /webflyer/<id>/adminpfad    -> {modus: zufall|standard} secret backend path instead of /admin (ADR-0171)
        POST /webflyer/<id>/neu          -> write the pages again from the flyer (overwrites edits)
        POST /webflyer/<id>/aufbau       -> {aufbau: einseitig|mehrseitig}: menu/offer on the start page or own page
        POST /webflyer/<id>/stil         -> dialog {wunsch}: agent changes style/texts
        POST /webflyer/<id>/ziel         -> {kunde_id, testort: eigen|kunde, zielordner, adresse}
        POST /webflyer/<id>/hochladen    -> protected test copy to the test location {ueberschreiben}
        POST /webflyer/<id>/uebernehmen  -> take over changes made in the site's backend (ADR-0147)
        GET/POST /webflyer/kunden        -> customers / create-update {id?, name, webspace{type, host, ...}}
        POST /webflyer/kunden/<kid>/testen | /loeschen
        GET/POST /webflyer/einstellungen -> own preview area {vorschau_verbindung, _ordner, _adresse}
        POST /webflyer/<id>/live         -> {live, geprueft: {impressum, datenschutz, preise, kontakt}}:
                                            switch live / back into protected test mode
        POST /webflyer/<id>/loeschen     -> delete project
        Work, ownership and isolation: webflyer_manager.
        ADR-0145: the coder chat's tool uses its own client (scope "webflyer" only)
        with "webflyer_alle_projekte" -- it edits the owner's projects."""
        cid = self.client_id
        admin = _is_admin(cid) or bool(_CLIENTS.get(cid, {}).get("webflyer_alle_projekte"))
        get, post = self.command == "GET", self.command == "POST"
        wm = webflyer_manager
        try:
            if route == "/webflyer" and get:
                return self._json_response(200, {"projekte": wm.liste(cid, admin)}, cache=False)
            if route == "/webflyer" and post:
                b = self._read_json()
                return self._json_response(201, wm.anlegen(str(b.get("name", "")), cid, str(b.get("kunde_id", ""))), cache=False)
            # ADR-0146: customers (with webspace login) and the own preview area -- admins only,
            # these hold login data; the coder chat's client gets no access here.
            if route.startswith("/webflyer/kunden") or route == "/webflyer/einstellungen":
                if not _is_admin(cid):
                    return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
                if route == "/webflyer/kunden" and get:
                    return self._json_response(200, {"kunden": wm.kunden_liste()}, cache=False)
                if route == "/webflyer/kunden" and post:
                    return self._json_response(200, wm.kunde_speichern(self._read_json()), cache=False)
                mk = re.fullmatch(r"/webflyer/kunden/(k[0-9a-f]{10})/(testen|loeschen)", route)
                if mk and post:
                    fn = wm.kunde_testen if mk.group(2) == "testen" else wm.kunde_loeschen
                    return self._json_response(200, fn(mk.group(1)), cache=False)
                if route == "/webflyer/einstellungen" and get:
                    return self._json_response(200, wm.einstellungen(), cache=False)
                if route == "/webflyer/einstellungen" and post:
                    return self._json_response(200, wm.einstellungen_speichern(self._read_json()), cache=False)
            m = re.fullmatch(r"/webflyer/([0-9a-f]{16})(?:/([a-z]+))?", route)
            if m:
                pid, teil = m.group(1), m.group(2)
                if teil is None and get:
                    return self._json_response(200, wm.status(pid, cid, admin), cache=False)
                if teil == "flyer" and post:
                    try:
                        laenge = int(self.headers.get("Content-Length", 0))
                    except ValueError:
                        laenge = 0
                    name = (parse_qs(urlparse(self.path).query).get("name") or [""])[0]
                    return self._json_response(200, wm.flyer_hochladen(pid, cid, admin, name, self.rfile.read, laenge), cache=False)
                if teil == "bild" and post:
                    try:
                        laenge = int(self.headers.get("Content-Length", 0))
                    except ValueError:
                        laenge = 0
                    q = parse_qs(urlparse(self.path).query)
                    return self._json_response(200, wm.medium_hochladen(pid, cid, admin, (q.get("name") or [""])[0],
                                                                        self.rfile.read, laenge,
                                                                        (q.get("logo") or [""])[0] == "1"), cache=False)
                if teil == "adminpfad" and post:
                    return self._json_response(200, wm.admin_pfad_setzen(pid, cid, admin, str(self._read_json().get("modus", ""))), cache=False)
                if teil == "bildloeschen" and post:
                    return self._json_response(200, wm.medium_loeschen(pid, cid, admin, str(self._read_json().get("name", ""))), cache=False)
                if teil == "inhalt" and post:
                    b = self._read_json()
                    return self._json_response(200, wm.speichern(pid, cid, admin, b.get("seiten"), b.get("kontakt"),
                                                                 b.get("stil"), b.get("loeschen")), cache=False)
                if teil == "neu" and post:
                    return self._json_response(200, wm.neu_aus_flyer(pid, cid, admin), cache=False)
                if teil == "aufbau" and post:
                    return self._json_response(200, wm.aufbau_setzen(pid, cid, admin, str(self._read_json().get("aufbau", ""))), cache=False)
                if teil == "stil" and post:
                    return self._json_response(200, wm.starten(pid, cid, admin, "style", str(self._read_json().get("wunsch", ""))), cache=False)
                if teil == "ziel" and post:
                    b = self._read_json()
                    return self._json_response(200, wm.ziel_speichern(pid, cid, admin, b.get("kunde_id"), b.get("testort"),
                                                                      b.get("zielordner"), b.get("adresse")), cache=False)
                if teil == "hochladen" and post:
                    return self._json_response(200, wm.hochladen(pid, cid, admin, bool(self._read_json().get("ueberschreiben"))), cache=False)
                if teil == "uebernehmen" and post:
                    return self._json_response(200, wm.uebernehmen(pid, cid, admin), cache=False)
                if teil == "live" and post:
                    b = self._read_json()
                    return self._json_response(200, wm.live_schalten(pid, cid, admin, bool(b.get("live")),
                                                                     b.get("geprueft"), bool(b.get("ueberschreiben"))), cache=False)
                if teil == "loeschen" and post:
                    return self._json_response(200, wm.loeschen(pid, cid, admin), cache=False)
        except wm.WebflyerError as exc:
            return self._error(exc.code, "webflyer", str(exc))
        except Exception as exc:  # noqa: BLE001 -- e.g. BackupError from publishing
            return self._error(400, "webflyer", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Webflyer-Endpunkt {self.command} {route}", f"unknown webflyer endpoint {self.command} {route}"))

    def _handle_mac(self, route: str):
        """ADR-0172 -- Mac agent ("Nemo für den Mac"), see mac_agent.py:
        POST /mac/melden         (Mac key or admin) heartbeat -> queued jobs
        POST /mac/ergebnis/<id>  (Mac key or admin) {ok, ausgabe}
        POST /mac/ssh            (Mac key or admin) {schluessel}: public SSH key of the app
        POST /mac/nachricht      (Mac key or admin) {text}: message; admin key = to the app,
                                 Mac key = to the server (see mac_agent.nachricht)
        POST /mac/selbst         (Mac key or admin) {werkzeug}: "run now" from the app's menu,
                                 queued like any job so it shows on /mac
        POST /mac/musik/liste    (Mac key or admin) {lieder}: purchases -> ids to fetch (ADR-0224)
        POST /mac/musik/datei    (Mac key or admin) one song as body, its id in X-Musik-Id
        POST /mac/musik/fehler   (Mac key or admin) {id, grund}: a song the Mac could not get
        POST /mac/musik          (admins) {aktiv, nochmal}: switch, try failed songs again
        POST /mac/ziel           (admins) {bereich, unterordner}: where the files land
        POST /mac/ssh/freigeben  (admins) approve the app's SSH key for that target
        POST /mac/fotos          (admins) {aktiv, immich_url, album}: photos library -> Immich
        POST /mac/icloud         (admins) {ausschliessen: [...]}: iCloud Drive folders left out
        POST /mac/zeitplan       (admins) {icloud_sync: 3, fotos_sync: 4|null}: daily hour, null = off
        GET  /mac                (admins) state, tools, recent jobs
        POST /mac/auftrag        (admins) {werkzeug, parameter}
        POST /mac/schluessel     (admins) new key with scope "mac", shown once"""
        get, post = self.command == "GET", self.command == "POST"
        try:
            if route == "/mac/melden" and post:
                return self._json_response(200, mac_agent.melden(self._read_json()), cache=False)
            m = re.fullmatch(r"/mac/ergebnis/([0-9a-f]{12})", route)
            if m and post:
                b = self._read_json()
                return self._json_response(200, mac_agent.ergebnis(m.group(1), bool(b.get("ok")), str(b.get("ausgabe", ""))), cache=False)
            if route == "/mac/nachricht" and post:
                # The direction follows the key: an administrator writes to the app,
                # the app's own key writes to the server.
                richtung = "server" if _is_admin(self.client_id) else "mac"
                return self._json_response(201, mac_agent.nachricht(str(self._read_json().get("text", "")), richtung), cache=False)
            if route == "/mac/selbst" and post:
                return self._json_response(201, mac_agent.auftrag(str(self._read_json().get("werkzeug", "")), None, "mac-app"), cache=False)
            if route == "/mac/ssh" and post:
                return self._json_response(200, mac_agent.ssh_melden(str(self._read_json().get("schluessel", ""))), cache=False)
            if route == "/mac/erinnerungen" and post:
                # ADR-0178: the Mac reports its reminder lists + applied changes (Mac key).
                return self._json_response(200, mac_agent.erinnerungen_melden(self._read_json()), cache=False)
            if route == "/mac/rezepte" and post:
                # ADR-0206: the Mac's read-only tool "rezepte_lesen" reports the whole
                # Apple Notes folder "Rezepte"; we replace our copy. Numbers only back.
                return self._json_response(200, rezept_manager.notizen_setzen(
                    (self._read_json().get("notizen")) or []), cache=False)
            if route == "/mac/musik/liste" and post:
                return self._json_response(200, musik_import.liste(self._read_json().get("lieder")), cache=False)
            if route == "/mac/musik/fehler" and post:
                b = self._read_json()
                return self._json_response(200, musik_import.fehler(str(b.get("id", "")), str(b.get("grund", ""))), cache=False)
            if route == "/mac/musik/datei" and post:
                return self._musik_datei()
            # Everything else changes or shows the agent: administrators only (not the Mac's own key).
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            if route == "/mac/erinnerungen-konfig" and post:
                # ADR-0178: which lists the Mac manages + the on/off switch (administrators only).
                b = self._read_json()
                return self._json_response(200, erinnerungen.mac_konfig_setzen(bool(b.get("aktiv")), b.get("listen") or []), cache=False)
            if route == "/mac/verlauf-grenze" and post:
                # ADR-0179: shared limit for histories/messages (administrators only).
                try:
                    return self._json_response(200, {"grenze": verlauf.grenze_setzen(self._read_json().get("grenze"))}, cache=False)
                except ValueError as exc:
                    return self._error(400, "bad_request", str(exc))
            if route == "/mac/nachrichten/leeren" and post:
                return self._json_response(200, mac_agent.nachrichten_leeren(), cache=False)   # ADR-0179
            if route == "/mac/auftraege/leeren" and post:
                return self._json_response(200, mac_agent.auftraege_leeren(), cache=False)      # ADR-0179
            if route == "/mac/postfach/leeren" and post:
                return self._json_response(200, nachrichten.leeren(), cache=False)              # ADR-0179
            if route == "/mac/nachricht-loeschen" and post:
                return self._json_response(200, mac_agent.nachricht_loeschen(str(self._read_json().get("id", ""))), cache=False)  # ADR-0180
            if route == "/mac/auftrag-loeschen" and post:
                return self._json_response(200, mac_agent.auftrag_loeschen(str(self._read_json().get("id", ""))), cache=False)    # ADR-0180
            if route == "/mac" and get:
                return self._json_response(200, mac_agent.uebersicht(), cache=False)
            if route == "/mac/auftrag" and post:
                b = self._read_json()
                return self._json_response(201, mac_agent.auftrag(str(b.get("werkzeug", "")), b.get("parameter"), self.client_id), cache=False)
            if route == "/mac/ziel" and post:
                b = self._read_json()
                return self._json_response(200, mac_agent.ziel_setzen(str(b.get("bereich", "")), str(b.get("unterordner", ""))), cache=False)
            if route == "/mac/zeitplan" and post:
                return self._json_response(200, mac_agent.zeitplan_setzen(self._read_json()), cache=False)
            if route == "/mac/icloud" and post:
                return self._json_response(200, mac_agent.icloud_setzen(self._read_json().get("ausschliessen")), cache=False)
            if route == "/mac/fotos" and post:
                b = self._read_json()
                return self._json_response(200, mac_agent.fotos_setzen(bool(b.get("aktiv")), str(b.get("immich_url", "")), str(b.get("album", ""))), cache=False)
            if route == "/mac/musik" and post:
                b = self._read_json()
                return self._json_response(200, musik_import.einstellen(bool(b.get("aktiv")), bool(b.get("nochmal"))), cache=False)
            if route == "/mac/ssh/freigeben" and post:
                return self._json_response(200, mac_agent.ssh_freigeben(), cache=False)
            if route == "/mac/schluessel" and post:
                return self._json_response(201, mac_agent.schluessel_neu(_add_user, _remove_user, _bind_message_address), cache=False)
        except (mac_agent.MacFehler, musik_import.MusikFehler) as exc:
            return self._error(exc.code, "mac", str(exc))
        except Exception as exc:  # noqa: BLE001 -- e.g. BackupError from the path check
            return self._error(400, "mac", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Mac-Endpunkt {self.command} {route}", f"unknown Mac endpoint {self.command} {route}"))

    # --- Games (ADR-0227) -------------------------------------------------------------------------------
    def _spiele_ohne_schluessel(self, route: str) -> bool:
        """Pictures and downloads: <img> and a link cannot send a key, so they carry a ticket."""
        if self.command != "GET" or not ton_manager.ticket_gueltig((parse_qs(urlparse(self.path).query).get("ticket") or [""])[0]):
            return False
        arten = {"png": "image/png", "gif": "image/gif", "jpg": "image/jpeg", "webp": "image/webp"}
        try:
            if m := re.fullmatch(r"/spiele/([0-9a-f]{16})/bild", route):
                pfad = spiele_manager.bild(m.group(1))
                self._spiele_senden(pfad.read_bytes(), arten[pfad.suffix[1:]])
            elif m := re.fullmatch(r"/spiele/frei/([\w.%~-]{1,120})/bild", route):
                daten, art = spiele_manager.frei_bild(urllib.parse.unquote(m.group(1)))
                self._spiele_senden(daten, arten[art])
            elif m := re.fullmatch(r"/spiele/([0-9a-f]{16})/datei", route):
                pfad = spiele_manager.datei(m.group(1))
                self._spiele_senden(pfad.read_bytes(), "application/octet-stream", pfad.name)
            else:
                return False
        except (spiele_manager.SpieleFehler, OSError) as exc:
            self._error(getattr(exc, "code", 404), "spiele", str(exc) if isinstance(exc, spiele_manager.SpieleFehler) else t("Nicht gefunden", "not found"))
        return True

    def _spiele_senden(self, daten: bytes, art: str, name: str = ""):
        self.send_response(200)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("X-Content-Type-Options", "nosniff")
        if name:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
        self.end_headers()
        self.wfile.write(daten)

    def _handle_spiele(self, route: str):
        """ADR-0227, administrators only:
        GET  /spiele                        library, systems, running transfer, ticket
        POST /spiele/hochladen              a file; X-Spiel-Dateiname, X-Spiel-System
        POST /spiele/<id> {titel, stern, tasten}  change          POST /spiele/<id>/loeschen
        GET  /spiele/frei?q=&system=&seite= free games      POST /spiele/frei/holen {slug, aufspielen}
        POST /spiele/wunsch {text}          free games the local model finds fitting
        GET  /spiele/geraet                 games on the handheld, free space
        POST /spiele/geraet/adresse {geraet}, /senden {ids}, /holen and /loeschen {system, datei}, /staende,
             /design {zurueck}: theme, music and start film onto the handheld"""
        get, post = self.command == "GET", self.command == "POST"
        frage = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}

        def gut(daten, code=200):
            return self._json_response(code, daten, cache=False)
        try:
            if get and route == "/spiele":
                return gut({**spiele_manager.uebersicht(), "ticket": ton_manager.ticket()})
            if get and route == "/spiele/frei":
                seite = frage.get("seite", "1")
                return gut(spiele_manager.frei_suchen(frage.get("q", ""), frage.get("system", ""), int(seite) if re.fullmatch(r"[0-9]{1,4}", seite) else 1))
            if get and route == "/spiele/geraet":
                return gut(spiele_manager.geraet())
            if post and route == "/spiele/hochladen":
                lengths = self.headers.get_all("Content-Length", [])
                if "Transfer-Encoding" in self.headers or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,11}", lengths[0]):
                    return self._error(400, "invalid_length", t("Ungültige Länge.", "Invalid length."))
                self.close_connection = True                      # a refusal leaves the body unread
                self.connection.settimeout(90)
                return gut(spiele_manager.hochladen(urllib.parse.unquote(self.headers.get("X-Spiel-Dateiname", "")), self.headers.get("X-Spiel-System", ""),
                                                    self.rfile.read, int(lengths[0])), 201)
            b = self._read_json() if post else {}
            if post and route == "/spiele/frei/holen":
                return gut(spiele_manager.frei_holen(str(b.get("slug", "")), b.get("aufspielen") is True), 201)
            if post and route == "/spiele/wunsch":
                return gut(spiele_manager.vorschlagen(b.get("text")))
            if post and (m := re.fullmatch(r"/spiele/geraet/(adresse|senden|holen|loeschen|staende|design)", route)):
                return gut({"adresse": lambda: spiele_manager.adresse_setzen(b.get("geraet")), "senden": lambda: spiele_manager.aufspielen_oder_merken(b.get("ids")),
                            "holen": lambda: spiele_manager.zurueckholen(b.get("system"), b.get("datei")),
                            "loeschen": lambda: spiele_manager.auf_geraet_loeschen(b.get("system"), b.get("datei")),
                            "design": lambda: spiele_manager.design(b.get("zurueck") is True),
                            "staende": spiele_manager.staende_sichern}[m.group(1)]())
            if post and (m := re.fullmatch(r"/spiele/([0-9a-f]{16})(/loeschen)?", route)):
                return gut(spiele_manager.loeschen(m.group(1)) if m.group(2) else spiele_manager.aendern(m.group(1), b))
        except spiele_manager.SpieleFehler as exc:
            return self._error(exc.code, "spiele", str(exc))
        except (ValueError, TypeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage.", "Invalid request."))
        return self._error(404, "not_found", t("Unbekannte Adresse.", "Unknown address."))

    # --- Sound library (ADR-0225) ---------------------------------------------------------------------
    def _ton_ohne_schluessel(self, route: str) -> bool:
        """True if the request was answered here. Only sounds and spoken orders, only from this
        machine; a listener with a ticket gets the audio, nothing else."""
        frage = parse_qs(urlparse(self.path).query)
        intern = self._ist_intern()
        try:
            if self.command in ("GET", "HEAD") and (intern or ton_manager.ticket_gueltig((frage.get("ticket") or [""])[0])):
                if m := re.fullmatch(r"/ton/([0-9a-f]{16})/ton\.mp3", route):
                    self._ton_senden(ton_manager.datei(m.group(1)), "audio/mpeg")
                    return True
                if m := re.fullmatch(r"/ton/arbeit/([0-9a-f]{16})/ton\.m4a", route):
                    self._ton_senden(ton_manager.arbeitsdatei(m.group(1)), "audio/mp4")
                    return True
                if m := re.fullmatch(r"/ton/sammlungen/([0-9a-f]{16})/([0-9]{1,4})\.mp3", route):
                    self._ton_senden(ton_sammeln.treffer_datei(m.group(1), int(m.group(2))), "audio/mpeg")
                    return True
            if intern and self.command == "GET" and route == "/ton/finden":
                self._json_response(200, {"treffer": ton_manager.finden((frage.get("q") or [""])[0][:200])}, cache=False)
                return True
            if intern and self.command == "POST" and route == "/ton/befehl":
                self._json_response(200, ton_sammeln.befehl(str(self._read_json().get("text", ""))[:500]), cache=False)
                return True
        except ton_manager.TonFehler as exc:
            self._error(exc.code, "ton", str(exc))
            return True
        return False

    def _ton_senden(self, pfad: Path, art: str):
        """A sound file; browsers and speakers jump in it, so parts have to work (Range)."""
        groesse = pfad.stat().st_size
        von, bis, code = 0, groesse - 1, 200
        if m := re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", (self.headers.get("Range") or "").strip()):
            if m.group(1):
                von, bis, code = int(m.group(1)), min(int(m.group(2) or bis), bis), 206
            elif m.group(2):
                von, code = max(0, groesse - int(m.group(2))), 206
            if von > bis:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{groesse}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(code)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(bis - von + 1))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {von}-{bis}/{groesse}")
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with pfad.open("rb") as datei:
                datei.seek(von)
                rest = bis - von + 1
                while rest and (stueck := datei.read(min(rest, 256 * 1024))):
                    self.wfile.write(stueck)
                    rest -= len(stueck)
        except (BrokenPipeError, ConnectionResetError):
            pass                                                  # the listener jumped elsewhere

    def _handle_ton(self, route: str):
        """ADR-0225, administrators only:
        GET  /ton                       library, opened recordings, collections, speakers, ticket
        POST /ton/pruefen {url}         what is behind this address?
        POST /ton/laden {url, titel, von, sekunden}   open it; sekunden records a stream
        POST /ton/hochladen             a file as body, its name in X-Ton-Dateiname
        GET  /ton/arbeit/<id>?kurve=1   state, text, waveform
        POST /ton/arbeit/<id>/(schneiden|vorschlag|stopp|schliessen)
        POST /ton/<id>                  change name, properties, description, source
        POST /ton/<id>/(loeschen|abspielen)
        GET  /ton/suchen?wort=          episodes that probably say the word
        POST /ton/sammlungen {wort, folgen, beugung, direkt, umfang}
        GET  /ton/sammlungen/<id>       POST .../(anhalten|weiter|verwerfen|uebernehmen)"""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"
        frage = parse_qs(urlparse(self.path).query)

        def gut(daten, code=200):
            return self._json_response(code, daten, cache=False)
        try:
            if get and route == "/ton":
                return gut({**ton_manager.uebersicht(), "sammlungen": ton_sammeln.sammlungen(), "ticket": ton_manager.ticket()})
            if get and route == "/ton/suchen":
                return gut(ton_sammeln.suchen((frage.get("wort") or [""])[0]))
            if post and route == "/ton/hochladen":
                lengths = self.headers.get_all("Content-Length", [])
                if "Transfer-Encoding" in self.headers or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,11}", lengths[0]):
                    return self._error(400, "invalid_length", t("Ungültige Länge.", "Invalid length."))
                self.close_connection = True                      # a refusal leaves the body unread
                self.connection.settimeout(90)
                return gut(ton_manager.hochladen(urllib.parse.unquote(self.headers.get("X-Ton-Dateiname", "")), self.rfile.read, int(lengths[0])), 201)
            if m := re.fullmatch(r"/ton/arbeit/([0-9a-f]{16})", route):
                if get:
                    return gut(ton_manager.arbeit(m.group(1), "kurve" in frage))
            b = self._read_json() if post else {}
            if post and route == "/ton/pruefen":
                return gut(ton_manager.pruefen(b.get("url")))
            if post and route == "/ton/laden":
                return gut(ton_manager.laden(b.get("url"), b.get("titel"), b.get("von"), b.get("sekunden") or 0), 201)
            if post and route == "/ton/befehl":
                return gut(ton_sammeln.befehl(str(b.get("text", ""))))
            if post and (m := re.fullmatch(r"/ton/arbeit/([0-9a-f]{16})/(schneiden|vorschlag|stopp|schliessen)", route)):
                return gut({"schneiden": lambda: ton_manager.schneiden(m.group(1), b), "vorschlag": lambda: ton_manager.vorschlag(m.group(1), b.get("text", "")),
                            "stopp": lambda: ton_manager.stopp(m.group(1)), "schliessen": lambda: ton_manager.schliessen(m.group(1))}[m.group(2)]())
            if post and route == "/ton/sammlungen":
                return gut(ton_sammeln.starten(b.get("wort"), b.get("folgen"), bool(b.get("beugung", True)), bool(b.get("direkt", True)),
                                               str(b.get("umfang") or "wort")), 201)
            if m := re.fullmatch(r"/ton/sammlungen/([0-9a-f]{16})(?:/(anhalten|weiter|verwerfen|uebernehmen))?", route):
                if get and not m.group(2):
                    return gut(ton_sammeln.sammlung(m.group(1)))
                if post and m.group(2):
                    return gut({"anhalten": ton_sammeln.anhalten, "weiter": ton_sammeln.weiter, "verwerfen": ton_sammeln.verwerfen,
                                "uebernehmen": lambda k: ton_sammeln.uebernehmen(k, b.get("nummern") or [], b.get("sprecher"))}[m.group(2)](m.group(1)))
            if post and (m := re.fullmatch(r"/ton/([0-9a-f]{16})(?:/(loeschen|abspielen))?", route)):
                if m.group(2) == "loeschen":
                    return gut(ton_manager.loeschen(m.group(1)))
                if m.group(2) == "abspielen":
                    return gut(ton_manager.abspielen(m.group(1), str(b.get("ziel", ""))))
                return gut(ton_manager.aendern(m.group(1), b))
        except ton_manager.TonFehler as exc:
            return self._error(exc.code, "ton", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        return self._error(404, "not_found", t("unbekannte Adresse", "unknown address"))

    def _musik_datei(self):
        """ADR-0224: one purchased song from the Mac, streamed to the disk and checked there."""
        lengths = self.headers.get_all("Content-Length", [])
        if "Transfer-Encoding" in self.headers or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,9}", lengths[0]):
            return self._error(400, "invalid_length", t("Ungültige Länge.", "Invalid length."))
        # A refusal before the body was read would leave its bytes on the connection.
        self.close_connection = True
        self.connection.settimeout(90)
        return self._json_response(200, musik_import.datei(self.headers.get("X-Musik-Id", ""), self.rfile.read, int(lengths[0])), cache=False)

    def _handle_nachrichten(self, route: str):
        """ADR-0173 -- message module (scripts/jobs/nachrichten.py):
        GET  /nachrichten/adressen                 the mailboxes (no key needed)
        POST /nachrichten/sitzung                  open a session (administrator key); the app unlocks with
                                                   Face ID / Touch ID on its device before it asks
        DELETE /nachrichten/sitzung                close it
        POST /nachrichten/senden  {von, an, text}  send (session token in X-Nachrichten-Sitzung)
        GET  /nachrichten/postfach/<adresse>       messages of one mailbox (session token)
        GET  /nachrichten/hinweis/<adresse>        newest message to a device, without text (key only,
                                                   for local notifications; own address or administrator)"""
        get, post = self.command == "GET", self.command == "POST"
        try:
            if route == "/nachrichten/adressen" and get:
                return self._json_response(200, {"adressen": nachrichten.adressen(), "leerlauf_sekunden": nachrichten.SITZUNG_LEERLAUF}, cache=False)
            if route == "/nachrichten/sitzung" and post:
                adresse = str(self._read_json().get("adresse", ""))
                if not _is_admin(self.client_id):
                    # A key with scope "nachrichten" may only bind the one address its client entry names
                    # ("nachrichten_adresse", e.g. the Mac app's key -> "mac"), never another device or "claude".
                    eigene = _CLIENTS.get(self.client_id, {}).get("nachrichten_adresse")
                    if not eigene or adresse != eigene:
                        return self._error(403, "forbidden", t("dieser Schlüssel darf nur seine eigene Adresse binden", "this key may only bind its own address"))
                return self._json_response(201, nachrichten.sitzung_oeffnen(adresse), cache=False)
            m = re.fullmatch(r"/nachrichten/hinweis/([a-z]+)", route)
            if m and get:
                # No session: the apps poll this in the background, where Face ID cannot be asked.
                # It never carries message text, and a device key sees only its own address.
                if not _is_admin(self.client_id) and _CLIENTS.get(self.client_id, {}).get("nachrichten_adresse") != m.group(1):
                    return self._error(403, "forbidden", t("nur die eigene Adresse", "own address only"))
                offen = mitteilungen.weg_offen("nachrichten", "app")
                return self._json_response(200, nachrichten.hinweis(m.group(1)) if offen else {"neueste": None}, cache=False)
            if route == "/nachrichten/sitzung" and self.command == "DELETE":
                nachrichten.sitzung_beenden((self.headers.get("X-Nachrichten-Sitzung") or "").strip())
                return self._json_response(200, {"ok": True}, cache=False)
            token = (self.headers.get("X-Nachrichten-Sitzung") or "").strip()
            gebunden = nachrichten.sitzung_pruefen(token)
            if gebunden is None:
                return self._error(401, "session", t("Sitzung abgelaufen oder nicht offen -- bitte neu entsperren", "session expired or not open -- unlock again"))
            if route == "/nachrichten/senden" and post:
                b = self._read_json()
                eintrag = nachrichten.senden(str(b.get("von", "")), str(b.get("an", "")), str(b.get("text", "")), str(b.get("antwort_auf", "")), gebunden=gebunden)
                return self._json_response(201, eintrag, cache=False)
            if route == "/nachrichten/loeschen" and post:
                # ADR-0180: one message (swipe to delete); only messages involving the unlocked address.
                return self._json_response(200, nachrichten.loeschen(str(self._read_json().get("id", "")), gebunden), cache=False)
            m = re.fullmatch(r"/nachrichten/postfach/([a-z]+)", route)
            if m and get:
                nur_neu = parse_qs(urlparse(self.path).query).get("neu") == ["1"]
                return self._json_response(200, {"nachrichten": nachrichten.postfach(m.group(1), nur_neu=nur_neu)}, cache=False)
        except nachrichten.NachrichtenFehler as exc:
            return self._error(exc.code, "nachrichten", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Nachrichten-Endpunkt {self.command} {route}", f"unknown message endpoint {self.command} {route}"))

    def _handle_datei_link(self, token: str):
        """ADR-0173 -- GET /datei/<token>: the original file a chat answer links to.
        The Open WebUI tool "Mnemosyneum Dateien" writes config/mnemo/dateilinks/<token>.json
        ({pfad, bis}) when it reads a file; the token is the only access and expires after
        DATEILINK_SEKUNDEN. Secrets are refused here as well (same list as in the tool)."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", token or ""):
            return self._error(404, "not_found", t("unbekannter Link", "unknown link"))
        eintrag_datei = DATEILINK_ORDNER / f"{token}.json"
        try:
            eintrag = json.loads(eintrag_datei.read_text())
        except (OSError, ValueError):
            return self._error(404, "not_found", t("Link abgelaufen oder unbekannt", "link expired or unknown"))
        if time.time() > float(eintrag.get("bis", 0)):
            eintrag_datei.unlink(missing_ok=True)
            return self._error(410, "expired", t("Link abgelaufen -- im Chat neu anfordern", "link expired -- ask again in the chat"))
        pfad = str(eintrag.get("pfad", ""))
        host_pfad = next((h + pfad[len(c):] for c, h in DATEILINK_WURZELN.items() if pfad == c or pfad.startswith(c + "/")), None)
        if host_pfad is None or any(fnmatch.fnmatch(host_pfad, m) for m in DATEILINK_GESPERRT):
            return self._error(403, "forbidden", t("Diese Datei wird nicht ausgeliefert", "this file is not served"))
        real = os.path.realpath(host_pfad)
        if not any(real == h or real.startswith(h + "/") for h in DATEILINK_WURZELN.values()) or not os.path.isfile(real):
            return self._error(404, "not_found", t("Datei nicht gefunden", "file not found"))
        typ = mimetypes.guess_type(real)[0] or "application/octet-stream"
        daten = Path(real).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{urllib.parse.quote(os.path.basename(real))}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(daten)

    def _ha_kalender(self) -> list:
        """HA-Kalender-Entities (best effort) für die Inhalts-Auswahl der Seite."""
        try:
            token = (REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret").read_text(encoding="utf-8").strip()
            req = urllib.request.Request("http://127.0.0.1:8123/api/calendars",
                                         headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=8) as r:
                return [c.get("entity_id") for c in json.loads(r.read() or b"[]") if c.get("entity_id")]
        except Exception:  # noqa: BLE001
            return []

    def _handle_workflow(self, route: str):
        """ADR-0198: Rezepte auflisten, ausführen (Trockenlauf/senden) und planen."""
        try:
            if route == "/workflow/liste" and self.command == "GET":
                reg, rez = workflow._registry(), workflow.rezepte()
                out = []
                for name, r in sorted(rez.items()):
                    e = reg.get(name, {})
                    out.append({"name": name, "titel": r.get("titel", name),
                                "beschreibung": r.get("beschreibung", ""),
                                "schritte": [s.get("typ") for s in r.get("schritte", [])],
                                "darf_steuern": bool(r.get("darf_steuern")),
                                "aktiv": bool(e.get("aktiv")), "zeit": e.get("zeit", ""),
                                "letzter_lauf": e.get("letzter_lauf", "")})
                return self._json_response(200, {"rezepte": out}, cache=False)
            if route == "/workflow/run" and self.command == "POST":
                b = self._read_json()
                r = workflow.rezepte().get(str(b.get("name", "")))
                if not r:
                    return self._error(404, "not_found", t("Rezept nicht gefunden", "recipe not found"))
                return self._json_response(200, {"spur": workflow.ausfuehren(r, trocken=not bool(b.get("senden")))},
                                           cache=False)
            if route == "/workflow/enable" and self.command == "POST":
                b = self._read_json()
                return self._json_response(200, workflow.enable(str(b.get("name", "")), b.get("zeit") or None), cache=False)
            if route == "/workflow/disable" and self.command == "POST":
                return self._json_response(200, workflow.disable(str(self._read_json().get("name", ""))), cache=False)
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        return self._error(404, "not_found", f"{self.command} {route}")

    def _handle_morgenbriefing(self, route: str):
        """ADR-0197: Morgenbriefing-Konfig lesen/schreiben + Testversand (Verwalter)."""
        konfig_datei = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "morgenbriefing.json"
        vorlage = REPO_ROOT / "config" / "mnemo" / "morgenbriefing.example.json"
        try:
            if route == "/morgenbriefing/konfig" and self.command == "GET":
                try:
                    cfg = json.loads(konfig_datei.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    try:
                        cfg = json.loads(vorlage.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        cfg = {"empfaenger": []}
                try:
                    d = erinnerungen._laden()
                    listen = sorted(set((d.get("mac_verfuegbar") or []) + list((d.get("listen") or {}).keys())))
                except Exception:  # noqa: BLE001
                    listen = []
                return self._json_response(200, {"konfig": {"empfaenger": cfg.get("empfaenger", [])},
                                                 "verfuegbar": {"listen": listen, "kalender": self._ha_kalender()}},
                                           cache=False)
            if route == "/morgenbriefing/konfig" and self.command == "POST":
                empf = self._read_json().get("empfaenger")
                if not isinstance(empf, list):
                    return self._error(400, "bad_request", t("empfaenger fehlt", "empfaenger missing"))
                konfig_datei.parent.mkdir(parents=True, exist_ok=True)
                konfig_datei.write_text(json.dumps({"empfaenger": empf}, ensure_ascii=False, indent=2), encoding="utf-8")
                os.chmod(konfig_datei, 0o600)
                erinnerungen.mac_mitnehmen([n for e in empf if isinstance(e, dict) for i in e.get("inhalte") or [] if isinstance(i, dict) for n in i.get("listen") or []])
                return self._json_response(200, {"gespeichert": len(empf)}, cache=False)
            if route == "/morgenbriefing/test" and self.command == "POST":
                name = str(self._read_json().get("name", ""))
                try:
                    cfg = json.loads(konfig_datei.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    cfg = {"empfaenger": []}
                e = next((x for x in cfg.get("empfaenger", []) if x.get("name") == name), None)
                if not e:
                    return self._error(404, "not_found", t("Empfänger nicht gefunden", "recipient not found"))
                return self._json_response(200, morgenbriefing.senden_an(e), cache=False)
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        return self._error(404, "not_found", f"{self.command} {route}")

    def _handle_werkzeuge(self, route: str):
        """ADR-0213 -- the shared tool list and the "propose, then confirm" queue.

        GET  /werkzeuge?bereich=&sprache=   the catalogue (optionally for one surface)
                                            -- read-only, no key needed (also used by the MCP server)
        POST /werkzeug/<name> {parameter, bereich}
                                            propose a CHANGING tool; nothing is applied, a proposal is
                                            queued for the app. Read-only tools are refused here (they
                                            run directly on their surface). Without a key only for
                                            callers on this machine (_ist_intern).
        GET  /vorschlaege/hinweis           {offen, neueste} badge/poll, administrator key only
        The routes below also need an open message session (X-Nachrichten-Sitzung), opened after
        Face ID / Touch ID -- the same lock as /erinnerungen, so a key alone cannot confirm:
        GET  /vorschlaege/offen             open proposals
        GET  /vorschlaege/verlauf           recently answered proposals
        POST /vorschlaege/ergebnis/<id> {ok, grund}
                                            the app reports the owner's answer. This is the confirmation
                                            boundary (ADR-0191): administrators only, never the terminal's
                                            read-only device key -- a "Yes" here runs the real action.
        """
        get, post = self.command == "GET", self.command == "POST"
        try:
            # --- catalogue (open: the list reveals nothing private) ----------
            if route == "/werkzeuge" and get:
                from urllib.parse import parse_qs
                q = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
                bereich = (q.get("bereich") or [None])[0]
                sprache = (q.get("sprache") or ["de"])[0]
                return self._json_response(200, {"werkzeuge": werkzeuge.liste(bereich, sprache)}, cache=False)

            # --- propose a changing tool (no mutation happens here) ----------
            m = re.fullmatch(r"/werkzeug/([a-z0-9_]{1,60})", route)
            if m and post:
                b = self._read_json()
                bereich = str(b.get("bereich") or "chat")
                if bereich not in werkzeuge.BEREICHE:
                    return self._error(400, "bad_request", "unbekannter Bereich")
                r = werkzeuge.ausfuehren(m.group(1), b.get("parameter") or {}, bereich, von=bereich)
                return self._json_response(201, r, cache=False)

            # --- everything below reads or answers proposals: admins only ----
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
            if route == "/vorschlaege/hinweis" and get:
                offen = mitteilungen.weg_offen("vorschlaege", "app")
                return self._json_response(200, vorschlaege.hinweis() if offen else {"offen": 0, "neueste": None}, cache=False)
            if not nachrichten.sitzung_pruefen((self.headers.get("X-Nachrichten-Sitzung") or "").strip()):
                return self._error(401, "session", t("Sitzung abgelaufen oder nicht offen -- bitte neu entsperren", "session expired or not open -- unlock again"))
            if route == "/vorschlaege/offen" and get:
                return self._json_response(200, {"offen": vorschlaege.offen()}, cache=False)
            if route == "/vorschlaege/verlauf" and get:
                return self._json_response(200, {"verlauf": vorschlaege.verlauf()}, cache=False)
            m = re.fullmatch(r"/vorschlaege/ergebnis/([0-9a-f]{12})", route)
            if m and post:
                b = self._read_json()
                return self._json_response(200, vorschlaege.ergebnis(m.group(1), bool(b.get("ok")), str(b.get("grund", ""))), cache=False)
        except (werkzeuge.WerkzeugFehler, vorschlaege.VorschlagFehler) as exc:
            return self._error(getattr(exc, "code", 400), "werkzeug", str(exc))
        return self._error(404, "not_found", "unbekannte Route")

    def _handle_erinnerungen(self, route: str):
        """ADR-0173 -- shared reminder lists (scripts/jobs/erinnerungen.py). Every route needs an open
        message session (X-Nachrichten-Sitzung), opened after Face ID / Touch ID in the app:
        GET  /erinnerungen/listen                   the last snapshot of every list
        POST /erinnerungen/listen  {name, eintraege} the app's copy of one list
        POST /erinnerungen/vorschlagen {liste, titel, aktion}  a proposed change (not applied yet)
        GET  /erinnerungen/offen                    proposals waiting for the owner's answer
        POST /erinnerungen/ergebnis/<id> {ok}       the app reports the answer
        GET  /erinnerungen/hinweis                  {offen, neueste}: count and newest id of the open
                                                    proposals, administrator key only, no session"""
        get, post = self.command == "GET", self.command == "POST"
        if route == "/erinnerungen/hinweis" and get:
            # For the native app's local notification in the background, where Face ID cannot be
            # asked: only a count and an id -- no title, no list name (they stay behind the unlock).
            if not _is_admin(self.client_id):
                return self._error(403, "forbidden", t("nur mit Verwalter-Schlüssel", "administrator key only"))
            # ADR-0178: Mac-managed lists don't notify here; ADR-0216: neither does a switched-off app.
            offen = erinnerungen.offene_aenderungen("iphone") if mitteilungen.weg_offen("erinnerungen", "app") else []
            neueste = max(offen, key=lambda e: e.get("zeit", 0))["id"] if offen else None
            return self._json_response(200, {"offen": len(offen), "neueste": neueste}, cache=False)
        token = (self.headers.get("X-Nachrichten-Sitzung") or "").strip()
        # Automatic upload (2026-12-12, owner's wish): the app may send a list snapshot in the
        # background without Face ID, with its administrator key. Only the upload -- reading
        # proposals and reporting answers still need the unlocked session.
        hintergrund_upload = route == "/erinnerungen/listen" and post and _is_admin(self.client_id)
        if not hintergrund_upload and not nachrichten.sitzung_pruefen(token):
            return self._error(401, "session", t("Sitzung abgelaufen oder nicht offen -- bitte neu entsperren", "session expired or not open -- unlock again"))
        try:
            if route == "/erinnerungen/listen" and get:
                return self._json_response(200, {"listen": erinnerungen.listen()}, cache=False)
            if route == "/erinnerungen/listen" and post:
                b = self._read_json()
                return self._json_response(201, erinnerungen.snapshot(str(b.get("name", "")), b.get("eintraege") or []), cache=False)
            if route == "/erinnerungen/vorschlagen" and post:
                b = self._read_json()
                return self._json_response(201, erinnerungen.vorschlagen(str(b.get("liste", "")), str(b.get("titel", "")), str(b.get("aktion", "hinzufuegen"))), cache=False)
            if route == "/erinnerungen/offen" and get:
                # ADR-0178: the iPhone only sees changes for its lists; Mac lists go to the Mac.
                return self._json_response(200, {"offen": erinnerungen.offene_aenderungen("iphone")}, cache=False)
            if route == "/erinnerungen/loeschen" and post:
                # ADR-0180: delete one proposal (swipe to delete in the app).
                return self._json_response(200, erinnerungen.vorschlag_loeschen(str(self._read_json().get("id", ""))), cache=False)
            m = re.fullmatch(r"/erinnerungen/ergebnis/([0-9a-f]{12})", route)
            if m and post:
                # Read the body once: a second read waits for bytes that never come, the app times
                # out and the answer ends in a broken pipe (seen 2026-12-12 with the first real "Ja").
                b = self._read_json()
                return self._json_response(200, erinnerungen.ergebnis(m.group(1), bool(b.get("ok")), str(b.get("grund", ""))), cache=False)
        except erinnerungen.ErinnerungFehler as exc:
            return self._error(exc.code, "erinnerungen", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Erinnerungs-Endpunkt {self.command} {route}", f"unknown reminder endpoint {self.command} {route}"))

    def _handle_sprachen(self, route: str):
        """ADR-0157 -- language packs (tile "Sprachen", page /sprachen):
        GET  /sprachen                      -> all languages Piper speaks, installed ones first
        POST /sprachen/<code>/installieren  -> {stimme?} voice + HA pipeline, in the background
        POST /sprachen/<code>/entfernen     -> remove voice and pipeline (German stays)
        GET  /sprachen/<code>/probe         -> sample sentence as MP3 (installed languages)
        Admins only: installs change Home Assistant."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"
        try:
            if route == "/sprachen" and get:
                return self._json_response(200, {"sprachen": sprachpakete.katalog(),
                                                 "auftraege": dict(_sprach_auftraege)}, cache=False)
            m = re.fullmatch(r"/sprachen/([a-z]{2,3})/(installieren|entfernen|probe)", route)
            if m and m.group(2) == "installieren" and post:
                code, stimme = m.group(1), str(self._read_json().get("stimme") or "") or None
                if _sprach_auftraege.get(code) == "läuft":
                    return self._error(409, "sprachen", t("Wird schon installiert.", "Already installing."))
                _sprach_auftraege[code] = "läuft"

                def installieren():   # voice files are 60-120 MB: not inside the request
                    try:
                        _sprach_auftraege[code] = sprachpakete.installieren(code, stimme).get("hinweis") or "fertig"
                    except Exception as exc:  # noqa: BLE001
                        _sprach_auftraege[code] = f"fehler: {exc}"
                threading.Thread(target=installieren, daemon=True).start()
                return self._json_response(202, {"code": code, "status": "läuft"}, cache=False)
            if m and m.group(2) == "entfernen" and post:
                _sprach_auftraege.pop(m.group(1), None)
                return self._json_response(200, sprachpakete.entfernen(m.group(1)), cache=False)
            if m and m.group(2) == "probe" and get:
                code = m.group(1)
                stimme = sprachpakete.zustand().get(code)
                if not stimme:
                    return self._error(404, "sprachen", t("Sprache nicht installiert.", "Language not installed."))
                req = urllib.request.Request("http://127.0.0.1:5050/v1/audio/speech", headers={"Content-Type": "application/json"},
                                             data=json.dumps({"input": sprachpakete.probe_text(code), "voice": stimme}).encode())
                with urllib.request.urlopen(req, timeout=60) as r:
                    return self._send_bytes(r.read(), r.headers.get("Content-Type", "audio/mpeg"))
        except sprachpakete.SprachFehler as exc:
            return self._error(400, "sprachen", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Sprachen-Endpunkt {self.command} {route}", f"unknown languages endpoint {self.command} {route}"))

    def _serve_leaflet(self, rel: str):
        """Serves the vendored Leaflet files (no key); strictly inside the leaflet dir."""
        typen = {".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}
        ziel = (LEAFLET_DIR / rel).resolve()
        if not str(ziel).startswith(str(LEAFLET_DIR.resolve()) + "/") or not ziel.is_file():
            return self._error(404, "not_found", "unknown file")
        return self._serve_static(ziel, typen.get(ziel.suffix, "application/octet-stream"))

    # --- Immich photos with GPS (read-only), for the map ---------------------------------
    def _immich_db(self, sql: str):
        r = subprocess.run(["docker", "exec", "immich-postgres", "psql", "-U", "immich", "-d", "immich",
                            "-tAF", "\x1f", "-c", sql], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        return [z.split("\x1f") for z in r.stdout.splitlines() if z]

    def _immich_upload_dir(self):
        r = subprocess.run(["docker", "inspect", "immich-server", "--format",
                            '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}'],
                           capture_output=True, text=True)
        return r.stdout.strip()

    def _handle_karte(self, route: str):
        """ADR-0177 -- map (tile "Karte", page /karte), administrators only:
        GET  /karte                 -> saved places/routes + whether photos are available
        POST /karte {orte, routen}  -> save the collection (private, config/mnemo/karte)
        GET  /karte/fotos?seit=&bis=&limit= -> own photos with GPS (from Immich, read-only)
        GET  /karte/foto/<uuid>[?gross=1]   -> the photo's thumbnail / preview from Immich
        POST /karte/wissen          -> put places/routes into the knowledge base (private)
        GET  /karte/wissen          -> status of that sync
        Places, routes and photo locations are private; everything is behind the key."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"

        if route == "/karte" and get:
            try:
                daten = json.loads(KARTE_DATEI.read_text())
            except (OSError, ValueError):
                daten = {"orte": [], "routen": []}
            immich = self._immich_db("select 1 from asset_exif where latitude is not null limit 1") is not None
            return self._json_response(200, {"orte": daten.get("orte", []), "routen": daten.get("routen", []),
                                             "fotos_verfuegbar": immich}, cache=False)
        if route == "/karte" and post:
            b = self._read_json()
            orte, routen = b.get("orte", []), b.get("routen", [])
            if not isinstance(orte, list) or not isinstance(routen, list):
                return self._error(400, "bad_request", "orte und routen müssen Listen sein")
            roh = json.dumps({"orte": orte, "routen": routen}, ensure_ascii=False)
            if len(roh) > 8 * 1024 * 1024:
                return self._error(413, "too_large", t("zu viele Daten (max. 8 MB)", "too much data (max 8 MB)"))
            KARTE_DATEI.parent.mkdir(parents=True, exist_ok=True)
            KARTE_DATEI.write_text(roh)
            try:
                os.chmod(KARTE_DATEI, 0o600)
            except OSError:
                pass
            return self._json_response(200, {"gespeichert": True, "orte": len(orte), "routen": len(routen)}, cache=False)
        if route == "/karte/fotos" and get:
            q = parse_qs(urlparse(self.path).query)
            bed = ["a.type='IMAGE'", "a.\"deletedAt\" is null", "a.visibility='timeline'", "e.latitude is not null"]
            if q.get("seit"):
                bed.append("e.\"dateTimeOriginal\" >= '%s'" % q["seit"][0].replace("'", "")[:10])
            if q.get("bis"):
                bed.append("e.\"dateTimeOriginal\" <= '%s 23:59'" % q["bis"][0].replace("'", "")[:10])
            try:
                limit = min(5000, max(1, int(q.get("limit", ["3000"])[0])))
            except ValueError:
                limit = 3000
            sql = ("select a.id::text, e.latitude::text, e.longitude::text, "
                   "coalesce(to_char(e.\"dateTimeOriginal\",'YYYY-MM-DD'),'') "
                   "from asset a join asset_exif e on e.\"assetId\"=a.id where " + " and ".join(bed) +
                   " order by e.\"dateTimeOriginal\" desc nulls last limit %d" % limit)
            rows = self._immich_db(sql)
            if rows is None:
                return self._error(503, "immich", t("Immich nicht erreichbar", "Immich not reachable"))
            fotos = [{"id": r[0], "lat": float(r[1]), "lng": float(r[2]), "zeit": r[3]} for r in rows if len(r) == 4]
            return self._json_response(200, {"fotos": fotos}, cache=False)
        if route == "/karte/wissen" and post:
            # Put the saved places/routes into the knowledge base (private), via karte_wissen.py.
            if subprocess.run(["systemctl", "is-active", "--quiet", "karte-wissen.service"]).returncode == 0:
                return self._error(409, "busy", t("läuft schon", "already running"))
            subprocess.run(["systemctl", "reset-failed", "karte-wissen.service"], capture_output=True)
            r = subprocess.run(["systemd-run", "--unit=karte-wissen", "--collect", "-p", f"WorkingDirectory={REPO_ROOT}",
                                "/usr/bin/python3", "-u", str(KARTE_WISSEN_SKRIPT)], capture_output=True, text=True)
            if r.returncode:
                return self._error(500, "start_failed", r.stderr.strip()[-300:])
            return self._json_response(202, {"gestartet": True}, cache=False)
        if route == "/karte/wissen" and get:
            try:
                z = json.loads(KARTE_WISSEN_STATUS.read_text())
            except (OSError, ValueError):
                z = {"phase": "nie"}
            z["laeuft"] = subprocess.run(["systemctl", "is-active", "--quiet", "karte-wissen.service"]).returncode == 0
            return self._json_response(200, z, cache=False)
        m = re.fullmatch(r"/karte/foto/(" + UUID_RE.pattern + r")", route)
        if m and get:
            gross = parse_qs(urlparse(self.path).query).get("gross") == ["1"]
            typ = "preview" if gross else "thumbnail"
            rows = self._immich_db("select path from asset_file where \"assetId\"='%s' and type='%s' limit 1" % (m.group(1), typ))
            if not rows:
                return self._error(404, "not_found", "no thumbnail")
            upload = self._immich_upload_dir()
            innen = rows[0][0]            # e.g. /data/thumbs/<owner>/xx/yy/<id>_thumbnail.webp
            if not upload or not innen.startswith("/data/"):
                return self._error(404, "not_found", "no file")
            host = os.path.realpath(os.path.join(upload, innen[len("/data/"):]))
            if not host.startswith(os.path.realpath(upload) + "/") or not os.path.isfile(host):
                return self._error(404, "not_found", "no file")
            try:
                data = open(host, "rb").read()
            except OSError:
                return self._error(404, "not_found", "no file")
            return self._send_bytes(data, "image/webp" if host.endswith(".webp") else "image/jpeg")
        return self._error(404, "not_found", t("unbekannter Karten-Endpunkt", "unknown map endpoint"))

    def _handle_netzscan(self, route: str):
        """ADR-0176 -- network scan (tile "Netzwerk-Scan", page /netzscan), administrators only:
        GET  /netzscan                  -> interfaces, check modules, scans (newest first)
        POST /netzscan {interfaces[], pruefungen[], os} -> start a scan (transient unit)
        GET  /netzscan/<id>             -> status and results
        POST /netzscan/<id>/abbrechen   -> stop a running scan
        The scan runs scripts/jobs/netzscan.py and only touches this server's own subnets."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"

        def werkzeug(args):
            r = subprocess.run(["python3", str(NETZSCAN_SKRIPT)] + args, cwd=str(REPO_ROOT),
                               capture_output=True, text=True, timeout=60)
            return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []

        def laeuft() -> str:
            r = subprocess.run(["systemctl", "list-units", "--plain", "--no-legend", "netzscan-*.service"],
                               capture_output=True, text=True)
            return r.stdout.split()[0].removeprefix("netzscan-").removesuffix(".service") if r.stdout.strip() else ""

        def zustand(sid: str) -> dict:
            try:
                z = json.loads((NETZSCAN_ZUSTAND / sid / "status.json").read_text())
            except (OSError, ValueError):
                z = {"id": sid, "phase": "unbekannt"}
            z["laeuft"] = laeuft() == sid
            return z

        if route == "/netzscan" and get:
            scans = sorted((d.name for d in NETZSCAN_ZUSTAND.glob("*") if d.is_dir()), reverse=True) if NETZSCAN_ZUSTAND.exists() else []
            return self._json_response(200, {"interfaces": werkzeug(["interfaces"]), "pruefungen": werkzeug(["pruefungen"]),
                                             "scans": [zustand(s) for s in scans[:20]], "laeuft": laeuft()}, cache=False)
        if route == "/netzscan" and post:
            if laeuft():
                return self._error(409, "busy", t(f"Es läuft bereits ein Scan ({laeuft()})", f"a scan is already running ({laeuft()})"))
            b = self._read_json()
            erlaubte = {i["id"] for i in werkzeug(["interfaces"]) if i.get("scanbar", True)}  # selectable sources only
            ausw = [c for c in (b.get("interfaces") or []) if c in erlaubte]
            namen = {m["name"] for m in werkzeug(["pruefungen"])}
            pruef = [n for n in (b.get("pruefungen") or []) if n in namen]
            import secrets as _s
            sid = _s.token_hex(8)
            d = NETZSCAN_ZUSTAND / sid
            d.mkdir(parents=True, exist_ok=True)
            (d / "auftrag.json").write_text(json.dumps({"interfaces": ausw, "pruefungen": pruef,
                                                        "os": bool(b.get("os", True))}, ensure_ascii=False))
            subprocess.run(["systemctl", "reset-failed", f"netzscan-{sid}.service"], capture_output=True)
            r = subprocess.run(["systemd-run", f"--unit=netzscan-{sid}", "--collect", "-p", f"WorkingDirectory={REPO_ROOT}",
                                "/usr/bin/python3", "-u", str(NETZSCAN_SKRIPT), "start", sid], capture_output=True, text=True)
            if r.returncode:
                return self._error(500, "start_failed", r.stderr.strip()[-300:])
            return self._json_response(202, {"id": sid}, cache=False)
        m = re.fullmatch(r"/netzscan/([0-9a-f]{8,32})(?:/(abbrechen))?", route)
        if not m:
            return self._error(404, "not_found", t("unbekannter Scan-Endpunkt", "unknown scan endpoint"))
        sid, aktion = m.group(1), m.group(2)
        if not (NETZSCAN_ZUSTAND / sid).is_dir():
            return self._error(404, "not_found", t("unbekannter Scan", "unknown scan"))
        if aktion == "abbrechen" and post:
            subprocess.run(["systemctl", "stop", f"netzscan-{sid}.service"], capture_output=True)
            return self._json_response(200, {"gestoppt": sid}, cache=False)
        if aktion is None and get:
            return self._json_response(200, zustand(sid), cache=False)
        return self._error(405, "method", t("Methode nicht erlaubt", "method not allowed"))

    def _handle_werkstatt(self, route: str):
        """ADR-0175 -- project workshop (tile "Projektwerkstatt", page /werkstatt), administrators only:
        GET  /werkstatt                      -> projects with their status
        POST /werkstatt {name, wunsch}       -> new project: Claude plans, the local coder builds
        GET  /werkstatt/<name>               -> status, log, open review request
        POST /werkstatt/<name>/hinweis {text}-> the owner's hint for a stuck part, then continue
        POST /werkstatt/<name>/weiter        -> continue without a new hint, also after a stop
        POST /werkstatt/<name>/aendern {text}-> work on an existing project (ADR-0230)
        POST /werkstatt/<name>/version {nr}  -> take an earlier finished version again
        POST /werkstatt/<name>/anhalten      -> stop the run; what is finished stays
        Runs as a transient unit "werkstatt-<name>" (scripts/agents/werkstatt.py); one at a time,
        the coder and the GPU are shared."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"

        def laeuft() -> str:
            r = subprocess.run(["systemctl", "list-units", "--plain", "--no-legend", "werkstatt-*.service"],
                               capture_output=True, text=True)
            return r.stdout.split()[0].removeprefix("werkstatt-").removesuffix(".service") if r.stdout.strip() else ""

        def starten(name: str, befehl: str, *zusatz: str):
            if laeuft():
                return self._error(409, "busy", t(f"Die Werkstatt arbeitet gerade an „{laeuft()}“", f"the workshop is busy with “{laeuft()}”"))
            subprocess.run(["systemctl", "reset-failed", f"werkstatt-{name}.service"], capture_output=True)
            r = subprocess.run(["systemd-run", f"--unit=werkstatt-{name}", "--collect", "-p", f"WorkingDirectory={REPO_ROOT}",
                                "/usr/bin/python3", "-u", str(WERKSTATT_SKRIPT), befehl, name, *zusatz], capture_output=True, text=True)
            if r.returncode:
                return self._error(500, "start_failed", r.stderr.strip()[-300:])
            return self._json_response(202, {"name": name, "gestartet": befehl}, cache=False)

        def zustand(name: str) -> dict:
            d = WERKSTATT_ZUSTAND / name
            try:
                z = json.loads((d / "status.json").read_text())
            except (OSError, ValueError):
                z = {"projekt": name, "phase": "wartet auf Start"}
            z["laeuft"] = laeuft() == name
            if not z["laeuft"] and re.match(r"läuft|Claude plant|Abnahme prüfen", z.get("phase", "")):
                z["phase"] = "unterbrochen"            # e.g. a restart of the server in the middle
            anfragen = sorted(d.glob("review-*.md"), key=lambda f: f.stat().st_mtime)
            if anfragen and "wartet auf Review" in z.get("phase", ""):
                z["review_anfrage"] = anfragen[-1].read_text()[:4000]
            erg = Path("/srv/mnemo-ki/veroeffentlicht") / name
            z["ergebnis_url"] = f"/werkstatt-ergebnis/{name}/" if (erg / "index.html").exists() else ""
            z["zip_url"] = f"/werkstatt-ergebnis/{name}/{name}.zip" if (erg / f"{name}.zip").exists() else ""
            try:
                z["wunsch"] = (d / "wunsch.md").read_text()[:8000]
            except OSError:
                pass
            return z

        if route == "/werkstatt" and get:
            namen = sorted((p.name for p in WERKSTATT_ZUSTAND.glob("*") if p.is_dir()), reverse=True) if WERKSTATT_ZUSTAND.exists() else []
            projekte = sorted((zustand(n) for n in namen), key=lambda z: str(z.get("aktualisiert", "9")), reverse=True)   # last worked on first
            return self._json_response(200, {"projekte": projekte, "laeuft": laeuft()}, cache=False)
        if route == "/werkstatt" and post:
            b = self._read_json()
            name, wunsch = str(b.get("name", "")).strip().lower(), str(b.get("wunsch", "")).strip()
            if not WERKSTATT_NAME_RE.fullmatch(name):
                return self._error(400, "bad_request", t("Name: Kleinbuchstaben, Ziffern, Bindestrich (2–41 Zeichen)", "name: lower-case letters, digits, hyphen"))
            if len(wunsch) < 20 or len(wunsch) > 8000:
                return self._error(400, "bad_request", t("Bitte den Wunsch in 20 bis 8000 Zeichen beschreiben", "describe the wish in 20 to 8000 characters"))
            d = WERKSTATT_ZUSTAND / name
            if d.exists():
                return self._error(409, "exists", t("Ein Projekt mit diesem Namen gibt es schon", "a project with this name exists"))
            d.mkdir(parents=True)
            (d / "wunsch.md").write_text(wunsch + "\n")
            return starten(name, "planen")
        m = re.fullmatch(r"/werkstatt/([a-z0-9][a-z0-9-]{1,40})(?:/(hinweis|weiter|aendern|version|anhalten))?", route)
        if not m:
            return self._error(404, "not_found", t("unbekannter Werkstatt-Endpunkt", "unknown workshop endpoint"))
        name, aktion = m.group(1), m.group(2)
        if not (WERKSTATT_ZUSTAND / name).is_dir():
            return self._error(404, "not_found", t("unbekanntes Projekt", "unknown project"))
        if aktion is None and get:
            return self._json_response(200, zustand(name), cache=False)
        if aktion == "hinweis" and post:
            text = str(self._read_json().get("text", "")).strip()
            if not text:
                return self._error(400, "bad_request", t("Hinweis fehlt", "hint missing"))
            z = zustand(name)
            teil = next((n for n, tz in z.get("teile", {}).items() if tz.get("stand") == "wartet auf Review"), "")
            if not teil:
                return self._error(409, "not_waiting", t("Kein Teil wartet auf einen Hinweis", "no part waits for a hint"))
            (WERKSTATT_ZUSTAND / name / f"hinweis-{teil}.md").write_text(text[:4000] + "\n")
            return starten(name, "weiter")
        if aktion == "weiter" and post:
            return starten(name, "weiter")
        if aktion == "aendern" and post:
            text = str(self._read_json().get("text", "")).strip()
            if len(text) < 10 or len(text) > 4000:
                return self._error(400, "bad_request", t("Bitte in 10 bis 4000 Zeichen beschreiben, was anders werden soll", "describe in 10 to 4000 characters what should change"))
            if not laeuft():                           # a running change must not lose its text
                (WERKSTATT_ZUSTAND / name / "aenderung.md").write_text(text + "\n")
            return starten(name, "aendern")
        if aktion == "version" and post:
            nr = self._read_json().get("nr")
            if not isinstance(nr, int) or nr not in [v.get("nr") for v in zustand(name).get("versionen", [])]:
                return self._error(404, "not_found", t("Diese Fassung gibt es nicht", "there is no such version"))
            return starten(name, "version", str(nr))
        if aktion == "anhalten" and post:
            if laeuft() != name:
                return self._error(409, "not_running", t("Das Projekt läuft gerade nicht", "the project is not running"))
            subprocess.run(["systemctl", "stop", f"werkstatt-{name}.service"], capture_output=True)
            # Normally werkstatt.py removes its CPU model by itself; after a hard end it would keep all cores busy.
            subprocess.run(["docker", "rm", "-f", "ollama-werkstatt-cpu"], capture_output=True)
            return self._json_response(200, zustand(name), cache=False)
        return self._error(405, "method", t("Methode nicht erlaubt", "method not allowed"))

    def _handle_logo(self, route: str):
        """ADR-0153 -- logo & SVG (tile "Logo & SVG", page /logo):
        GET  /logo                    -> projects (newest first)
        POST /logo                    -> {beschreibung, art: logo|illustration}; picture in the background
        POST /logo/hochladen          -> own picture as raw body (PNG/JPEG, max. 15 MB)
        POST /logo/skizze?beschreibung=&art=&naehe=  -> sketch as raw body + what to keep/change (ADR-0154)
        GET  /logo/<id>               -> status
        GET  /logo/<id>/vorlage       -> the picture
        GET  /logo/<id>/skizze        -> the sketch (sketch projects)
        GET  /logo/<id>/svg?farben=&detail=&transparent=  -> SVG (cached, else vectorized: 8-15 s)
        POST /logo/<id>/neu           -> draw another picture {beschreibung?, naehe?}
        POST /logo/<id>/aendern       -> {anweisung} change the current picture by text -> new version (ADR-0155/0158)
        GET  /logo/<id>/version/<nr>  -> picture of one version (history, ADR-0158)
        POST /logo/<id>/version       -> {nr} make that version the current one
        POST /logo/<id>/loeschen      -> delete the project
        Admins, and the chat tool "SVG-Grafik" (client with scope "logo", created by
        scripts/openwebui_seed_config.py): the GPU is shared with the chat, uploads may
        be customer data."""
        if not (_is_admin(self.client_id) or "logo" in (_CLIENTS.get(self.client_id, {}).get("scopes") or [])):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        get, post = self.command == "GET", self.command == "POST"
        lm = logo_manager
        try:
            if route == "/logo" and get:
                return self._json_response(200, {"projekte": lm.liste()}, cache=False)
            if route == "/logo" and post:
                body = self._read_json()
                return self._json_response(201, lm.anlegen(str(body.get("beschreibung", "")),
                                                           str(body.get("art", ""))), cache=False)
            if route == "/logo/hochladen" and post:
                try:
                    laenge = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    laenge = 0
                return self._json_response(201, lm.hochladen(self.rfile.read, laenge), cache=False)
            if route == "/logo/skizze" and post:
                q = parse_qs(urlparse(self.path).query)
                try:
                    laenge = int(self.headers.get("Content-Length", 0))
                    naehe = int((q.get("naehe") or ["3"])[0])
                except ValueError:
                    laenge, naehe = 0, 3
                return self._json_response(201, lm.aus_skizze(self.rfile.read, laenge, (q.get("beschreibung") or [""])[0],
                                                              (q.get("art") or [""])[0], naehe), cache=False)
            # ADR-0158: history -- GET a version's picture, POST to make it the current one
            m_ver = re.fullmatch(r"/logo/([0-9a-f]{12})/version(?:/(\d{1,4}))?", route)
            if m_ver and get and m_ver.group(2):
                return self._send_bytes(lm.version_bild(m_ver.group(1), int(m_ver.group(2))), "image/png")
            if m_ver and post:
                nr = self._read_json().get("nr")
                if not isinstance(nr, int):
                    return self._error(400, "logo", t("Versionsnummer fehlt.", "Version number missing."))
                return self._json_response(200, lm.version_setzen(m_ver.group(1), nr), cache=False)
            m = re.fullmatch(r"/logo/([0-9a-f]{12})(?:/([a-z]+))?", route)
            if m:
                pid, teil = m.group(1), m.group(2)
                if teil is None and get:
                    return self._json_response(200, lm.status(pid), cache=False)
                if teil == "vorlage" and get:
                    daten = lm.vorlage(pid)
                    return self._send_bytes(daten, lm.vorlage_typ(daten))
                if teil == "svg" and get:
                    q = parse_qs(urlparse(self.path).query)
                    zahl = lambda name, std: int((q.get(name) or [std])[0]) if (q.get(name) or [""])[0].isdigit() else std
                    return self._send_bytes(lm.svg(pid, zahl("farben", 14), zahl("detail", 3),
                                                   (q.get("transparent") or ["0"])[0] == "1"),
                                            "image/svg+xml")
                if teil == "skizze" and get:
                    return self._send_bytes(lm.skizze(pid), "image/png")
                if teil == "aendern" and post:   # ADR-0155: change this picture by text -> new project
                    body = self._read_json()
                    naehe = body.get("naehe")
                    return self._json_response(202, lm.aendern(pid, str(body.get("anweisung") or ""),
                                                               naehe if isinstance(naehe, int) else 4), cache=False)
                if teil == "neu" and post:
                    body = self._read_json() if int(self.headers.get("Content-Length", 0) or 0) else {}
                    naehe = body.get("naehe")
                    return self._json_response(202, lm.neu_zeichnen(pid, str(body.get("beschreibung") or ""),
                                                                    naehe if isinstance(naehe, int) else 0), cache=False)
                if teil == "loeschen" and post:
                    return self._json_response(200, lm.loeschen(pid), cache=False)
        except logo_manager.LogoFehler as exc:
            return self._error(exc.code, "logo", str(exc))
        except subprocess.TimeoutExpired:
            return self._error(504, "logo", t("Vektorisieren dauerte zu lange.", "Vectorizing took too long."))
        return self._error(404, "not_found", t(f"unbekannter Logo-Endpunkt {self.command} {route}", f"unknown logo endpoint {self.command} {route}"))

    def _studio_title(self) -> str:
        """Accept exactly one UTF-8 JSON object with one string field."""
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                or self.headers.get_content_type() != "application/json"):
            raise ValueError
        length = int(lengths[0])
        if not 1 <= length <= 1024:
            raise ValueError
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError
        # Preserve duplicate keys and distinguish objects from arrays.
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=tuple)
        if (not isinstance(body, tuple) or len(body) != 1
                or body[0][0] != "title" or not isinstance(body[0][1], str)):
            raise ValueError
        return body[0][1]

    def _studio_upload(self):
        """ADR-0184: stream one uploaded video into the inbox. The admin key and the
        canonical path are already checked. Name comes percent-encoded in a header;
        the size is the Content-Length. studio_manager does the real validation."""
        lengths = self.headers.get_all("Content-Length", [])
        names = self.headers.get_all("X-Studio-Dateiname", [])
        if ("Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers
                or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,13}", lengths[0])
                or len(names) != 1 or not names[0].isascii() or len(names[0]) > 765
                or re.search(r"%(?![0-9A-Fa-f]{2})", names[0])
                or len(self.headers.get_all("Content-Type", [])) > 1):
            return self._error(400, "invalid_request", t("Ungültige Anfrage.", "Invalid request."))
        if int(lengths[0]) > studio_manager.UPLOAD_MAX:
            return self._error(413, "size", t("Maximal 6 GiB pro Video.", "Maximum 6 GiB per video."))
        self.connection.settimeout(90)
        try:
            name = urllib.parse.unquote(names[0], errors="strict")
            result = studio_manager.receive(name, self.rfile.read, int(lengths[0]))
        except (BrokenPipeError, ConnectionResetError):
            return
        except ValueError as exc:
            if str(exc) == "busy":
                return self._error(409, "conflict", t("Eingang belegt.", "Inbox busy."))
            if str(exc) == "format":
                return self._error(415, "media_type", t("Videoformat nicht erkannt.", "Video format not recognised."))
            if str(exc) == "offline":
                return self._error(503, "unavailable", t("Kreativstudio nicht verfügbar.", "Creative studio unavailable."))
            if str(exc) == "space":
                return self._error(507, "insufficient_storage", t("Zu wenig Speicher auf dem Ziel.", "Not enough space on the target."))
            return self._error(400, "invalid_request", t("Datei abgelehnt (Name, Typ oder Größe).", "File rejected (name, type or size)."))
        except (OSError, RuntimeError):
            return self._error(503, "unavailable", t("Kreativstudio nicht verfügbar.", "Creative studio unavailable."))
        return self._json_response(201, result, cache=False)

    def _handle_slicer(self):
        """One binary STL per request. Never accept paths, commands or printer addresses."""
        client = _CLIENTS.get(self.client_id)
        if client is None or not client.get("enabled", True) or not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Verwalterschlüssel erforderlich.", "Administrator key required."))
        # ADR-0201 sliced at exactly /v1/slicer. ADR-0205 adds three siblings for
        # the profile store and Cura import; nothing else under /slicer is valid.
        bare = self.path.split("?", 1)[0]
        base = f"/{API_VERSION}/slicer"
        if "?" in self.path or bare not in (base, base + "/profil", base + "/profil/loeschen", base + "/cura"):
            return self._error(400, "invalid_request", t("Ungültige Adresse.", "Invalid address."))
        if self.command == "GET":
            if bare != base:
                return self._error(405, "method", t("Nur GET und POST.", "GET and POST only."))
            return self._json_response(200, slicer_manager.catalog(), cache=False)
        if self.command != "POST":
            return self._error(405, "method", t("Nur GET und POST.", "GET and POST only."))

        # ADR-0205: save/delete a named profile (small JSON) and import a Cura
        # profile (the raw .curaprofile/.cfg). The actual slice (an STL body)
        # keeps the strict octet-stream checks further below.
        if bare in (base + "/profil", base + "/profil/loeschen"):
            if int(self.headers.get("Content-Length", 0) or 0) > 4096:
                return self._error(413, "too_large", t("Anfrage zu groß.", "Request too large."))
            try:
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ValueError
            except (json.JSONDecodeError, ValueError, TypeError):
                return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
            try:
                if bare.endswith("/loeschen"):
                    slicer_manager.delete_profile(str(body.get("id", "")))
                else:
                    slicer_manager.save_profile(str(body.get("label", "")), body.get("settings") or {})
            except slicer_manager.SliceError as exc:
                return self._error(exc.code, "invalid_options", str(exc))
            return self._json_response(200, slicer_manager.catalog(), cache=False)
        if bare == base + "/cura":
            lengths = self.headers.get_all("Content-Length", [])
            if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                    or not re.fullmatch(r"[1-9][0-9]{0,6}", lengths[0])):
                return self._error(400, "invalid_length", t("Ungültige Dateigröße.", "Invalid file size."))
            size = int(lengths[0])
            if size > 512 * 1024:
                return self._error(413, "too_large", t("Maximal 512 KiB.", "Maximum 512 KiB."))
            raw = self.rfile.read(size)
            if len(raw) != size:
                return self._error(400, "incomplete", t("Datei unvollständig.", "Incomplete file."))
            try:
                settings = slicer_manager.import_cura(raw)
            except slicer_manager.SliceError as exc:
                return self._error(exc.code, "invalid_options", str(exc))
            return self._json_response(200, {"settings": settings}, cache=False)

        def unique(pairs):
            if len(dict(pairs)) != len(pairs):
                raise ValueError
            return dict(pairs)

        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers
                or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,9}", lengths[0])):
            return self._error(400, "invalid_length", t("Ungültige Dateigröße.", "Invalid file size."))
        size = int(lengths[0])
        if size > 16 * 1024**2:
            return self._error(413, "too_large", t("Maximal 16 MiB.", "Maximum 16 MiB."))
        if self.headers.get_all("Content-Type") != ["application/octet-stream"]:
            return self._error(415, "invalid_type", t("STL als Binärdaten senden.", "Send STL as raw bytes."))
        options = self.headers.get_all("X-Mnemo-Slice", [])
        try:
            if len(options) != 1 or len(options[0]) > 1024:
                raise ValueError
            settings = json.loads(options[0], object_pairs_hook=unique)
            if not isinstance(settings, dict):
                raise ValueError
            json.dumps(settings, allow_nan=False)
        except (ValueError, RecursionError):
            return self._error(400, "invalid_options", t("Ungültige Druckoptionen.", "Invalid print settings."))

        data = self.rfile.read(size)
        if len(data) != size:
            return self._error(400, "incomplete", t("STL ist unvollständig.", "Incomplete STL."))
        try:
            output = slicer_manager.slice_model(data, settings)
        except slicer_manager.SliceError as exc:
            return self._error(exc.code, "slicing_failed", str(exc))
        except Exception:
            return self._error(500, "slicing_failed", t("Slicing fehlgeschlagen.", "Slicing failed."))
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="mnemosyneum.gcode"')
        self.send_header("Content-Length", str(len(output)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-Id", self.request_id)
        self.send_header("X-Api-Version", API_VERSION)
        self.end_headers()
        self.wfile.write(output)

    def _handle_rezept(self):
        """ADR-0206: save a recipe link as a note (and queue it into Apple Notes).

        Admin-only (the dashboard's key). GET /v1/rezept lists the collection,
        GET /v1/rezept/<id> returns one, POST /v1/rezept {url} fetches+saves,
        POST /v1/rezept/<id>/loeschen removes one.
        """
        client = _CLIENTS.get(self.client_id)
        if client is None or not client.get("enabled", True) or not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Verwalterschlüssel erforderlich.", "Administrator key required."))
        base = f"/{API_VERSION}/rezept"
        bare = self.path.split("?", 1)[0]
        if "?" in self.path:
            return self._error(400, "invalid_request", t("Ungültige Adresse.", "Invalid address."))
        m_del = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,80})/loeschen", bare)
        m_one = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,80})", bare)
        try:
            if self.command == "GET" and bare == base:
                return self._json_response(200, rezept_manager.liste(), cache=False)
            if self.command == "GET" and m_one:
                return self._json_response(200, rezept_manager.eines(m_one.group(1)), cache=False)
            if self.command == "POST" and m_del:
                return self._json_response(200, rezept_manager.loeschen(m_del.group(1)), cache=False)
            if self.command == "POST" and bare == base:
                if int(self.headers.get("Content-Length", 0) or 0) > 4096:
                    return self._error(413, "too_large", t("Anfrage zu groß.", "Request too large."))
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ValueError
                ergebnis = rezept_manager.aus_url(str(body.get("url", "")))
                # Best effort: also file it into Apple Notes (folder "Rezepte") via
                # the Mac agent. The server copy is saved regardless of this.
                apple = None
                try:
                    auftrag = mac_agent.auftrag("notiz", {"ordner": "Rezepte", "titel": ergebnis["titel"],
                                                          "text": ergebnis["notiz"]}, "rezept")
                    apple = auftrag.get("id")
                except Exception:  # noqa: BLE001 -- Notes export is optional
                    apple = None
                saved = {k: ergebnis[k] for k in ("id", "titel", "quelle", "strukturiert", "portionen", "zeit")}
                return self._json_response(201, {"gespeichert": saved, "apple_notes_auftrag": apple,
                                                 "rezepte": rezept_manager.liste()["rezepte"]}, cache=False)
        except rezept_manager.RezeptFehler as exc:
            return self._error(exc.code, "rezept", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
        return self._error(400, "invalid_request", t("Ungültige Adresse.", "Invalid address."))

    def _handle_stimme(self, route: str):
        """ADR-0212: own voices (OmniVoice clones from a recording). Admin-only
        (the dashboard's key).
          GET  /v1/stimmen                 list voices + the chosen one
          POST /v1/stimme?name=&text=      add a recording (audio body): the first one creates the
                                           voice, further ones are rated and may be suggested
          POST /v1/stimme/tempo {tempo}    how fast every answer is spoken
          GET  /v1/stimme/<name>           its recordings with rating
          POST /v1/stimme/<name>/probe     hear the voice (WAV of a fixed sentence)
          POST /v1/stimme/<name>/aufnahme {id}           use this recording
          POST /v1/stimme/<name>/aufnahme/<id>/loeschen  delete one recording
          POST /v1/stimme/waehlen {name}   pick the answer voice ("" = default)
          POST /v1/stimme/<name>/loeschen  delete a voice
        """
        client = _CLIENTS.get(self.client_id)
        if client is None or not client.get("enabled", True) or not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Verwalterschlüssel erforderlich.", "Administrator key required."))
        bare = self.path.split("?", 1)[0]
        base = f"/{API_VERSION}/stimme"
        try:
            if self.command == "GET" and route == "/stimmen":
                return self._json_response(200, stimmen_manager.liste(), cache=False)
            if self.command == "POST" and bare == f"{base}/waehlen":
                return self._json_response(200, stimmen_manager.waehlen(
                    str(self._read_json().get("name", ""))), cache=False)
            if self.command == "POST" and bare == f"{base}/tempo":
                return self._json_response(200, stimmen_manager.tempo_setzen(self._read_json().get("tempo")), cache=False)
            m_del = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,40})/loeschen", bare)
            if self.command == "POST" and m_del:
                return self._json_response(200, stimmen_manager.loeschen(m_del.group(1)), cache=False)
            m_eine = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,40})", bare)
            if self.command == "GET" and m_eine:
                return self._json_response(200, stimmen_manager.einzeln(m_eine.group(1)), cache=False)
            m_probe = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,40})/probe", bare)
            if self.command == "POST" and m_probe:
                return self._stimme_probe(m_probe.group(1))
            m_auf = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,40})/aufnahme", bare)
            if self.command == "POST" and m_auf:
                return self._json_response(200, stimmen_manager.festlegen(
                    m_auf.group(1), str(self._read_json().get("id", ""))), cache=False)
            m_weg = re.fullmatch(re.escape(base) + r"/([a-z0-9-]{1,40})/aufnahme/([0-9a-f]{8})/loeschen", bare)
            if self.command == "POST" and m_weg:
                return self._json_response(200, stimmen_manager.aufnahme_loeschen(*m_weg.groups()), cache=False)
            if self.command == "POST" and bare == base:
                q = parse_qs(urlparse(self.path).query)
                name = (q.get("name") or [""])[0]
                text = (q.get("text") or [""])[0]
                length = int(self.headers.get("Content-Length", 0) or 0)
                if length <= 0 or length > 9 * 1024 * 1024:
                    return self._error(413, "invalid_length",
                                       t("Aufnahme fehlt oder ist zu groß.", "Recording missing or too large."))
                audio = self.rfile.read(length)
                return self._json_response(201, stimmen_manager.aufnehmen(
                    name, text, audio, hoeren=self._transkribiere_pcm), cache=False)
        except stimmen_manager.StimmeFehler as exc:
            return self._error(exc.code, "stimme", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
        return self._error(400, "invalid_request", t("Ungültige Adresse.", "Invalid address."))

    def _stimme_probe(self, name: str):
        """Speak a fixed sentence straight from OmniVoice, bypassing Home Assistant's
        cache, so the current reference is heard. Right after a change the engine is
        still loading its model -- wait for it instead of failing."""
        if not any(s["name"] == name for s in stimmen_manager.liste()["stimmen"]):
            raise stimmen_manager.StimmeFehler(t("Stimme nicht gefunden.", "Voice not found."), 404)
        satz = "Guten Morgen! Heute wird es sonnig, und auf deiner Einkaufsliste stehen noch Brot, Milch und Äpfel."
        ende = time.monotonic() + 90
        while True:
            try:
                roh = _wyoming_synthesize(satz, voice=name)
                # The way answers sound: same loudness and speaking rate.
                return self._send_bytes(*(pegel.ton_angleichen(roh, ha_tts.tempo()) or (roh, "audio/wav")))
            except (OSError, RuntimeError, ValueError):
                if time.monotonic() > ende:
                    raise stimmen_manager.StimmeFehler(
                        t("Die Stimm-Engine antwortet nicht.", "The voice engine does not answer."), 503) from None
                time.sleep(2)

    def _handle_studio(self, route: str):
        """ADR-0183: owner-only inbox, manual render and versioned downloads."""
        client = _CLIENTS.get(self.client_id)
        if client is None or not client.get("enabled", True) or not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Verwalterschlüssel erforderlich.", "Administrator key required."))
        # Reject query strings and aliases normalized by _versioned_path.
        if self.path != f"/{API_VERSION}{route}":
            return self._error(400, "invalid_request", t("Ungültige Adresse.", "Invalid address."))

        render = re.fullmatch(r"/studio/([0-9a-f]{32})/render", route)
        forget = re.fullmatch(r"/studio/verwaist/([0-9a-f]{32})/entfernen", route)  # ADR-0183: delete one orphan
        preview = re.fullmatch(r"/studio/verwaist/([0-9a-f]{32})/([0-9a-f]{16})/([a-z0-9.-]+)", route)
        output = re.fullmatch(r"/studio/([0-9a-f]{32})/([0-9a-f]{16})/([a-z0-9.-]+)", route)
        try:
            if self.command == "GET" and route == "/studio":
                return self._json_response(200, studio_manager.listing(), cache=False)
            if self.command == "GET" and route == "/studio/verwaist":
                return self._json_response(200, studio_manager.orphans(), cache=False)
            if self.command == "POST" and route == "/studio/eingang":
                return self._studio_upload()   # ADR-0184: upload a video into the inbox (iOS Files/Photos)
            if self.command == "POST" and render:
                try:
                    accepted = studio_manager.start(render.group(1), self._studio_title())
                except (ValueError, RecursionError):
                    return self._error(400, "invalid_request", t("Ungültige Anfrage oder ungültiger Titel.",
                                                                 "Invalid request or title."))
                if not accepted:
                    return self._error(409, "conflict", t("Auftrag derzeit nicht möglich.",
                                                          "Cannot start this job right now."))
                return self._json_response(202, {"accepted": True}, cache=False)
            if self.command == "POST" and forget:
                # ADR-0183: delete an orphaned draft -- the owner's explicit approval is this request.
                try:
                    result = studio_manager.forget(forget.group(1))
                except ValueError as exc:
                    if str(exc) in ("present", "busy"):
                        return self._error(409, "conflict", t("Derzeit nicht löschbar.", "Cannot delete right now."))
                    if str(exc) == "offline":
                        return self._error(503, "unavailable", t("Kreativstudio nicht verfügbar.", "Creative studio unavailable."))
                    return self._error(400, "invalid_request", t("Ungültige Anfrage.", "Invalid request."))
                return self._json_response(200, result, cache=False)
            if self.command == "GET" and preview and preview.group(3) in studio_manager.OUTPUTS:
                key, version, name = preview.groups()
                hole = studio_manager.orphan_preview
            elif self.command == "GET" and output and output.group(3) in studio_manager.OUTPUTS:
                key, version, name = output.groups()
                hole = studio_manager.download
            else:
                return self._error(404, "not_found", t("Nicht gefunden.", "Not found."))
            try:
                stream = hole(key, version, name)
            except FileNotFoundError:
                return self._error(404, "not_found", t("Nicht gefunden.", "Not found."))
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, RuntimeError, ValueError):
            return self._error(503, "unavailable", t("Kreativstudio nicht verfügbar.", "Creative studio unavailable."))

        with stream:
            length = stream.seek(0, os.SEEK_END)
            stream.seek(0)
            self.send_response(200)
            self.send_header("Content-Type", studio_manager.OUTPUTS[name])
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            shutil.copyfileobj(stream, self.wfile, 1024 * 1024)

    def _handle_dreid(self, route: str):
        """GET  /3d                 -> service state + own jobs
        GET  /3d/ticket          -> short-lived ticket for preview/download
        POST /3d                 -> create job {modus, name}
        POST /3d/<id>/foto       -> one photo as raw body
        POST /3d/<id>/start      -> release for computation
        GET  /3d/<id>            -> status/progress
        GET  /3d/<id>/<datei>    -> modell.glb | modell.obj.zip
        POST /3d/<id>/archiv     -> finished model to the archive (administrators only)
        POST /3d/<id>/loeschen   -> delete or cancel a running job
        The actual work (limits, ownership, files) is done by dreid_manager."""
        cid, admin = self.client_id, _is_admin(self.client_id)
        get, post = self.command == "GET", self.command == "POST"
        try:
            if route == "/3d" and get:
                return self._json_response(200, {"dienst": dreid_manager.dienst(), "admin": admin,
                                                 "auftraege": dreid_manager.liste(cid, admin)}, cache=False)
            if route == "/3d/ticket" and get:
                return self._json_response(200, {"ticket": dreid_manager.ticket_neu(cid, admin)}, cache=False)
            if route == "/3d" and post:
                body = self._read_json()
                return self._json_response(201, dreid_manager.anlegen(cid, str(body.get("modus", "")),
                                                                      str(body.get("name", ""))), cache=False)
            m = re.fullmatch(r"/3d/([0-9a-f]{32})(?:/([a-z.]+))?", route)
            if m:
                aid, teil = m.group(1), m.group(2)
                if teil is None and get:
                    return self._json_response(200, dreid_manager.status(aid, cid, admin), cache=False)
                if teil == "foto" and post:
                    try:
                        laenge = int(self.headers.get("Content-Length", 0))
                    except ValueError:
                        laenge = 0
                    return self._json_response(200, dreid_manager.foto_hinzufuegen(
                        aid, cid, admin, self.rfile.read, laenge), cache=False)
                if teil == "start" and post:
                    return self._json_response(200, dreid_manager.starten(aid, cid, admin), cache=False)
                if teil == "archiv" and post:
                    return self._json_response(200, dreid_manager.archivieren(aid, cid, admin), cache=False)
                if teil == "loeschen" and post:
                    return self._json_response(200, dreid_manager.loeschen(aid, cid, admin), cache=False)
                if teil in dreid_manager.DATEIEN and get:
                    return self._dreid_datei(aid, teil, cid, admin)
        except dreid_manager.DreiDFehler as exc:
            return self._error(exc.code, "dreid", str(exc))
        return self._error(404, "not_found", t(f"unbekannter 3D-Endpunkt {self.command} {route}", f"unknown 3D endpoint {self.command} {route}"))

    def _dreid_datei(self, auftrag_id: str, name: str, client_id: str, admin: bool):
        """Stream a result file (a GLB can be several MB)."""
        try:
            pfad, ctype = dreid_manager.datei(auftrag_id, name, client_id, admin)
        except dreid_manager.DreiDFehler as exc:
            return self._error(exc.code, "dreid", str(exc))
        groesse = pfad.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(groesse))
        self.send_header("Cache-Control", "no-store")
        # Download name without user text (the name could contain special characters)
        self.send_header("Content-Disposition", f'attachment; filename="3d-{auftrag_id[:6]}-{name}"'
                         if "download=1" in self.path else "inline")
        self.end_headers()
        with pfad.open("rb") as f:
            shutil.copyfileobj(f, self.wfile, 1024 * 1024)

    def _kamera_medien(self, entity_id: str, art: str):
        """Standbild (art='bild') oder Live-Stream (art='stream') ausliefern."""
        try:
            if art == "bild":
                data, ctype = kamera_manager.bild(entity_id)
                return self._send_bytes(data, ctype)
            return self._stream_kamera(entity_id)
        except kamera_manager.KameraFehler as exc:
            return self._error(502, "kamera_fehler", str(exc))

    def _stream_kamera(self, entity_id: str):
        """Pass a live MJPEG from Home Assistant through to the browser until the
        client closes the connection ("Stopp"/tab closed). One thread per stream
        (ThreadingHTTPServer) -- enough for home use."""
        upstream = kamera_manager.stream_oeffnen(entity_id)   # may raise KameraFehler (no header sent yet)
        try:
            self.send_response(200)
            self.send_header("Content-Type", upstream.headers.get("Content-Type", "multipart/x-mixed-replace; boundary=ffmpeg"))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                chunk = upstream.read(16384)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()               # send every frame immediately, no buffering
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass                                 # client ended -- normal
        finally:
            try:
                upstream.close()
            except OSError:
                pass

    def _serve_html(self, path: Path):
        try:
            data = _with_home_button(path.read_bytes())
        except OSError as exc:
            return self._error(500, "internal_error", f"could not read UI file: {exc}")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        # Browsers (especially Safari/iOS) must never show the UI from cache
        # -- otherwise fixes reach the user only days later.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        _log_request(request_id=self.request_id, client_id=None, method=self.command,
                     path=_mask_path(self.path), status=200, duration_ms=round((time.monotonic() - self._start_time) * 1000, 1),
                     ip=self.client_address[0])

    # --- LLM import endpoints (ADR-0078) -------------------------------------
    def _handle_import_upload(self):
        # Raw body instead of multipart/form-data: the page sends the file
        # directly as body (XMLHttpRequest, with progress display) --
        # so the server can stream it to disk in blocks without
        # holding a ZIP of possibly several hundred MB in memory.
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length <= 0:
            return self._error(411, "length_required", t("Content-Length fehlt oder ist 0", "Content-Length missing or 0"))
        if length > MAX_UPLOAD_BYTES:
            return self._error(413, "too_large", t(f"Datei größer als {MAX_UPLOAD_BYTES // 1024 ** 3} GB", f"file larger than {MAX_UPLOAD_BYTES // 1024 ** 3} GB"))
        import_id = uuid.uuid4().hex
        session = IMPORTS_DIR / import_id
        session.mkdir(parents=True, exist_ok=True)
        remaining = length
        try:
            with (session / "upload.zip").open("wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    f.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            return self._error(500, "upload_failed", t(f"Speichern fehlgeschlagen: {exc}", f"saving failed: {exc}"))
        if remaining > 0:
            return self._error(400, "upload_incomplete", t("Upload abgebrochen -- bitte erneut versuchen", "upload interrupted -- please try again"))

        filename = (self.headers.get("X-Filename") or "export.zip")[:200]
        state = {"id": import_id, "status": "analysing", "created": _now_iso(), "filename": filename,
                 "size": length, "client_id": self.client_id}
        with _imports_lock:
            _imports[import_id] = state
            _save_import_state(state)
        threading.Thread(target=_run_import_analysis, args=(import_id,), daemon=True).start()
        self._json_response(202, {"import_id": import_id, "status_url": f"/{API_VERSION}/imports/{import_id}"})

    def _handle_import_list(self):
        with _imports_lock:
            items = sorted(_imports.values(), key=lambda s: s.get("created", ""), reverse=True)[:20]
            out = [{k: s.get(k) for k in ("id", "status", "created", "filename", "provider_label",
                                          "total_conversations", "result")} for s in items]
        self._json_response(200, {"imports": out})

    def _handle_import_status(self, import_id: str):
        with _imports_lock:
            state = _imports.get(import_id)
            body = json.loads(json.dumps(state)) if state else None
        if body is None:
            return self._error(404, "not_found", t(f"kein Import {import_id}", f"no import {import_id}"))
        body["topics"] = _list_topics()
        body["error"] = sprache.gespeichert(body.get("error"))   # stored by the background analysis
        self._json_response(200, body)

    def _handle_import_commit(self, import_id: str):
        with _imports_lock:
            state = _imports.get(import_id)
        if state is None:
            return self._error(404, "not_found", t(f"kein Import {import_id}", f"no import {import_id}"))
        if state.get("status") not in ("ready", "done", "interrupted", "failed_import"):
            return self._error(409, "not_ready", t(f"Import ist im Zustand '{state.get('status')}'", f"import is in state '{state.get('status')}'"))
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")
        if not isinstance(body.get("groups"), dict):
            return self._error(400, "bad_request", t("'groups' (Zuordnung je Projekt) fehlt", "'groups' (assignment per project) missing"))
        _update_import(import_id, status="importing", mapping=body, error=None)
        threading.Thread(target=_run_import_commit, args=(import_id, body), daemon=True).start()
        self._json_response(202, {"import_id": import_id, "status": "importing"})

    # --- Health and users (ADR-0099/ADR-0100) --------------------------------
    def _handle_health_api(self, route: str):
        with health_manager.as_user(self.client_id):
            return self._handle_health_api_user(route)

    def _bg(self, fn, *args):
        """Background thread with the user context of the request (ADR-0100)."""
        import contextvars
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(_safe, fn, *args), daemon=True).start()

    def _handle_users(self, route: str):
        """User management (ADR-0100) -- administrators only."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        try:
            if self.command == "GET" and route == "/users":
                return self._json_response(200, {"users": [
                    {"id": cid, "name": c.get("name") or cid, "admin": not c.get("scopes"), "scopes": c.get("scopes") or [],
                     "enabled": c.get("enabled", True)} for cid, c in sorted(_CLIENTS.items())]}, cache=False)
            body = self._read_json() if self.command == "POST" else {}
            if self.command == "POST" and route == "/users":
                scopes = [sc for sc in (body.get("scopes") or ["health"]) if sc in ("health",)] or ["health"]
                return self._json_response(201, _add_user(str(body.get("id", "")).strip().lower(),
                                                          str(body.get("name", "")).strip()[:60], scopes))
            m = re.fullmatch(r"/users/([a-z0-9][a-z0-9_-]{0,47})/(enable|disable)", route)
            if self.command == "POST" and m:
                _set_user_enabled(m.group(1), m.group(2) == "enable")
                return self._json_response(200, {"ok": True})
        except ValueError as exc:
            return self._error(400, "bad_request", str(exc))
        return self._error(404, "not_found", t("unbekannter Endpunkt", "unknown endpoint"))

    def _handle_health_api_user(self, route: str):
        hm = health_manager
        from urllib.parse import parse_qs
        query = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()} if "?" in self.path else {}
        get, post = self.command == "GET", self.command == "POST"
        try:
            if post and route == "/health/apple/upload":
                try:
                    length = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    length = 0
                if length <= 0:
                    return self._error(411, "length_required", t("Content-Length fehlt", "Content-Length missing"))
                if length > 8 * 1024 ** 3:
                    return self._error(413, "too_large", t("Datei größer als 8 GB", "file larger than 8 GB"))
                path = hm.receive_upload(self.rfile, length, self.headers.get("X-Filename") or "export.zip")
                return self._json_response(202, hm.start_apple_import(path))
            if post and (route == "/health/apple/auto" or route.startswith("/health/apple/auto/")):  # Health Auto Export (ADR-0101)
                length = int(self.headers.get("Content-Length", 0) or 0)
                if length > 512 * 1024 ** 2:
                    return self._error(413, "too_large", t("Daten größer als 512 MB -- Zeitraum in der App verkleinern", "data larger than 512 MB -- choose a shorter period in the app"))
                raw = self.rfile.read(length) or b"{}"
                meta = {k: self.headers.get(k) for k in ("Automation-Name", "Automation-Aggregation", "Automation-Period")}
                hm.keep_last_push(raw, meta)          # troubleshooting: last delivery (private, 0600)
                return self._json_response(200, hm.ingest_auto_export(json.loads(raw)))
            body = self._read_json() if post else {}
            if get and route == "/health/summary":
                return self._json_response(200, hm.summary(int(query.get("days", 90)), query.get("end")), cache=False)
            if post and route == "/health/strava/app":
                return self._json_response(200, hm.strava_set_app(body.get("client_id", ""), body.get("client_secret", "")))
            if post and route == "/health/strava/authorize":
                return self._json_response(200, hm.strava_authorize_url(body.get("redirect_uri", "")))
            if post and route == "/health/strava/code":
                st = hm.strava_code(body.get("url", ""))
                self._bg(hm.strava_sync, True)
                return self._json_response(200, st)
            if post and route == "/health/strava/sync":
                full = bool(body.get("full"))
                self._bg(hm.strava_sync, full)
                return self._json_response(202, {"started": True})
            if post and route == "/health/strava/disconnect":
                return self._json_response(200, hm.strava_disconnect())
        except hm.HealthError as exc:
            return self._error(400, "health_error", str(exc))
        except (json.JSONDecodeError, ValueError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        return self._error(404, "not_found", t(f"unbekannter Gesundheits-Endpunkt {route}", f"unknown health endpoint {route}"))

    def _handle_strava_callback(self):
        """Strava redirects back here after authorization (without API key,
        secured by the one-time state value)."""
        from urllib.parse import parse_qs
        q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()} if "?" in self.path else {}
        msg = "verbunden"
        try:
            if q.get("error"):
                raise health_manager.HealthError("Freigabe bei Strava abgelehnt")
            uid = health_manager.user_for_state(q.get("state", ""))
            if not uid:
                raise health_manager.HealthError(t("Ungültige Rückmeldung von Strava (state unbekannt) -- bitte neu verbinden", "invalid answer from Strava (unknown state) -- please connect again"))
            with health_manager.as_user(uid):
                health_manager.strava_callback(q.get("code", ""), q.get("state", ""), q.get("scope", ""))
                self._bg(health_manager.strava_sync, True)
        except health_manager.HealthError as exc:
            msg = "fehler:" + str(exc)
        from urllib.parse import quote
        self.send_response(302)
        self.send_header("Location", "/gesundheit?strava=" + quote(msg))
        self.send_header("Content-Length", "0")
        self.end_headers()

    # --- iCloud (ADR-0092) ---------------------------------------------------
    def _handle_icloud(self, route: str):
        ic = icloud_manager
        try:
            body = self._read_json() if self.command == "POST" else {}
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")
        get, post = self.command == "GET", self.command == "POST"
        try:
            if get and route == "/icloud/status":
                return self._json_response(200, ic.status())
            if post and route == "/icloud/apple-id":
                return self._json_response(200, ic.set_apple_id(body.get("apple_id", "")))
            if post and route == "/icloud/photos/restart":
                return self._json_response(200, ic.photos_restart())
            if post and route == "/icloud/drive/login":
                return self._json_response(200, ic.drive_login(body.get("password", "")))
            if post and route == "/icloud/drive/code":
                return self._json_response(200, ic.drive_code(body.get("code", "")))
            if post and route == "/icloud/drive/sync":
                return self._json_response(202, ic.drive_sync())
            if post and route == "/icloud/drive/test":
                return self._json_response(200, ic.drive_test())
            if post and route == "/icloud/drive/disconnect":
                return self._json_response(200, ic.drive_disconnect())
        except ic.ICloudError as exc:
            return self._error(400, "icloud_error", str(exc))
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", t("Zeitüberschreitung bei Apple/iCloud", "timeout at Apple/iCloud"))
        return self._error(404, "not_found", t(f"unbekannter iCloud-Endpunkt {route}", f"unknown iCloud endpoint {route}"))

    # --- Backup (ADR-0079) ---------------------------------------------------
    def _handle_backup(self, route: str):
        bm = backup_manager
        pm = publish_manager
        query = {}
        if "?" in self.path:
            from urllib.parse import parse_qs
            query = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()}
        try:
            body = self._read_json() if self.command == "POST" else {}
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")
        get, post = self.command == "GET", self.command == "POST"
        parts = route.strip("/").split("/")[1:]  # after "backup"
        try:
            if get and parts == ["overview"]:
                return self._json_response(200, {**bm.overview(), "sites": pm.sites_overview()})
            if post and parts == ["sites"]:
                return self._json_response(200, {"site": pm.save_site(body)})
            if len(parts) >= 2 and parts[0] == "sites":
                sid = parts[1]
                if sid not in pm.load_sites():
                    return self._error(404, "not_found", t("Seite nicht gefunden", "page not found"))
                action = parts[2] if len(parts) > 2 else ""
                running = bm.load_state().get(f"site:{sid}", {}).get("status") == "running"
                if post and action in ("publish", "undo") and running:
                    return self._error(409, "running", t("Für diese Seite läuft gerade schon etwas", "something is already running for this page"))
                if post and action == "preview":
                    return self._json_response(200, pm.preview(sid))
                if post and action == "publish":
                    args = ["publish", sid] + (["--force-all"] if body.get("force_all") else []) + \
                        (["--allow-no-backup"] if body.get("allow_no_backup") else [])
                    return self._json_response(202, {"started": True, "unit": pm.spawn(args, sid)})
                if post and action == "undo":
                    return self._json_response(202, {"started": True, "unit": pm.spawn(["undo", sid], f"{sid}-undo")})
                if post and action == "cancel":
                    pm.cancel(sid)
                    return self._json_response(200, {"cancelled": True})
                if get and action == "log":
                    return self._json_response(200, pm.read_log(sid))
                if post and action == "delete":
                    pm.delete_site(sid)
                    return self._json_response(200, {"deleted": sid})
            if post and parts == ["local", "mkdir"]:
                s_ = bm.load_settings()
                roots = s_["push_source_roots"] if body.get("kind") == "push" else s_["pull_target_roots"]
                return self._json_response(200, bm.mkdir_local(body.get("path", ""), body.get("name", ""), roots))
            if get and parts == ["local", "browse"]:
                kind = query.get("kind", "pull")
                s = bm.load_settings()
                roots = s["push_source_roots"] if kind == "push" else s["pull_target_roots"]
                return self._json_response(200, bm.browse_local(query.get("path", ""), roots))
            if post and parts == ["connections"]:
                return self._json_response(200, {"connection": bm.save_connection(body)})
            if post and parts == ["jobs"]:
                return self._json_response(200, {"job": bm.save_job(body)})
            if len(parts) >= 2 and parts[0] == "connections":
                cid = parts[1]
                if cid not in bm.load_connections():
                    return self._error(404, "not_found", t("Verbindung nicht gefunden", "connection not found"))
                action = parts[2] if len(parts) > 2 else ""
                if post and action == "test":
                    return self._json_response(200, bm.test_connection(cid))
                if get and action == "browse":
                    return self._json_response(200, bm.browse_remote(cid, query.get("path", "")))
                if post and action == "mkdir":
                    return self._json_response(200, bm.mkdir_remote(cid, body.get("path", ""), body.get("name", "")))
                if post and action == "delete":
                    bm.delete_connection(cid)
                    return self._json_response(200, {"deleted": cid})
                if post and action == "forget-host-key":
                    bm.forget_host_key(bm.load_connections()[cid])
                    return self._json_response(200, {"ok": True})
            if len(parts) >= 2 and parts[0] == "jobs":
                jid = parts[1]
                jobs = bm.load_jobs()
                if jid not in jobs:
                    return self._error(404, "not_found", t("Job nicht gefunden", "job not found"))
                action = parts[2] if len(parts) > 2 else ""
                running = bm.load_state().get(jid, {}).get("status") == "running"
                if post and action == "run":
                    if running and not body.get("force"):
                        return self._error(409, "running", t("Job läuft bereits", "job is already running"))
                    args = ["run", jid] + (["--dry-run"] if body.get("dry_run") else [])
                    unit = bm.spawn(args, jid)
                    return self._json_response(202, {"started": True, "unit": unit})
                if post and action == "cancel":
                    bm.cancel(jid)
                    return self._json_response(200, {"cancelled": True})
                if get and action == "log":
                    return self._json_response(200, bm.read_log(jid, query.get("which", "run")))
                if get and action == "versions":
                    return self._json_response(200, {"versions": bm.list_versions(jid)})
                if get and action == "key":
                    return self._json_response(200, bm.get_crypt_key(jid))
                if post and action == "confirm-key":
                    bm.confirm_key(jid)
                    return self._json_response(200, {"ok": True})
                if post and action == "restore":
                    s = bm.load_settings()
                    target = (body.get("target") or "").strip() or \
                        f"{s['default_restore_base'].rstrip('/')}/{jid}-{time.strftime('%Y%m%d-%H%M%S')}"
                    bm.check_local_path(target, s["pull_target_roots"], "Wiederherstellungsziel")
                    if jobs[jid]["direction"] != "push":
                        return self._error(400, "bad_request", t("Wiederherstellen gibt es nur für Sende-Jobs", "restore is only available for push jobs"))
                    args = ["restore", jid, target] + (["--version", body["version"]] if body.get("version") else [])
                    unit = bm.spawn(args, f"{jid}-restore")
                    return self._json_response(202, {"started": True, "target": target, "unit": unit})
                if post and action == "delete":
                    bm.delete_job(jid)
                    return self._json_response(200, {"deleted": jid})
        except bm.BackupError as exc:
            return self._error(400, "backup_error", str(exc))
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", t("Zeitüberschreitung bei der Verbindung", "connection timeout"))
        return self._error(404, "not_found", t(f"unbekannter Backup-Endpunkt {route}", f"unknown backup endpoint {route}"))

    # --- Webspace upload (ADR-0081) ------------------------------------------
    def _handle_site_upload(self, site_id: str):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        from urllib.parse import unquote
        filename = unquote(self.headers.get("X-Filename") or "")
        try:
            res = publish_manager.receive_upload(site_id, filename, self.rfile, length, self.headers.get("X-Upload-Session"))
        except backup_manager.BackupError as exc:
            return self._error(400, "upload_error", str(exc))
        self._json_response(200, res)

    # --- Status check, jobs, topics, knowledge -------------------------------
    def _handle_health(self):
        ok = MNEMO.exists() and MNEMO.is_file()
        self._json_response(200 if ok else 503, {
            "status": "ok" if ok else "degraded",
            "version": API_VERSION,
            "checks": {"mnemo_script": "ok" if ok else "missing"},
        })

    def _handle_create_job(self):
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")

        kind = body.get("kind")
        title = body.get("title")
        description = body.get("description")
        hints = body.get("hints", "") or ""
        mode = body.get("autonomy_mode")
        force = bool(body.get("force", False))

        if kind not in VALID_KINDS:
            return self._error(400, "bad_request", f"'kind' must be one of {VALID_KINDS}")
        if not title or not isinstance(title, str):
            return self._error(400, "bad_request", "'title' is required and must be a non-empty string")
        if not description or not isinstance(description, str):
            return self._error(400, "bad_request", "'description' is required and must be a non-empty string")
        if mode not in VALID_MODES:
            return self._error(400, "bad_request", f"'autonomy_mode' is required and must be one of {VALID_MODES} -- this API never chooses a default on the caller's behalf")

        kind_arg = "Sprint" if kind == "sprint" else "Task"
        args = [
            str(MNEMO), "_api-start-job", kind_arg,
            _b64(title), _b64(description), _b64(hints),
            mode, "1" if force else "0",
        ]
        try:
            result = subprocess.run(
                args, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120,
            )
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", "mnemo _api-start-job did not return in time")

        if result.returncode == 2:
            # cmd_api_start_job's DOCTOR_BLOCKED convention: doctor found
            # problems and force was not set -- surface them, don't start
            # the job. Caller resubmits with "force": true to proceed anyway.
            problems_line = next((l for l in result.stdout.splitlines() if l.startswith("DOCTOR_BLOCKED:")), "DOCTOR_BLOCKED:?")
            problems = problems_line.split(":", 1)[1]
            return self._error(
                409, "doctor_blocked",
                f"mnemo doctor found {problems} problem(s); resubmit with \"force\": true to start anyway",
                doctor_output=result.stdout,
            )
        if result.returncode != 0:
            return self._error(500, "job_start_failed", "mnemo _api-start-job exited non-zero", stderr=result.stderr, stdout=result.stdout)

        m = ID_LINE_RE.search(result.stdout)
        if not m:
            return self._error(500, "job_start_failed", "job started but no job ID could be parsed from mnemo's output", stdout=result.stdout)
        job_id = m.group(1)
        self._json_response(202, {
            "job_id": job_id,
            "kind": kind,
            "autonomy_mode": mode,
            "status_url": f"/{API_VERSION}/jobs/{job_id}",
        })

    def _handle_list_topics(self):
        self._json_response(200, {"topics": _list_topics()})

    def _handle_create_topic(self):
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")

        name = body.get("name")
        description = body.get("description")
        category = body.get("category") or "Domain"
        if not name or not isinstance(name, str):
            return self._error(400, "bad_request", "'name' is required and must be a non-empty string")
        if not description or not isinstance(description, str):
            return self._error(400, "bad_request", "'description' is required and must be a non-empty string")

        topic_id, created = _create_topic(name, description, category)
        if not created:
            return self._error(409, "already_exists", f"Thema '{topic_id}' existiert bereits")
        self._json_response(201, {"topic": {"id": topic_id, "name": name, "category": category}})

    def _handle_wissen(self, route: str):
        """Audio/Podcast, Video, Stichwort-Recherche (ADR-0102)."""
        wm = wissen_manager
        try:
            body = self._read_json() if self.command == "POST" else {}
            if self.command == "POST" and route == "/knowledge/preview":
                return self._json_response(200, wm.preview(str(body.get("url", "")).strip()))
            if self.command == "POST" and route in ("/knowledge/media", "/knowledge/crawl"):
                kind = route.rsplit("/", 1)[1]
                if body.get("topic_id") not in {t["id"] for t in _list_topics()}:
                    return self._error(400, "bad_request", t("unbekanntes Thema -- bitte eines auswählen", "unknown topic -- please choose one"))
                keep = ("url", "title", "kind", "model", "prefer", "language", "podcast", "published",
                        "topic_id", "tags", "query", "depth", "max_pages", "same_domain")
                params = {k: body[k] for k in keep if k in body}
                return self._json_response(202, wm.create(kind, params, self.client_id))
            if self.command == "GET" and route == "/knowledge/jobs":
                # Also the state of the post-processing pipeline (embedding),
                # so it is visible whether new knowledge is searchable yet.
                return self._json_response(200, {"jobs": wm.list_jobs(), "pipeline": wm.pipeline_status()}, cache=False)
            m = re.fullmatch(r"/knowledge/jobs/([0-9a-f-]+)(/cancel)?", route)
            if m and self.command == "GET" and not m.group(2):
                return self._json_response(200, wm.status(m.group(1)), cache=False)
            if m and self.command == "POST" and m.group(2):
                return self._json_response(200, wm.cancel(m.group(1)))
        except wm.WissenError as exc:
            return self._error(400, "bad_request", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", t("Abruf hat zu lange gedauert", "the request took too long"))
        return self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    def _handle_wissenskarte(self, route: str):
        """Semantic knowledge map (ADR-0122): read the map, refresh or forget
        an object. Administrators only throughout -- the map also contains
        summaries of private objects, and forgetting deletes permanently."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Die Wissenskarte ist nur für Verwalter-Zugänge", "the knowledge map is for administrator access only"))
        wk = wissenskarte_manager
        try:
            if self.command == "GET" and route == "/knowledge/wissenskarte":
                # The map can be ~1 MB; don't cache (changes at night
                # and immediately after forgetting).
                return self._json_response(200, wk.karte(), cache=False)
            body = self._read_json() if self.command == "POST" else {}
            obj_id = str(body.get("wissensobjekt_id", "")).strip()
            if self.command == "POST" and route == "/knowledge/wissenskarte/auffrischen":
                return self._json_response(202, wk.auffrischen(obj_id))
            if self.command == "POST" and route == "/knowledge/wissenskarte/vergessen":
                return self._json_response(200, wk.vergessen(obj_id))
            if self.command == "POST" and route == "/knowledge/wissenskarte/privat":
                # ADR-0127: accept only real booleans -- a typo
                # like "nein" must not silently count as privat=True.
                privat = body.get("privat")
                if not isinstance(privat, bool):
                    return self._error(400, "bad_request", "privat muss true oder false sein")
                return self._json_response(200, wk.privat_setzen(obj_id, privat))
        except wk.WissenskarteError as exc:
            return self._error(400, "bad_request", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", t("ungültige Anfrage", "invalid request"))
        return self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    def _handle_add_url_source(self):
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")

        url = body.get("url")
        topic_id = body.get("topic_id")
        tags = body.get("tags") or []

        if not url or not isinstance(url, str):
            return self._error(400, "bad_request", "'url' is required and must be a non-empty string")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return self._error(400, "bad_request", "'url' must be a valid http(s):// URL")
        if not topic_id or not isinstance(topic_id, str):
            return self._error(400, "bad_request", "'topic_id' is required -- siehe GET /v1/topics oder POST /v1/topics")
        known_topic_ids = {t["id"] for t in _list_topics()}
        if topic_id not in known_topic_ids:
            return self._error(400, "bad_request", t(f"unbekanntes topic_id '{topic_id}' -- zuerst per POST /v1/topics anlegen", f"unknown topic_id '{topic_id}' -- create it first with POST /v1/topics"))

        # Fetch server-side as SERVICE_USER, not as root (this
        # service runs as root) -- no need to process arbitrary external
        # HTTP content with root privileges, even though
        # trafilatura only reads/parses and executes nothing.
        try:
            result = subprocess.run(
                ["sudo", "-u", SERVICE_USER, "trafilatura", "--URL", url, "--markdown", "--with-metadata"],
                capture_output=True, text=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", t("Abruf der Seite hat zu lange gedauert", "fetching the page took too long"))
        content = result.stdout.strip()
        if result.returncode != 0 or not content:
            return self._error(
                422, "extraction_failed",
                "Konnte keinen Inhalt extrahieren -- evtl. Bot-/JS-Schutz oder Paywall (siehe "
                "docs/wiki/03-wissenssystem/wissensquellen-hinzufuegen.md, Abschnitt "
                "\"Externe Quellen\")",
                stderr=result.stderr,
            )

        title_match = re.search(r"^title:\s*(.+)$", content, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else parsed.netloc
        slug = _slugify(title, _slugify(parsed.netloc, "quelle"))
        base_slug, n = slug, 2
        while (EXTERNE_QUELLEN_DIR / f"{slug}.md").exists() or (KNOWLEDGE_SOURCES_DIR / f"{slug}.json").exists():
            slug = f"{base_slug}-{n}"
            n += 1

        EXTERNE_QUELLEN_DIR.mkdir(parents=True, exist_ok=True)
        md_path = EXTERNE_QUELLEN_DIR / f"{slug}.md"
        md_path.write_text(content + "\n")
        _chown_mnemo_agent(md_path)

        source = {
            "id": slug, "name": title, "description": f"Extern hinzugefügt per URL: {url}",
            "source_type": "markdown", "uri": str(md_path.relative_to(REPO_ROOT)),
            "active": True, "topics": [topic_id], "tags": tags, "priority": "low",
            "update_interval": "P90D", "schedule": None, "last_successful_run": None,
            "last_error": None, "last_wissensobjekt_id": None, "version": 1,
            "last_known_checksum": None, "owner": "admin", "config": {"encoding": "utf-8"},
        }
        KNOWLEDGE_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        source_file = KNOWLEDGE_SOURCES_DIR / f"{slug}.json"
        source_file.write_text(json.dumps(source, indent=2, ensure_ascii=False) + "\n")
        _chown_mnemo_agent(source_file)

        log_path = _trigger_pipeline_and_index()
        self._json_response(202, {
            "source_id": slug, "title": title, "topic_id": topic_id,
            "markdown_file": str(md_path.relative_to(REPO_ROOT)),
            "status": t("verarbeitung läuft im Hintergrund (Knowledge Pipeline + Qdrant-Index)", "processing runs in the background (knowledge pipeline + Qdrant index)"),
            "log_file": str(log_path.relative_to(REPO_ROOT)),
        })

    def _handle_cancel_job(self, job_id: str):
        """Spiegelt `mnemo cancel <id>` (stoppt die systemd-Unit, Status CANCELLED)."""
        status_file = JOBS_DIR / job_id / "status.json"
        if not status_file.exists():
            return self._error(404, "not_found", f"no such job: {job_id}")
        try:
            before = json.loads(status_file.read_text()).get("status")
        except (OSError, json.JSONDecodeError) as exc:
            return self._error(500, "internal_error", f"could not read job status: {exc}")
        if before not in ("RUNNING", "WAITING"):
            return self._error(409, "not_running", f"job is already finished (status: {before})", job_status=before)
        try:
            result = subprocess.run([str(MNEMO), "cancel", job_id], cwd=str(REPO_ROOT),
                                    capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", "mnemo cancel did not return in time")
        if result.returncode != 0:
            return self._error(500, "cancel_failed", "mnemo cancel exited non-zero", stderr=result.stderr, stdout=result.stdout)
        _log_request(request_id=self.request_id, client_id=self.client_id, event="job_cancelled", job_id=job_id)
        return self._handle_job_status(job_id)

    def _handle_job_status(self, job_id: str):
        status_file = JOBS_DIR / job_id / "status.json"
        if not status_file.exists():
            return self._error(404, "not_found", f"no such job: {job_id}")
        try:
            status = json.loads(status_file.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            return self._error(500, "internal_error", f"could not read job status: {exc}")
        self._json_response(200, status)

    # --- Web Push (ADR-0105) and HTTP methods -------------------------------
    def _handle_push(self, route: str):
        """Web Push (ADR-0105): manage device subscriptions of the Mnemosyneum app -- administrators only."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Benachrichtigungen sind nur für Verwalter-Zugänge", "notifications are for administrator access only"))
        try:
            if self.command == "GET" and route == "/push/key":
                return self._json_response(200, {"public_key": push_notify.public_key()})
            if self.command == "GET" and route == "/push/subscriptions":
                return self._json_response(200, {"subscriptions": push_notify.public_subscriptions()})
            if self.command == "POST" and route == "/push/subscribe":
                body = self._read_json()
                push_notify.add_subscription(body.get("subscription") or {}, body.get("label", ""), self.client_id)
                return self._json_response(200, {"ok": True})
            if self.command == "POST" and route == "/push/unsubscribe":
                return self._json_response(200, {"removed": push_notify.remove_subscription(self._read_json().get("endpoint", ""))})
            if self.command == "POST" and route == "/push/test":
                return self._json_response(200, push_notify.send_all(
                    "Mnemosyneum", "Testnachricht -- Benachrichtigungen funktionieren.", url="/", tag="test"))
        except ValueError as exc:
            return self._error(400, "invalid_request", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Push-Endpunkt {route}", f"unknown push endpoint {route}"))

    # --- Password for the dashboard (ADR-0222) ---------------------------------
    # Needed before or without signing in; none of them shows anything private.
    _SEITEN_FREI = {"/anmelden", "/theme.css", "/mnemo-i18n.js", "/mnemo-name.js", "/health", "/health/strava/callback"}

    def _sitzung(self) -> str | None:
        return anmeldung.aus_cookie(self.headers.get("Cookie"))

    def _absender(self) -> str:
        """The browser's address. X-Forwarded-For counts only from our own proxy."""
        ip = ipaddress.ip_address(self.client_address[0])
        weiter = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        return weiter if weiter and (ip.is_loopback or ip in ipaddress.ip_network("172.16.0.0/12")) else str(ip)

    def _angemeldet(self) -> bool:
        return not anmeldung.gesetzt() or anmeldung.gueltig(self._sitzung()) or \
            ((self.headers.get("X-Mnemo-Api-Key") or "") != anmeldung.MARKE and self._authenticate() and _is_admin(self.client_id))

    def _seite_erlaubt(self, bare: str) -> bool:
        """/datei/ has its own short-lived token, /vendor/ holds public libraries."""
        return bare in self._SEITEN_FREI or bare.startswith(("/vendor/", "/datei/")) or self._ist_intern() or self._angemeldet()

    def _zur_anmeldung(self, ziel: str, basis: str = "") -> None:
        """A page leads to the sign-in page, everything else (script, picture) just gets 401.
        Unencrypted calls go to the encrypted address first: the cookie needs it."""
        if self.headers.get("Sec-Fetch-Mode", "navigate") != "navigate" or "text/html" not in (self.headers.get("Accept") or ""):
            return self._error(401, "anmeldung", t("Bitte anmelden.", "Please sign in."))
        if not basis and self.headers.get("X-Forwarded-Proto") != "https":
            host = urlparse("//" + (self.headers.get("Host") or "")).hostname or ""
            ort = f"https://{host}:9443{ziel}" if re.fullmatch(r"[A-Za-z0-9.-]+", host) and not re.search(r"[\r\n]", ziel) else "/anmelden"
        else:
            ort = f"{basis}/anmelden?weiter={urllib.parse.quote(ziel, safe='')}"
        self.send_response(302)
        self.send_header("Location", ort)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _mit_cookie(self, koerper: dict, token: str, bleiben: bool) -> None:
        daten = json.dumps(koerper).encode()
        self.send_response(200)
        for name, wert in (("Content-Type", "application/json"), ("Set-Cookie", anmeldung.cookie_kopf(token, bleiben)), ("Cache-Control", "no-store"),
                           ("Content-Length", str(len(daten)))):
            self.send_header(name, wert)
        self.end_headers()
        self.wfile.write(daten)

    def _handle_anmeldung(self, route: str):
        """GET  /v1/anmeldung            {gesetzt, angemeldet}
        GET  /v1/anmeldung/pruefen    for Caddy's forward_auth: 204, or the way to the sign-in page
        POST /v1/anmeldung {passwort, bleiben, weiter}   sets the session cookie; an app may send its
                                      administrator key instead of the password
        POST /v1/anmeldung/abmelden   ends this session
        The POSTs want the header X-Mnemo-Anmeldung, which no other website can send."""
        if route == "/anmeldung/pruefen":
            if self._angemeldet():
                self.send_response(204)
                return self.end_headers()
            host, pfad = self.headers.get("X-Forwarded-Host") or "", self.headers.get("X-Forwarded-Uri") or "/"
            adresse = urlparse("//" + host)
            if adresse.port == 1443 or host.startswith("mnemo-start."):
                return self._zur_anmeldung(pfad)
            # A site without a sign-in page of its own: go to the dashboard's and come back.
            if not re.fullmatch(r"[A-Za-z0-9.-]+", adresse.hostname or ""):
                return self._error(401, "anmeldung", t("Bitte anmelden.", "Please sign in."))
            return self._zur_anmeldung(f"https://{host}{pfad}", f"https://{adresse.hostname}:1443")
        if self.command == "GET" and route == "/anmeldung":
            return self._json_response(200, {"gesetzt": anmeldung.gesetzt(), "angemeldet": self._angemeldet()}, cache=False)
        if self.command != "POST" or self.headers.get("X-Mnemo-Anmeldung") != "1":
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
        if route == "/anmeldung/abmelden":
            if self._sitzung():
                anmeldung.beenden(token=self._sitzung())
            return self._mit_cookie({"ok": True}, "", False)
        try:
            b = self._read_json()
            schluessel = self.headers.get("X-Mnemo-Api-Key")
            if schluessel and schluessel != anmeldung.MARKE:
                if not (self._authenticate() and _is_admin(self.client_id)):
                    return self._error(401, "unauthorized", t("Der Verwalterschlüssel stimmt nicht.", "Wrong administrator key."))
            else:
                anmeldung.pruefen(b.get("passwort"), self._absender())
            bleiben = b.get("bleiben") is True
            token = anmeldung.beginnen(bleiben, anmeldung.geraetename(self.headers.get("User-Agent")))
            return self._mit_cookie({"ok": True, "weiter": anmeldung.ziel_erlaubt(str(b.get("weiter") or "/"), self.headers.get("Host") or "")}, token, bleiben)
        except anmeldung.AnmeldeFehler as exc:
            return self._error(exc.code, "anmeldung", str(exc))
        except (ValueError, TypeError, AttributeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))

    def _handle_anmeldung_verwalten(self, route: str):
        """Administrators only: POST /v1/anmeldung/passwort {neu, alt?, bleiben} sets the password
        (neu = "" removes it) and signs this browser in; POST /v1/anmeldung/beenden {id} or
        {alle: true} ends other sessions. A signed-in browser must know the old password, so
        nobody changes it on an unattended screen; the administrator key itself need not."""
        if self.command != "POST" or not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        try:
            b = self._read_json()
            if route == "/anmeldung/beenden":
                if b.get("alle") is True:
                    anmeldung.beenden(ausser=self._sitzung())
                elif b.get("id"):
                    anmeldung.beenden(sitzung_id=str(b["id"]))
                return self._json_response(200, {"sitzungen": anmeldung.liste(self._sitzung())}, cache=False)
            if self.headers.get("X-Mnemo-Api-Key") == anmeldung.MARKE and anmeldung.gesetzt():
                anmeldung.pruefen(b.get("alt"), self._absender())
            kommandozeile.schliessen()                 # opened with the old password
            if b.get("neu") == "":
                anmeldung.entfernen()
                return self._mit_cookie({"ok": True, "weiter": "/"}, "", False)
            anmeldung.setzen(b.get("neu"))
            bleiben = b.get("bleiben") is True
            return self._mit_cookie({"ok": True, "weiter": "/"}, anmeldung.beginnen(bleiben, anmeldung.geraetename(self.headers.get("User-Agent"))), bleiben)
        except anmeldung.AnmeldeFehler as exc:
            return self._error(exc.code, "anmeldung", str(exc))
        except (ValueError, TypeError, AttributeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))

    def _handle_cli(self, route: str):
        """ADR-0232 -- command line in the dashboard, administrators only:
        GET  /cli                                 what is there, when it was last opened
        POST /cli/auf {passwort}                  the dashboard password opens it -> {zugang}
        POST /cli/zu                              lock it again
        GET  /cli/strom?kennung=&fenster=&spalten=&zeilen=   what the shell shows, as a stream of bytes
        POST /cli/eingabe {kennung, text}         keys
        POST /cli/groesse {kennung, spalten, zeilen}
        All but the first two need the header X-Mnemo-Cli with the "zugang". Nothing typed or shown is logged."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        token = self.headers.get("X-Mnemo-Cli")
        try:
            if route == "/cli" and self.command == "GET":
                return self._json_response(200, kommandozeile.stand(), cache=False)
            if route == "/cli/strom" and self.command == "GET":
                q = {k: w[-1] for k, w in parse_qs(urlparse(self.path).query).items()}
                v = kommandozeile.verbinden(token, q.get("kennung", ""), q.get("fenster", ""), q.get("spalten"), q.get("zeilen"))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.close_connection = True
                    kommandozeile.uebertragen(v, lambda b: (self.wfile.write(b), self.wfile.flush()), self.connection)
                except OSError:                        # the page went away while we were writing
                    pass
                finally:
                    kommandozeile.trennen(v)
                return None
            if self.command != "POST" or route not in ("/cli/auf", "/cli/zu", "/cli/eingabe", "/cli/groesse"):
                return self._error(404, "not_found", t("unbekannter Endpunkt", "unknown endpoint"))
            b = self._read_json()
            if route == "/cli/auf":
                zugang = kommandozeile.oeffnen(b.get("passwort"), self._absender(), anmeldung.geraetename(self.headers.get("User-Agent")))
                return self._json_response(200, {"zugang": zugang}, cache=False)
            if route == "/cli/zu":
                kommandozeile.schliessen(token or "-")
            elif route == "/cli/eingabe":
                kommandozeile.eingeben(token, b.get("kennung"), b.get("text") or "")
            else:
                kommandozeile.groesse(token, b.get("kennung"), b.get("spalten"), b.get("zeilen"))
            return self._json_response(200, {"ok": True}, cache=False)
        except (kommandozeile.CliFehler, anmeldung.AnmeldeFehler) as exc:
            return self._error(exc.code, "cli", str(exc))
        except (ValueError, TypeError, AttributeError, OSError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))

    def _handle_datenschutz(self):
        """ADR-0221: GET every privacy setting, POST {feld, wert, id?} to change one.
        Administrators only; devices with a key (not administrators) are listed with their
        switch, see _set_user_enabled."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        try:
            if self.command == "POST":
                b = self._read_json()
                feld, wert, kennung = str(b.get("feld") or ""), b.get("wert"), str(b.get("id") or "")
                if feld == "geraet":
                    if not isinstance(wert, bool):
                        raise ValueError(t("Ungültiger Wert.", "Invalid value."))
                    _set_user_enabled(kennung, wert)
                else:
                    datenschutz.setzen(feld, wert, kennung)
                    if feld == "extern":
                        _extllm_anwenden()
        except (ValueError, TypeError, AttributeError) as exc:
            return self._error(400, "invalid_request", str(exc))
        geraete = [{"id": cid, "titel": c.get("name") or cid, "aktiv": c.get("enabled", True)} for cid, c in sorted(_CLIENTS.items()) if c.get("scopes")]
        return self._json_response(200, {**datenschutz.uebersicht(), "geraete": geraete,
                                         "verwalter": sum(1 for c in _CLIENTS.values() if not c.get("scopes")),
                                         "anmeldung": {"gesetzt": anmeldung.gesetzt(), "sitzungen": anmeldung.liste(self._sitzung())}}, cache=False)

    def _handle_terminal_sperre(self):
        """ADR-0217: GET the state, POST {gesperrt: bool} to lock or unlock. Administrators
        only, and outside /terminal/ on purpose: the terminal must not unlock itself."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        if self.command == "POST":
            eintrag = terminal_zustand.client()
            sperren = self._read_json().get("gesperrt")
            if eintrag is None or not isinstance(sperren, bool):
                return self._error(400, "invalid_request", t("Kein Terminal eingerichtet oder ungültige Anfrage.", "No terminal set up or invalid request."))
            _set_user_enabled(eintrag[0], not sperren)
        return self._json_response(200, terminal_zustand.zustand(), cache=False)

    def _handle_gemerktes(self, route: str):
        """Timed reminders and the terminal's memory for the page /erinnerungen.html
        (ADR-0218/0219). Administrators only.
          GET  /v1/zeit-erinnerungen            open reminders, each with "zeit" (epoch) and
                                                "klingelt"; "jetzt" is the server's clock
          POST /v1/zeit-erinnerungen {satz}     one sentence, as spoken to the terminal
          POST /v1/zeit-erinnerungen/loeschen {id}
          GET  /v1/gedaechtnis                  switch, number of turns, noted facts
          POST /v1/gedaechtnis {aktiv}
          POST /v1/gedaechtnis/loeschen {id} or {"alles": true}
        """
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur für Verwalter", "administrators only"))
        try:
            b = self._read_json() if self.command == "POST" else {}
            antwort = None
            if self.command == "POST" and route == "/zeit-erinnerungen":
                satz = str(b.get("satz") or "")
                # The page's field is for reminders only, so "um 18 Uhr Ofen" is enough.
                antwort = zeit_erinnerungen.antwort(satz, "seite") or zeit_erinnerungen.antwort(f"Erinnere mich {satz}", "seite")
            elif self.command == "POST" and route == "/zeit-erinnerungen/loeschen":
                zeit_erinnerungen.loeschen(str(b.get("id") or ""))
            elif self.command == "POST" and route == "/gedaechtnis":
                gedaechtnis.aktiv_setzen(b.get("aktiv") is True)
            elif self.command == "POST" and route == "/gedaechtnis/loeschen":
                if b.get("alles") is not True and not isinstance(b.get("id"), int):
                    return self._error(400, "invalid_request", t("Was soll gelöscht werden?", "What should be deleted?"))
                gedaechtnis.loeschen(None if b.get("alles") is True else b["id"])
                if b.get("alles") is True:
                    hoerkorrektur.vergessen()              # learned mistakes quote what was said
        except (ValueError, TypeError, AttributeError):
            return self._error(400, "invalid_request", t("Ungültige Anfrage", "invalid request"))
        if route.startswith("/zeit-erinnerungen"):
            return self._json_response(200, {"offen": zeit_erinnerungen.uebersicht(), "antwort": antwort, "jetzt": time.time()}, cache=False)
        return self._json_response(200, gedaechtnis.uebersicht(), cache=False)

    def _handle_mitteilungen(self, route: str):
        """ADR-0216: which service reports, and where to. Administrators only.
          GET  /v1/mitteilungen                 everything the page shows
          POST /v1/mitteilungen/dienst          {dienst, aktiv?, kanaele?, nachts?}
          POST /v1/mitteilungen/einstellungen   {ruhezeit?, telegram?, imessage?, lautsprecher?}
          POST /v1/mitteilungen/test            {dienst} -> a sample on its ways, result per way
        """
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Mitteilungen sind nur für Verwalter-Zugänge", "notifications are for administrator access only"))
        try:
            if self.command == "GET" and route == "/mitteilungen":
                return self._json_response(200, mitteilungen.uebersicht(), cache=False)
            b = self._read_json() if self.command == "POST" else {}
            if self.command == "POST" and route == "/mitteilungen/dienst":
                return self._json_response(200, mitteilungen.dienst_setzen(
                    str(b.get("dienst", "")), aktiv=b.get("aktiv"), kanaele=b.get("kanaele"), nachts=b.get("nachts")), cache=False)
            if self.command == "POST" and route == "/mitteilungen/einstellungen":
                mitteilungen.einstellungen_setzen(b)
                return self._json_response(200, mitteilungen.uebersicht(), cache=False)
            if self.command == "POST" and route == "/mitteilungen/test":
                return self._json_response(200, mitteilungen.testen(str(b.get("dienst", ""))), cache=False)
        except (ValueError, TypeError, AttributeError) as exc:   # MitteilungFehler and AlarmError are ValueErrors
            return self._error(400, "invalid_request", str(exc))
        return self._error(404, "not_found", "unbekannte Route")

    # --- Night shift and test service (ADR-0107/0108) --------------------------
    def _handle_nachtschicht(self, route: str):
        get, post = self.command == "GET", self.command == "POST"
        try:
            if get and route == "/nachtschicht":
                return self._json_response(200, nachtschicht_manager.status(), cache=False)
            if post and route == "/nachtschicht/konfiguration":
                return self._json_response(200, {"konfiguration": nachtschicht_manager.konfig_speichern(self._read_json()),
                                                 "message": "Gespeichert"})
            if post and route == "/nachtschicht/start":
                body = self._read_json()
                return self._json_response(200, nachtschicht_manager.starten(body.get("aufgabe") or None,
                                                                             bool(body.get("ohne_bedingungen"))))
            if post and route == "/nachtschicht/stopp":
                return self._json_response(200, nachtschicht_manager.stoppen())
            if get and route == "/nachtschicht/bericht":
                return self._json_response(200, nachtschicht_manager.bericht(), cache=False)
            if post and route == "/nachtschicht/isolation":
                return self._json_response(200, nachtschicht_manager.isolation(), cache=False)
        except nachtschicht_manager.NachtschichtError as exc:
            return self._error(400, "nachtschicht", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Nachtschicht-Endpunkt {route}", f"unknown night shift endpoint {route}"))

    # --- External LLM (OpenAI-compatible, optional) ---------------------------
    def _handle_externes_llm(self, route: str):
        """Read/save/test the settings of the optional external LLM.
        The API key is NEVER returned in plain text -- only a masked
        hint. Save/test for administrators only. Local/Ollama stays the
        default; takes effect for the Ask API immediately (it reads the config per
        request), for Open WebUI after the apply script."""
        def _lade() -> dict:
            try:
                return json.loads(EXTLLM_KONFIG.read_text())
            except Exception:
                return {}

        # GET: masked config (no plain-text key) -- no admin requirement needed,
        # since nothing secret is delivered.
        if self.command == "GET" and route == "/externes-llm":
            k = _lade()
            key = (k.get("api_key") or "")
            nf = k.get("nutzen_fuer") or {}
            return self._json_response(200, {
                "aktiv": bool(k.get("aktiv")),
                "base_url": k.get("base_url", ""),
                "modell": k.get("modell", ""),
                "nutzen_fuer": {"ask_api": bool(nf.get("ask_api", True)),
                                "open_webui": bool(nf.get("open_webui", True))},
                "key_gesetzt": bool(key),
                "key_hinweis": (("••••" + key[-4:]) if len(key) > 4
                                else ("••••" if key else "")),
            }, cache=False)

        # Everything else changes secrets -> administrators only.
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("nur Administratoren duerfen das externe LLM einstellen", "only administrators may configure the external LLM"))

        if self.command == "POST" and route == "/externes-llm":
            body = self._read_json()
            k = _lade()
            k["aktiv"] = bool(body.get("aktiv"))
            k["base_url"] = (body.get("base_url") or "").strip()
            k["modell"] = (body.get("modell") or "").strip()
            nf = body.get("nutzen_fuer") or {}
            k["nutzen_fuer"] = {"ask_api": bool(nf.get("ask_api", True)),
                                "open_webui": bool(nf.get("open_webui", True))}
            # Only overwrite the key if a new one is sent -- otherwise keep it.
            neuer = (body.get("api_key") or "").strip()
            if neuer:
                k["api_key"] = neuer
            k.setdefault("api_key", "")
            EXTLLM_KONFIG.parent.mkdir(parents=True, exist_ok=True)
            tmp = EXTLLM_KONFIG.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(k, indent=2, ensure_ascii=False) + "\n")
            os.chmod(tmp, 0o600)
            tmp.replace(EXTLLM_KONFIG)
            os.chmod(EXTLLM_KONFIG, 0o600)
            # Open WebUI needs a restart with new env -> apply script
            # in the background (best effort; the Ask API takes effect immediately anyway).
            return self._json_response(200, {"ok": True, "webui_angestossen": _extllm_anwenden()}, cache=False)

        if self.command == "POST" and route == "/externes-llm/test":
            body = self._read_json()
            k = _lade()
            base = (body.get("base_url") or k.get("base_url") or "").strip()
            modell = (body.get("modell") or k.get("modell") or "").strip()
            # For testing, a new, not yet saved key may be sent.
            key = (body.get("api_key") or k.get("api_key") or "").strip()
            if not (base and modell and key):
                return self._error(400, "bad_request", "Base-URL, Modell und API-Key noetig")
            # stdlib HTTP (no requests in this service); never put the key in the response.
            import urllib.request
            import urllib.error
            daten = json.dumps({"model": modell, "max_tokens": 1,
                                "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8")
            req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=daten,
                                         headers={"Authorization": f"Bearer {key}",
                                                  "Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    ok = 200 <= resp.status < 300
                return self._json_response(200, {"ok": ok}, cache=False)
            except urllib.error.HTTPError as exc:
                return self._json_response(200, {"ok": False, "fehler": f"HTTP {exc.code}"}, cache=False)
            except Exception as exc:  # noqa: BLE001
                return self._json_response(200, {"ok": False, "fehler": str(exc)[:200]}, cache=False)

        return self._error(404, "not_found", t(f"unbekannter Externes-LLM-Endpunkt {route}", f"unknown external LLM endpoint {route}"))

    # --- Alarm agent (ADR-0123) ----------------------------------------------
    def _handle_alarme(self, route: str):
        """Manage the alarm agent's watchers -- administrators only.

        Reading and writing behind the admin requirement (like Web Push), because
        this triggers notifications to all app subscriptions. The actual
        logic (whitelist validation, reading prices, interpreting free text)
        lives in alarme_manager; this handler is only the HTTP layer.
        """
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", t("Alarme sind nur für Verwalter-Zugänge", "alarms are for administrator access only"))
        get, post = self.command == "GET", self.command == "POST"
        try:
            if get and route == "/alarme":
                return self._json_response(200, alarme_manager.status(), cache=False)
            if post and route == "/alarme":
                # Save the complete, validated watcher list (form).
                body = self._read_json()
                return self._json_response(200, alarme_manager.waechter_speichern(
                    body.get("waechter") or []), cache=False)
            if post and route == "/alarme/deuten":
                # Free text "Wenn ..., dann ..." -> ONE structured watcher.
                # NOTHING is saved; the page shows the interpretation and the
                # user confirms it first (against silent false alarms).
                return self._json_response(200, alarme_manager.freitext_deuten(
                    self._read_json().get("text", "")), cache=False)
            if post and route == "/alarme/preis-test":
                # Real test: show the price read live for the inputs.
                # Through watcher validation, so only allowed sources/URLs
                # are fetched.
                body = self._read_json()
                w = alarme_manager.validiere_waechter({
                    "typ": "preis", "titel": body.get("titel") or "Test",
                    "schwelle": body.get("schwelle") or 1,
                    "parameter": body.get("parameter") or body})
                return self._json_response(200, alarme_manager.preis_ermitteln(w["parameter"]), cache=False)
            if post and route == "/alarme/pruefen":
                # "Jetzt pruefen": runs in the background (network fetches take time),
                # the page polls the status afterwards.
                threading.Thread(target=_safe, args=(alarme_manager.pruefe_alle, True),
                                 name="alarme-manuell", daemon=True).start()
                return self._json_response(200, {"gestartet": True}, cache=False)
        except alarme_manager.AlarmError as exc:
            return self._error(400, "invalid_request", str(exc))
        return self._error(404, "not_found", t(f"unbekannter Alarm-Endpunkt {route}", f"unknown alarm endpoint {route}"))

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()

    def do_DELETE(self):
        """Only for locking the app. Without this method http.server answered 501 by
        itself, so a locked session stayed valid until it idled out (found 2026-12-26).
        Every other path is refused here: no other route was written with DELETE in mind."""
        if self._versioned_path() != "/nachrichten/sitzung":
            return self.send_error(405)
        self._dispatch()


# --- Start -------------------------------------------------------------------
def main() -> int:
    _load_import_states()
    wissen_manager.configure(_save_wissen_source, _trigger_pipeline_and_index, SERVICE_USER)
    wissenskarte_manager.configure(_trigger_pipeline_and_index, SERVICE_USER)  # ADR-0122
    system_stats.start()
    threading.Thread(target=push_notify.watch_loop, name="push-watch", daemon=True).start()  # ADR-0105
    threading.Thread(target=zeit_erinnerungen.schleife, name="erinnerungen", daemon=True).start()  # ADR-0218
    threading.Thread(target=mac_agent.waechter_schleife, name="mac-waechter", daemon=True).start()  # ADR-0172
    threading.Thread(target=spiele_manager.schleife, name="spiele-nachliefern", daemon=True).start()  # ADR-0227
    threading.Thread(target=ton_manager.schleife, name="ton-aufraeumen", daemon=True).start()  # ADR-0225
    threading.Thread(target=ton_sammeln.fortsetzen, name="ton-fortsetzen", daemon=True).start()  # ADR-0225
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    sys.stderr.write(f"[job-api] listening on {HOST}:{PORT}, {len(_CLIENTS)} client(s) configured\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
