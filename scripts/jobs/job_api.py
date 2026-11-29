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
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import yaml

import llm_import  # gleiches Verzeichnis (scripts/jobs/), siehe dort
import backup_manager  # ebenso, ADR-0079
import publish_manager  # ebenso, ADR-0081
import system_stats  # ebenso, ADR-0089 (Live-Werte fuers Dashboard)
import icloud_manager  # ebenso, ADR-0092 (iCloud ohne Mac)
import health_manager  # ebenso, ADR-0099 (Gesundheitsdaten)
import wissen_manager  # ebenso, ADR-0102 (Audio/Video/Recherche)
import wissenskarte_manager  # ebenso, ADR-0122 (semantische Wissenskarte: Auffrischen/Vergessen)
import push_notify  # ebenso, ADR-0105 (Web Push für die Mnemosyneum-App)
import nachtschicht_manager  # ebenso, ADR-0107/0108 (Nachtschicht, Testdienst-Übersicht)
import kamera_manager  # ebenso, ADR-0117 (eigene Kameras im Dashboard ansehen)
import dreid_manager  # ebenso, ADR-0119 (3D aus Fotos, abgekapselte Aufträge)
import alarme_manager  # ebenso, ADR-0123 (Alarm-Agent: Preisalarm u. a. per Push)

# --- Konfiguration: Pfade, Port, Dateien -------------------------------------
REPO_ROOT = Path("/Mnemosyneum")
MNEMO = REPO_ROOT / "scripts" / "mnemo"
JOBS_DIR = REPO_ROOT / "generated" / "mnemo-jobs"

# 2026-10-23 Nachtrag: config/mnemo/deployment.yml externalisiert, was
# vorher als woertlicher Benutzername im sudo-Aufruf unten stand --
# zuerst gefunden beim Extrahieren eines generischen Starters aus
# diesem Projekt (dort haette der Literal-String sofort gebrochen).
# Faellt laut/sofort auf statt auf einen geratenen Default
# zurueckzufallen.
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
ICLOUD_UI_FILE = Path(__file__).resolve().parent / "static" / "icloud_ui.html"
HEALTH_UI_FILE = Path(__file__).resolve().parent / "static" / "health_ui.html"
BACKUP_UI_FILE = Path(__file__).resolve().parent / "static" / "backup_ui.html"
NACHTSCHICHT_UI_FILE = Path(__file__).resolve().parent / "static" / "nachtschicht_ui.html"  # ADR-0107
KAMERAS_UI_FILE = Path(__file__).resolve().parent / "static" / "kameras_ui.html"  # ADR-0117
DREID_UI_FILE = Path(__file__).resolve().parent / "static" / "dreid_ui.html"  # ADR-0119
EXTLLM_UI_FILE = Path(__file__).resolve().parent / "static" / "externes_llm_ui.html"  # externes LLM
ALARME_UI_FILE = Path(__file__).resolve().parent / "static" / "alarme_ui.html"  # ADR-0123 (Alarm-Agent)
# Secret-Konfig des externen LLM (0600, config/mnemo/zugaenge/ ist gitignored).
EXTLLM_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "externes-llm.json"
EXTLLM_ANWENDEN = REPO_ROOT / "scripts" / "ki" / "externes-llm-anwenden.sh"
# <model-viewer> (Google, Apache-2.0) lokal statt per CDN: Version 4.4.0 von
# cdnjs einmalig geladen, Prüfsumme (SRI sha512) in der Seite und in
# static/vendor/model-viewer-4.4.0.min.js.sha512 -- kein Abruf zur Laufzeit.
MODEL_VIEWER_FILE = Path(__file__).resolve().parent / "static" / "vendor" / "model-viewer-4.4.0.min.js"
HOME_BUTTON_FILE = REPO_ROOT / "services" / "system" / "mnemo-tools" / "shared" / "home-button.html"


# --- Helfer: Hintergrund-Threads und HTML-Auslieferung -----------------------
def _safe(fn, *args):
    """Hintergrund-Aufgaben: Fehler protokollieren statt den Thread sterben zu lassen."""
    try:
        fn(*args)
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"[job-api] Hintergrundaufgabe {getattr(fn, '__name__', fn)}: {exc}\n")


def _with_home_button(data: bytes) -> bytes:
    """Start-Knopf zurück zum Dashboard vor </body> einfügen (Sprint 036)."""
    try:
        snippet = HOME_BUTTON_FILE.read_bytes()
    except OSError:
        return data
    i = data.rfind(b"</body>")
    return data[:i] + snippet + data[i:] if i >= 0 else data + snippet

# --- Konstanten: LLM-Import und Job-Validierung ------------------------------
# 2026-11-04: LLM-Chat-Import (ChatGPT-/Claude-Datenexport als ZIP, vom
# Handy hochladbar). Upload landet unter generated/ (gitignored) -- nur
# die daraus erzeugten Markdown-Quellen gehen wie jede andere externe
# Quelle nach docs/externe-quellen/llm-import/ und knowledge/sources/.
IMPORTS_DIR = REPO_ROOT / "generated" / "llm-imports"
IMPORT_MD_DIR = EXTERNE_QUELLEN_DIR / "llm-import"
MAX_UPLOAD_BYTES = 4 * 1024 ** 3
_imports_lock = threading.Lock()
_imports: dict[str, dict] = {}  # import_id -> Status (zusaetzlich als state.json gespeichert)

VALID_KINDS = ("sprint", "task")
VALID_MODES = ("supervised", "autonomous")

ID_LINE_RE = re.compile(r"^ID:\s+(\S+)\s*$", re.MULTILINE)


# --- API-Clients, Berechtigungen, Benutzerverwaltung -------------------------
def _load_clients() -> dict:
    if not CLIENTS_FILE.exists():
        return {}
    return json.loads(CLIENTS_FILE.read_text())


_CLIENTS = _load_clients()
_KEY_TO_CLIENT_ID = {c["key"]: client_id for client_id, c in _CLIENTS.items() if c.get("enabled", True)}
_CLIENTS_MTIME = CLIENTS_FILE.stat().st_mtime if CLIENTS_FILE.exists() else 0.0
_clients_lock = threading.Lock()


def _reload_clients_if_changed() -> None:
    """Neue Nutzer (ADR-0100) ohne Neustart übernehmen."""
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
    """Schlüssel in der URL (?key=…, für Apps ohne eigene Header) nie ins Protokoll schreiben."""
    path = re.sub(r"(/health/apple/auto/)[A-Za-z0-9_-]{20,}", r"\1***", path)
    return re.sub(r"([?&]key=)[^&]*", r"\1***", path)


def _is_admin(client_id: str) -> bool:
    """Clients ohne "scopes" sind Verwalter (voller Zugriff); mit scopes nur die genannten Bereiche."""
    return not _CLIENTS.get(client_id, {}).get("scopes")


def _scope_allows(client_id: str, route: str) -> bool:
    scopes = _CLIENTS.get(client_id, {}).get("scopes")
    if not scopes:
        return True
    return route == "/me" or any(route == f"/{sc}" or route.startswith(f"/{sc}/") for sc in scopes)


def _add_user(uid: str, name: str, scopes: list) -> dict:
    import secrets as _secrets
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", uid or ""):
        raise ValueError("Nutzername: nur Kleinbuchstaben, Ziffern, - und _ (z. B. nura)")
    with _clients_lock:
        data = _load_clients()
        if uid in data:
            raise ValueError(f"Nutzer {uid} gibt es schon")
        key = _secrets.token_urlsafe(32)
        data[uid] = {"key": key, "enabled": True, "rate_limit_per_minute": 10, "name": name or uid, "scopes": scopes}
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()
    return {"id": uid, "name": name or uid, "scopes": scopes, "key": key}


def _set_user_enabled(uid: str, enabled: bool) -> None:
    with _clients_lock:
        data = _load_clients()
        if uid not in data:
            raise ValueError(f"Nutzer {uid} unbekannt")
        if not enabled and not data[uid].get("scopes"):
            raise ValueError("Verwalter-Zugänge lassen sich hier nicht sperren")
        data[uid]["enabled"] = enabled
        tmp = CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CLIENTS_FILE)
    _reload_clients_if_changed()


# --- Wissensquellen speichern ------------------------------------------------
def _save_wissen_source(title: str, markdown: str, meta: dict, job: dict) -> str:
    """Ergebnis eines Wissen-Auftrags als Quelle anlegen (wie „Wissen per URL“)."""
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
    # Wissen-Hub-Inhalte sind öffentliches Material (Video, Podcast, Webseite):
    # ohne Häkchen „privat“ ausdrücklich öffentlich -- sonst würde ein privates
    # Thema (z. B. Gesundheit, ADR-0106) sie automatisch verstecken.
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


# Einmalig: Ein-Nutzer-Gesundheitsdaten (vor ADR-0100) dem ersten Verwalter zuordnen.
try:
    _first_admin = next((cid for cid, c in _CLIENTS.items() if not c.get("scopes")), None)
    if _first_admin and health_manager.migrate_legacy(_first_admin):
        sys.stderr.write(f"[job-api] Gesundheitsdaten nach users/{_first_admin} verschoben (ADR-0100)\n")
except Exception as _exc:  # noqa: BLE001
    sys.stderr.write(f"[job-api] Migration Gesundheitsdaten: {_exc}\n")

_rate_lock = threading.Lock()
_rate_windows: dict[str, deque] = defaultdict(deque)


# --- Rate-Limit und Anfrage-Protokoll ----------------------------------------
def _check_rate_limit(client_id: str) -> bool:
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
        pass
    sys.stderr.write(f"[job-api] {line}\n")


# --- Allgemeine Helfer -------------------------------------------------------
def _b64(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def _slugify(text: str, fallback: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:80].rstrip("-") or fallback


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# --- Themen (knowledge/topics/) ----------------------------------------------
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
    """Wie _list_topics(), aber mit Beschreibung (fuer die KI-Zuordnung), nur aktive."""
    out = []
    for f in sorted(KNOWLEDGE_TOPICS_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if d.get("active", True):
            out.append({"id": d.get("id", f.stem), "name": d.get("name", f.stem), "description": d.get("description", ""),
                        "tags": d.get("tags") or []})  # ADR-0106: [PRIVAT]-Markierung im KI-Prompt
    return out


PRIVATE_TAG = "privat"  # ADR-0082: Themen/Quellen mit diesem Tag gehoeren nur dem Eigentuemer


def _topic_is_private(topic_id: str | None) -> bool:
    """True, wenn das Thema den Tag 'privat' traegt -- importierte Quellen erben ihn (ADR-0082)."""
    if not topic_id:
        return False
    try:
        return PRIVATE_TAG in json.loads((KNOWLEDGE_TOPICS_DIR / f"{topic_id}.json").read_text()).get("tags", [])
    except (OSError, json.JSONDecodeError):
        return False


def _create_topic(name: str, description: str, category: str = "Domain") -> tuple[str, bool]:
    """Thema anlegen; (topic_id, neu_angelegt). Existiert die id schon, wird sie wiederverwendet."""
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


# --- Dateirechte und Knowledge-Pipeline anstoßen -----------------------------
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
    # ADR-0082: paketweise (max. 20 Quellen pro Controller-Lauf, Index nach
    # jedem Paket) -- ein einzelner Lauf ueber Hunderte Chats ging real
    # nach 3 h komplett verloren. Das Skript serialisiert parallele Aufrufe
    # (flock), z. B. Chat-Import + `mnemo wiki publish` gleichzeitig.
    cmd = f"'{REPO_ROOT}/scripts/knowledge-pipeline-run.sh' > '{log_path}' 2>&1"
    subprocess.run(
        ["systemd-run", f"--unit=knowledge-url-{int(time.time())}", "--collect",
         f"--working-directory={REPO_ROOT}", "bash", "-c", cmd],
        check=False,
    )
    return log_path


# --- LLM-Import --------------------------------------------------------------
# Ablauf: Upload (ZIP) -> Analyse + KI-Vorschlaege (Hintergrund) -> Nutzer
# bestaetigt die Zuordnung im Browser -> Quellen schreiben (Hintergrund)
# -> eine Pipeline-Runde fuer alles. Jeder Schritt laeuft in einem
# eigenen Thread, damit ein gesperrtes Handy/abgebrochener Request
# nichts kaputt macht; der Status liegt zusaetzlich als state.json auf
# der Platte (ueberlebt einen Dienst-Neustart, siehe _load_import_states).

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
            # Import ist idempotent (doppelte Chats werden erkannt) -- einfach erneut starten.
            state["status"] = "interrupted"
        _imports[state["id"]] = state


def _run_import_analysis(import_id: str) -> None:
    session = IMPORTS_DIR / import_id
    try:
        parsed = llm_import.parse_export(session / "upload.zip")
    except Exception as exc:  # noqa: BLE001 -- jede Fehlerart dem Nutzer zeigen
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

        # 1. Themen festlegen (neue anlegen)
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

        # Arbeitsliste: Unterhaltungen + Projektdokumente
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
                # Erneuter Import: nur den Inhalt aktualisieren (Pruefsumme
                # aendert sich -> Pipeline versioniert neu), Thema bleibt.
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


# --- HTTP-Handler: Grundfunktionen und Authentifizierung ---------------------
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
        if not cache:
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

    def _authenticate(self) -> bool:
        _reload_clients_if_changed()
        key = (self.headers.get("X-Mnemo-Api-Key") or "").strip()
        if not key:   # Apps, die nur „Authorization: Bearer …“ können
            auth = (self.headers.get("Authorization") or "").strip()
            key = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not key and "/health/apple/auto" in self.path and "?" in self.path:
            # Health Auto Export schickt eigene Header nicht immer mit -> Schlüssel als ?key=… erlaubt
            from urllib.parse import parse_qs
            key = (parse_qs(self.path.split("?", 1)[1]).get("key") or [""])[0].strip()
        m_k = re.search(r"/health/apple/auto/([A-Za-z0-9_-]{20,})", self.path)
        if not key and m_k:          # Variante: Schlüssel als letzter Pfadteil (falls die App ?… abschneidet)
            key = m_k.group(1)
            self.path = self.path.replace("/" + key, "", 1)
        if not key and "/health/apple/auto" in self.path:
            sys.stderr.write("[job-api] apple/auto ohne Schlüssel, Header: " + ", ".join(sorted(self.headers.keys())) + "\n")
        client_id = _KEY_TO_CLIENT_ID.get(key) if key else None
        if client_id is None:
            return False
        self.client_id = client_id
        return True

    def _versioned_path(self) -> str | None:
        p = self.path.split("?", 1)[0]
        while p.endswith(("%20", " ", "/")):   # z. B. versehentliches Leerzeichen am Ende der URL in Apps
            p = p[:-3] if p.endswith("%20") else p[:-1]
        prefix = f"/{API_VERSION}"
        if p == prefix:
            return ""
        if p.startswith(prefix + "/"):
            return p[len(prefix):]
        return None

    # --- Routing -------------------------------------------------------------
    def _dispatch(self):
        self.request_id = str(uuid.uuid4())
        self._start_time = time.monotonic()
        self.client_id = None

        route = self._versioned_path()
        if route is None:
            bare = self.path.split("?", 1)[0].rstrip("/")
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
            if bare == "/jobs":  # ADR-0105: Job-Seite unter festem Pfad (App-Ursprung, "/" ist dort das Dashboard)
                return self._handle_ui()
            if bare == "/import":
                return self._serve_html(IMPORT_UI_FILE)
            if bare == "/backup":
                return self._serve_html(BACKUP_UI_FILE)
            if bare == "/icloud":
                return self._serve_html(ICLOUD_UI_FILE)
            if bare == "/gesundheit":
                return self._serve_html(HEALTH_UI_FILE)
            if bare == "/nachtschicht":  # ADR-0107: Nachtschicht + Testdienst-Übersicht
                return self._serve_html(NACHTSCHICHT_UI_FILE)
            if bare == "/kameras":  # ADR-0117: eigene Kameras ansehen (Seite keylos, Daten mit Schlüssel)
                return self._serve_html(KAMERAS_UI_FILE)
            if bare == "/3d":  # ADR-0119: 3D aus Fotos (Seite keylos, Aufträge mit Schlüssel)
                return self._serve_html(DREID_UI_FILE)
            if bare == "/externes-llm":  # externes LLM einstellen (Seite keylos, Aktionen mit Schlüssel)
                return self._serve_html(EXTLLM_UI_FILE)
            if bare == "/alarme":  # ADR-0123: Alarm-Agent (Seite keylos, Aktionen mit Schlüssel)
                return self._serve_html(ALARME_UI_FILE)
            if bare == "/vendor/model-viewer.min.js":  # ADR-0119: 3D-Vorschau, lokal eingebunden
                return self._serve_static(MODEL_VIEWER_FILE, "text/javascript; charset=utf-8")
            if bare == "/health/strava/callback":
                return self._handle_strava_callback()
            if bare == "/health":
                return self._handle_health()
            if bare == "/theme.css":  # ADR-0090: gemeinsames HUD-Theme der Oberflaechen
                return self._serve_static(THEME_CSS_FILE, "text/css; charset=utf-8")
            self._error(404, "not_found", f"unknown or unversioned path (expected /{API_VERSION}/...)")
            return

        if route == "/health":
            return self._handle_health()
        # ADR-0089: read-only live values for the dashboard -- no API key
        # (the dashboard is a static page without one), no secrets inside,
        # served from a cached snapshot, so also exempt from the rate limit.
        if route == "/stats" and self.command == "GET":
            return self._json_response(200, system_stats.snapshot(), cache=False)

        # ADR-0117: Kamera-Bild/-Stream per kurzlebigem Ticket in der URL -- ein
        # <img src=…> kann keinen Schlüssel-Header mitschicken. Das Ticket holt
        # die Seite vorher mit dem API-Schlüssel (GET /v1/kameras/ticket). Ohne
        # gültiges Ticket fällt die Anfrage auf die normale Schlüssel-Auth unten.
        m_med = re.fullmatch(r"/kameras/(camera\.[a-z0-9_]+)/(bild|stream)", route)
        if m_med and self.command == "GET":
            tk = (parse_qs(urlparse(self.path).query).get("ticket") or [""])[0]
            if kamera_manager.ticket_gueltig(tk):
                return self._kamera_medien(m_med.group(1), m_med.group(2))

        # ADR-0119: 3D-Modell für <model-viewer>/Download per Ticket (wie oben;
        # das Ticket ist an den Besitzer gebunden und läuft nach 10 min ab).
        m_3d = re.fullmatch(r"/3d/([0-9a-f]{32})/(modell\.glb|modell\.obj\.zip)", route)
        if m_3d and self.command == "GET":
            berechtigt = dreid_manager.ticket_pruefen(
                (parse_qs(urlparse(self.path).query).get("ticket") or [""])[0])
            if berechtigt:
                return self._dreid_datei(m_3d.group(1), m_3d.group(2), *berechtigt)

        if not self._authenticate():
            self._error(401, "unauthorized", "missing or invalid X-Mnemo-Api-Key")
            return
        if not _scope_allows(self.client_id, route):
            self._error(403, "forbidden", "dieser Zugang ist nur für bestimmte Bereiche freigegeben")
            return
        if route == "/me" and self.command == "GET":
            c = _CLIENTS.get(self.client_id, {})
            return self._json_response(200, {"id": self.client_id, "name": c.get("name") or self.client_id,
                                             "admin": _is_admin(self.client_id), "scopes": c.get("scopes") or []})
        if route == "/users" or route.startswith("/users/"):
            return self._handle_users(route)
        m_imp = re.fullmatch(r"/imports/([a-f0-9]{32})(/commit)?", route)
        # Statusabfragen eines Imports pollt die Seite alle paar Sekunden --
        # vom (fuer teure Aktionen gedachten) Rate-Limit ausgenommen.
        is_import_poll = self.command == "GET" and m_imp and not m_imp.group(2)
        # Backup-Seite: lesende Abfragen (Uebersicht, Protokoll, Ordner-
        # Browser) pollt/klickt die Seite haeufig -- ebenfalls ausgenommen.
        is_backup_read = self.command == "GET" and route.startswith("/backup/")
        # Veroeffentlichen: mehrere Dateien = mehrere Upload-Requests in Folge.
        m_site_up = re.fullmatch(r"/backup/sites/([a-z0-9][a-z0-9-]{0,47})/upload", route)
        is_backup_read = is_backup_read or (self.command == "POST" and m_site_up is not None)
        # iCloud-Seite pollt ihren Status (ADR-0092).
        is_backup_read = is_backup_read or (self.command == "GET" and route == "/icloud/status")
        # Gesundheit (ADR-0099): Lesen und der (große) Upload ohne Rate-Limit.
        is_backup_read = is_backup_read or (route.startswith("/health/") and
                                            (self.command == "GET" or route in ("/health/apple/upload", "/health/apple/auto") or route.startswith("/health/apple/auto/")))
        # Reine Status-Polls (Job-Seite und Wissen-Seite fragen alle 4 s =
        # 15/Min ab) -- empirisch 2026-11-11: brachen mit 429 mitten im Poll ab.
        is_status_poll = self.command == "GET" and (
            re.fullmatch(r"/jobs/[a-z0-9][a-z0-9._-]*", route) is not None
            or route == "/knowledge/jobs" or route.startswith("/knowledge/jobs/")
            or route == "/nachtschicht"  # ADR-0107: Seite pollt den Status alle 5 s
            or route == "/alarme"  # ADR-0123: Alarme-Seite pollt den Status
            or route == "/kameras" or route.startswith("/kameras/")  # ADR-0117: Bilder alle paar Sekunden
            or route == "/3d" or route.startswith("/3d/"))  # ADR-0119: Fortschritt pollen
        # ADR-0119: 3D-Fotos kommen als viele Einzel-Uploads hintereinander
        is_status_poll = is_status_poll or (self.command == "POST" and re.fullmatch(r"/3d/[0-9a-f]{32}/foto", route) is not None)
        if not (is_import_poll or is_backup_read or is_status_poll) and not _check_rate_limit(self.client_id):
            self._error(429, "rate_limited", "too many requests, slow down")
            return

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

        if route.startswith("/push/"):
            return self._handle_push(route)
        if route == "/nachtschicht" or route.startswith("/nachtschicht/"):
            return self._handle_nachtschicht(route)
        if route == "/externes-llm" or route.startswith("/externes-llm/"):
            return self._handle_externes_llm(route)
        if route == "/alarme" or route.startswith("/alarme/"):
            return self._handle_alarme(route)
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
        # ADR-0122: Wissenskarte (Karte lesen + Auffrischen/Vergessen) -- nur Admin.
        if route == "/knowledge/wissenskarte" or route.startswith("/knowledge/wissenskarte/"):
            return self._handle_wissenskarte(route)
        if route.startswith("/knowledge/"):
            return self._handle_wissen(route)
        if route == "/kameras" or route.startswith("/kameras/"):
            return self._handle_kameras(route)
        if route == "/3d" or route.startswith("/3d/"):
            return self._handle_dreid(route)
        self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    # --- Statische Seiten ----------------------------------------------------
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
        # Browser (v. a. Safari/iOS) sollen die Oberflaeche nie aus dem Cache
        # zeigen -- sonst kommen Korrekturen erst Tage spaeter beim Nutzer an.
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
        # Browser (v. a. Safari/iOS) sollen die Oberflaeche nie aus dem Cache
        # zeigen -- sonst kommen Korrekturen erst Tage spaeter beim Nutzer an.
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
        """Binärantwort (z. B. ein Kamera-Standbild); nie zwischenspeichern."""
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # --- Kameras (ADR-0117): eigene Kameras ansehen --------------------------
    def _handle_kameras(self, route: str):
        """GET /kameras -> Liste · /kameras/ticket -> kurzlebiges Ticket für
        <img>-Abrufe · /kameras/<id>/bild|stream -> Standbild bzw. Live-MJPEG.
        Nur Lesen; die eigentliche Arbeit macht kamera_manager (HA-Token bleibt
        auf dem Server). Bild/Stream kommen hier mit Schlüssel-Header an; per
        Ticket werden sie schon vor der Auth bedient (siehe _dispatch)."""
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

    # --- 3D aus Fotos (ADR-0119) ----------------------------------------------
    def _handle_dreid(self, route: str):
        """GET  /3d                 -> Dienstzustand + eigene Aufträge
        GET  /3d/ticket          -> kurzlebiges Ticket für Vorschau/Download
        POST /3d                 -> Auftrag anlegen {modus, name}
        POST /3d/<id>/foto       -> ein Foto als Rohdaten-Body
        POST /3d/<id>/start      -> zur Berechnung freigeben
        GET  /3d/<id>            -> Status/Fortschritt
        GET  /3d/<id>/<datei>    -> modell.glb | modell.obj.zip
        POST /3d/<id>/archiv     -> fertiges Modell ins Archiv (nur Verwalter)
        POST /3d/<id>/loeschen   -> löschen bzw. laufenden Auftrag abbrechen
        Die eigentliche Arbeit (Grenzen, Besitz, Dateien) macht dreid_manager."""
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
        return self._error(404, "not_found", f"unbekannter 3D-Endpunkt {self.command} {route}")

    def _dreid_datei(self, auftrag_id: str, name: str, client_id: str, admin: bool):
        """Ergebnisdatei gestreamt ausliefern (GLB kann einige MB groß sein)."""
        try:
            pfad, ctype = dreid_manager.datei(auftrag_id, name, client_id, admin)
        except dreid_manager.DreiDFehler as exc:
            return self._error(exc.code, "dreid", str(exc))
        groesse = pfad.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(groesse))
        self.send_header("Cache-Control", "no-store")
        # Download-Name ohne Nutzertext (der Name könnte Sonderzeichen enthalten)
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
        """Live-MJPEG von Home Assistant an den Browser durchreichen, bis der
        Client die Verbindung schließt ("Stopp"/Tab zu). Pro Stream ein Thread
        (ThreadingHTTPServer) -- für den Hausgebrauch genug."""
        upstream = kamera_manager.stream_oeffnen(entity_id)   # kann KameraFehler werfen (noch kein Header gesendet)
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
                self.wfile.flush()               # jedes Bild sofort rausschicken, nicht puffern
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass                                 # Client hat beendet -- normal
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
        # Browser (v. a. Safari/iOS) sollen die Oberflaeche nie aus dem Cache
        # zeigen -- sonst kommen Korrekturen erst Tage spaeter beim Nutzer an.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        _log_request(request_id=self.request_id, client_id=None, method=self.command,
                     path=_mask_path(self.path), status=200, duration_ms=round((time.monotonic() - self._start_time) * 1000, 1),
                     ip=self.client_address[0])

    # --- LLM-Import-Endpunkte (ADR-0078) -------------------------------------
    def _handle_import_upload(self):
        # Rohdaten statt multipart/form-data: die Seite schickt die Datei
        # direkt als Body (XMLHttpRequest, mit Fortschrittsanzeige) --
        # so kann der Server sie in Bloecken auf die Platte streamen, ohne
        # ein evtl. mehrere hundert MB grosses ZIP im Speicher zu halten.
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length <= 0:
            return self._error(411, "length_required", "Content-Length fehlt oder ist 0")
        if length > MAX_UPLOAD_BYTES:
            return self._error(413, "too_large", f"Datei größer als {MAX_UPLOAD_BYTES // 1024 ** 3} GB")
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
            return self._error(500, "upload_failed", f"Speichern fehlgeschlagen: {exc}")
        if remaining > 0:
            return self._error(400, "upload_incomplete", "Upload abgebrochen -- bitte erneut versuchen")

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
            return self._error(404, "not_found", f"kein Import {import_id}")
        body["topics"] = _list_topics()
        self._json_response(200, body)

    def _handle_import_commit(self, import_id: str):
        with _imports_lock:
            state = _imports.get(import_id)
        if state is None:
            return self._error(404, "not_found", f"kein Import {import_id}")
        if state.get("status") not in ("ready", "done", "interrupted", "failed_import"):
            return self._error(409, "not_ready", f"Import ist im Zustand '{state.get('status')}'")
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._error(400, "bad_request", "body must be valid JSON")
        if not isinstance(body.get("groups"), dict):
            return self._error(400, "bad_request", "'groups' (Zuordnung je Projekt) fehlt")
        _update_import(import_id, status="importing", mapping=body, error=None)
        threading.Thread(target=_run_import_commit, args=(import_id, body), daemon=True).start()
        self._json_response(202, {"import_id": import_id, "status": "importing"})

    # --- Gesundheit und Benutzer (ADR-0099/ADR-0100) -------------------------
    def _handle_health_api(self, route: str):
        with health_manager.as_user(self.client_id):
            return self._handle_health_api_user(route)

    def _bg(self, fn, *args):
        """Hintergrund-Thread mit dem Nutzer-Kontext der Anfrage (ADR-0100)."""
        import contextvars
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(_safe, fn, *args), daemon=True).start()

    def _handle_users(self, route: str):
        """Nutzerverwaltung (ADR-0100) -- nur für Verwalter."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", "nur für Verwalter")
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
        return self._error(404, "not_found", "unbekannter Endpunkt")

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
                    return self._error(411, "length_required", "Content-Length fehlt")
                if length > 8 * 1024 ** 3:
                    return self._error(413, "too_large", "Datei größer als 8 GB")
                path = hm.receive_upload(self.rfile, length, self.headers.get("X-Filename") or "export.zip")
                return self._json_response(202, hm.start_apple_import(path))
            if post and (route == "/health/apple/auto" or route.startswith("/health/apple/auto/")):  # Health Auto Export (ADR-0101)
                length = int(self.headers.get("Content-Length", 0) or 0)
                if length > 512 * 1024 ** 2:
                    return self._error(413, "too_large", "Daten größer als 512 MB -- Zeitraum in der App verkleinern")
                raw = self.rfile.read(length) or b"{}"
                meta = {k: self.headers.get(k) for k in ("Automation-Name", "Automation-Aggregation", "Automation-Period")}
                hm.keep_last_push(raw, meta)          # Fehlersuche: letzte Lieferung (privat, 0600)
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
            return self._error(400, "bad_request", "ungültige Anfrage")
        return self._error(404, "not_found", f"unbekannter Gesundheits-Endpunkt {route}")

    def _handle_strava_callback(self):
        """Strava leitet nach der Freigabe hierher zurück (ohne API-Schlüssel,
        abgesichert über den einmaligen state-Wert)."""
        from urllib.parse import parse_qs
        q = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()} if "?" in self.path else {}
        msg = "verbunden"
        try:
            if q.get("error"):
                raise health_manager.HealthError("Freigabe bei Strava abgelehnt")
            uid = health_manager.user_for_state(q.get("state", ""))
            if not uid:
                raise health_manager.HealthError("Ungültige Rückmeldung von Strava (state unbekannt) -- bitte neu verbinden")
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
            return self._error(504, "timeout", "Zeitüberschreitung bei Apple/iCloud")
        return self._error(404, "not_found", f"unbekannter iCloud-Endpunkt {route}")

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
        parts = route.strip("/").split("/")[1:]  # nach "backup"
        try:
            if get and parts == ["overview"]:
                return self._json_response(200, {**bm.overview(), "sites": pm.sites_overview()})
            if post and parts == ["sites"]:
                return self._json_response(200, {"site": pm.save_site(body)})
            if len(parts) >= 2 and parts[0] == "sites":
                sid = parts[1]
                if sid not in pm.load_sites():
                    return self._error(404, "not_found", "Seite nicht gefunden")
                action = parts[2] if len(parts) > 2 else ""
                running = bm.load_state().get(f"site:{sid}", {}).get("status") == "running"
                if post and action in ("publish", "undo") and running:
                    return self._error(409, "running", "Für diese Seite läuft gerade schon etwas")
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
                    return self._error(404, "not_found", "Verbindung nicht gefunden")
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
                    return self._error(404, "not_found", "Job nicht gefunden")
                action = parts[2] if len(parts) > 2 else ""
                running = bm.load_state().get(jid, {}).get("status") == "running"
                if post and action == "run":
                    if running and not body.get("force"):
                        return self._error(409, "running", "Job läuft bereits")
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
                        return self._error(400, "bad_request", "Wiederherstellen gibt es nur für Sende-Jobs")
                    args = ["restore", jid, target] + (["--version", body["version"]] if body.get("version") else [])
                    unit = bm.spawn(args, f"{jid}-restore")
                    return self._json_response(202, {"started": True, "target": target, "unit": unit})
                if post and action == "delete":
                    bm.delete_job(jid)
                    return self._json_response(200, {"deleted": jid})
        except bm.BackupError as exc:
            return self._error(400, "backup_error", str(exc))
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", "Zeitüberschreitung bei der Verbindung")
        return self._error(404, "not_found", f"unbekannter Backup-Endpunkt {route}")

    # --- Webspace-Upload (ADR-0081) ------------------------------------------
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

    # --- Statusprüfung, Jobs, Themen, Wissen ---------------------------------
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
                    return self._error(400, "bad_request", "unbekanntes Thema -- bitte eines auswählen")
                keep = ("url", "title", "kind", "model", "prefer", "language", "podcast", "published",
                        "topic_id", "tags", "query", "depth", "max_pages", "same_domain")
                params = {k: body[k] for k in keep if k in body}
                return self._json_response(202, wm.create(kind, params, self.client_id))
            if self.command == "GET" and route == "/knowledge/jobs":
                # Zusätzlich der Stand der Nachbearbeitungs-Pipeline (Einbettung),
                # damit sichtbar ist, ob neues Wissen schon durchsuchbar ist.
                return self._json_response(200, {"jobs": wm.list_jobs(), "pipeline": wm.pipeline_status()}, cache=False)
            m = re.fullmatch(r"/knowledge/jobs/([0-9a-f-]+)(/cancel)?", route)
            if m and self.command == "GET" and not m.group(2):
                return self._json_response(200, wm.status(m.group(1)), cache=False)
            if m and self.command == "POST" and m.group(2):
                return self._json_response(200, wm.cancel(m.group(1)))
        except wm.WissenError as exc:
            return self._error(400, "bad_request", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", "ungültige Anfrage")
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", "Abruf hat zu lange gedauert")
        return self._error(404, "not_found", f"no such endpoint: {self.command} {route}")

    def _handle_wissenskarte(self, route: str):
        """Semantische Wissenskarte (ADR-0122): Karte lesen, Objekt auffrischen
        oder vergessen. Durchweg nur fuer Verwalter -- die Karte enthaelt auch
        Kurzfassungen privater Objekte, und Vergessen loescht endgueltig."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", "Die Wissenskarte ist nur für Verwalter-Zugänge")
        wk = wissenskarte_manager
        try:
            if self.command == "GET" and route == "/knowledge/wissenskarte":
                # Karte kann ~1 MB gross sein; nicht cachen (aendert sich nachts
                # und nach Vergessen sofort).
                return self._json_response(200, wk.karte(), cache=False)
            body = self._read_json() if self.command == "POST" else {}
            obj_id = str(body.get("wissensobjekt_id", "")).strip()
            if self.command == "POST" and route == "/knowledge/wissenskarte/auffrischen":
                return self._json_response(202, wk.auffrischen(obj_id))
            if self.command == "POST" and route == "/knowledge/wissenskarte/vergessen":
                return self._json_response(200, wk.vergessen(obj_id))
            if self.command == "POST" and route == "/knowledge/wissenskarte/privat":
                # ADR-0127: nur echte Wahrheitswerte annehmen -- ein Tippfehler
                # wie "nein" darf nicht stillschweigend als privat=True gelten.
                privat = body.get("privat")
                if not isinstance(privat, bool):
                    return self._error(400, "bad_request", "privat muss true oder false sein")
                return self._json_response(200, wk.privat_setzen(obj_id, privat))
        except wk.WissenskarteError as exc:
            return self._error(400, "bad_request", str(exc))
        except (json.JSONDecodeError, ValueError, TypeError):
            return self._error(400, "bad_request", "ungültige Anfrage")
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
            return self._error(400, "bad_request", f"unbekanntes topic_id '{topic_id}' -- zuerst per POST /v1/topics anlegen")

        # Server-seitig als SERVICE_USER abrufen, nicht als root (dieser
        # Dienst laeuft als root) -- unnoetig, beliebige externe
        # HTTP-Inhalte mit root-Rechten zu verarbeiten, selbst wenn
        # trafilatura selbst nur liest/parst, nichts ausfuehrt.
        try:
            result = subprocess.run(
                ["sudo", "-u", SERVICE_USER, "trafilatura", "--URL", url, "--markdown", "--with-metadata"],
                capture_output=True, text=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            return self._error(504, "timeout", "Abruf der Seite hat zu lange gedauert")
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
            "status": "verarbeitung läuft im Hintergrund (Knowledge Pipeline + Qdrant-Index)",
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

    # --- Web Push (ADR-0105) und HTTP-Methoden -------------------------------
    def _handle_push(self, route: str):
        """Web Push (ADR-0105): Geräte-Abos der Mnemosyneum-App verwalten -- nur Verwalter."""
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", "Benachrichtigungen sind nur für Verwalter-Zugänge")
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
        return self._error(404, "not_found", f"unbekannter Push-Endpunkt {route}")

    # --- Nachtschicht und Testdienst (ADR-0107/0108) ---------------------------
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
        return self._error(404, "not_found", f"unbekannter Nachtschicht-Endpunkt {route}")

    # --- Externes LLM (OpenAI-kompatibel, optional) ---------------------------
    def _handle_externes_llm(self, route: str):
        """Einstellungen des optionalen externen LLM lesen/speichern/testen.
        Der API-Key wird NIE im Klartext zurueckgegeben -- nur ein maskierter
        Hinweis. Speichern/Testen nur fuer Administratoren. Lokal/Ollama bleibt
        Standard; wirkt fuer die Ask-API sofort (sie liest die Konfig je
        Anfrage), fuer Open WebUI nach dem Anwenden-Skript."""
        def _lade() -> dict:
            try:
                return json.loads(EXTLLM_KONFIG.read_text())
            except Exception:
                return {}

        # GET: maskierte Konfig (ohne Klartext-Key) -- keine Admin-Pflicht noetig,
        # da nichts Geheimes ausgeliefert wird.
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

        # Alles Weitere veraendert Secrets -> nur Administratoren.
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", "nur Administratoren duerfen das externe LLM einstellen")

        if self.command == "POST" and route == "/externes-llm":
            body = self._read_json()
            k = _lade()
            k["aktiv"] = bool(body.get("aktiv"))
            k["base_url"] = (body.get("base_url") or "").strip()
            k["modell"] = (body.get("modell") or "").strip()
            nf = body.get("nutzen_fuer") or {}
            k["nutzen_fuer"] = {"ask_api": bool(nf.get("ask_api", True)),
                                "open_webui": bool(nf.get("open_webui", True))}
            # Key nur ueberschreiben, wenn ein neuer mitkommt -- sonst behalten.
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
            # Open WebUI braucht einen Neustart mit neuer Env -> Anwenden-Skript
            # im Hintergrund (best effort; die Ask-API wirkt ohnehin sofort).
            webui_angestossen = False
            if EXTLLM_ANWENDEN.exists():
                try:
                    subprocess.Popen(["bash", str(EXTLLM_ANWENDEN)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    webui_angestossen = True
                except Exception:
                    webui_angestossen = False
            return self._json_response(200, {"ok": True, "webui_angestossen": webui_angestossen}, cache=False)

        if self.command == "POST" and route == "/externes-llm/test":
            body = self._read_json()
            k = _lade()
            base = (body.get("base_url") or k.get("base_url") or "").strip()
            modell = (body.get("modell") or k.get("modell") or "").strip()
            # Zum Testen darf ein neuer, noch nicht gespeicherter Key mitkommen.
            key = (body.get("api_key") or k.get("api_key") or "").strip()
            if not (base and modell and key):
                return self._error(400, "bad_request", "Base-URL, Modell und API-Key noetig")
            # stdlib-HTTP (kein requests in diesem Dienst); Key nie in die Antwort.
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

        return self._error(404, "not_found", f"unbekannter Externes-LLM-Endpunkt {route}")

    # --- Alarm-Agent (ADR-0123) ----------------------------------------------
    def _handle_alarme(self, route: str):
        """Waechter des Alarm-Agenten verwalten -- ausschliesslich Verwalter.

        Lesen und Schreiben hinter der Admin-Pflicht (wie Web Push), weil hier
        Benachrichtigungen an alle App-Abos ausgeloest werden. Die eigentliche
        Logik (Validierung gegen die Whitelist, Preis lesen, Freitext deuten)
        liegt im alarme_manager; dieser Handler ist nur die HTTP-Schicht.
        """
        if not _is_admin(self.client_id):
            return self._error(403, "forbidden", "Alarme sind nur für Verwalter-Zugänge")
        get, post = self.command == "GET", self.command == "POST"
        try:
            if get and route == "/alarme":
                return self._json_response(200, alarme_manager.status(), cache=False)
            if post and route == "/alarme":
                # Komplette, validierte Waechter-Liste speichern (Formular).
                body = self._read_json()
                return self._json_response(200, alarme_manager.waechter_speichern(
                    body.get("waechter") or []), cache=False)
            if post and route == "/alarme/deuten":
                # Freitext "Wenn ..., dann ..." -> EIN strukturierter Waechter.
                # Es wird NICHTS gespeichert; die Seite zeigt die Deutung und der
                # Nutzer bestaetigt sie erst (gegen stillen Fehlalarm).
                return self._json_response(200, alarme_manager.freitext_deuten(
                    self._read_json().get("text", "")), cache=False)
            if post and route == "/alarme/preis-test":
                # Realtest: fuer die Eingaben live den gelesenen Preis zeigen.
                # Ueber die Waechter-Validierung, damit nur erlaubte Quellen/URLs
                # abgerufen werden.
                body = self._read_json()
                w = alarme_manager.validiere_waechter({
                    "typ": "preis", "titel": body.get("titel") or "Test",
                    "schwelle": body.get("schwelle") or 1,
                    "parameter": body.get("parameter") or body})
                return self._json_response(200, alarme_manager.preis_ermitteln(w["parameter"]), cache=False)
            if post and route == "/alarme/pruefen":
                # "Jetzt pruefen": laeuft im Hintergrund (Netzabrufe dauern),
                # die Seite pollt danach den Status.
                threading.Thread(target=_safe, args=(alarme_manager.pruefe_alle, True),
                                 name="alarme-manuell", daemon=True).start()
                return self._json_response(200, {"gestartet": True}, cache=False)
        except alarme_manager.AlarmError as exc:
            return self._error(400, "invalid_request", str(exc))
        return self._error(404, "not_found", f"unbekannter Alarm-Endpunkt {route}")

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()


# --- Start -------------------------------------------------------------------
def main() -> int:
    _load_import_states()
    wissen_manager.configure(_save_wissen_source, _trigger_pipeline_and_index, SERVICE_USER)
    wissenskarte_manager.configure(_trigger_pipeline_and_index, SERVICE_USER)  # ADR-0122
    system_stats.start()
    threading.Thread(target=push_notify.watch_loop, name="push-watch", daemon=True).start()  # ADR-0105
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    sys.stderr.write(f"[job-api] listening on {HOST}:{PORT}, {len(_CLIENTS)} client(s) configured\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
