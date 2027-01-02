#!/usr/bin/env python3
"""Seeds Open WebUI's runtime configuration for a German-first default
experience (ADR-0055, Sprint 019).

Root cause this closes: several settings that make Mnemosyneum behave
like a German-speaking system by default (default UI locale, default
chat model, German start-screen prompt suggestions, and the per-model
`think`/`function_calling` overrides ADR-0032/ADR-0051 already
established) only ever existed as hand-edited rows in Open WebUI's own
SQLite database (`services/ki/openwebui/data/webui.db`). That file is
runtime state, deliberately not tracked in git (ADR-0012) -- so a fresh
checkout, a disaster-recovery restore that predates these changes, or a
brand-new `openwebui` volume all silently lose them, with no code or
doc making that visible. This script makes the *desired end state*
reproducible: re-run it any time (after `docker compose up`, after a
restore, after adding a new chat model) and it converges the database
to the same intended configuration -- it never touches a value a human
has since intentionally changed to something else that still satisfies
the same key (it only fills in missing/default rows, see --force to
override).

Usage:
    scripts/openwebui_seed_config.py [--dry-run] [--force]

Idempotent: safe to re-run. Without --force, only sets a config key/
model row if it is currently absent or still at Open WebUI's own stock
default -- an admin's later, deliberate change in the Admin Settings UI
is left alone. --force overwrites every seeded key back to this
script's values regardless.

Must run somewhere that can reach Open WebUI's actual database file --
either inside the `openwebui` container (where it lives at
`/app/backend/data/webui.db`) or on the host, where the same file is
bind-mounted at `services/ki/openwebui/data/webui.db`
(compose/ki/ollama.yml). Both paths are tried automatically.

Also re-syncs the `mnemosyneum_rag` Filter's *code* from
`scripts/rag/openwebui_filter.py` into the `function` table. Unlike
`core.py` (bind-mounted read-only straight into the container, see
compose/ki/ollama.yml), Open WebUI Filters are not loaded from a file
at all -- Open WebUI only ever runs whatever Python source is stored in
the `function.content` database column, uploaded once through the
Admin Settings -> Functions editor. This is a second, independent
instance of the exact reproducibility gap this script exists to close:
`scripts/rag/openwebui_filter.py` in git is the intended source of
truth, but editing that file alone (e.g. this sprint's German-language
instruction, ADR-0055) does nothing to the running system until the
matching DB row is updated too -- there is no other mechanism that
keeps them in sync.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

# --- Konfiguration: Datenbank und Sollwerte ----------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent

# Central model choice (config/mnemo/ki-modelle.json) -- one source for the
# default chat model, its num_ctx and the coder base below.
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from rag.core import ki_modelle, ki_modelle_roh  # noqa: E402

KI = ki_modelle()
CHAT, CODER = KI["chat"], KI["coder"]

_CONTAINER_DB = Path("/app/backend/data/webui.db")
_HOST_DB = REPO_ROOT / "services" / "ki" / "openwebui" / "data" / "webui.db"

# Open WebUI's own stock default for ui.prompt_suggestions (English
# example prompts shown on every new, empty chat) -- used to detect
# "still at the untouched default" for --force-less idempotency below.
_STOCK_PROMPT_TITLES = {"Help me study", "Give me ideas", "Tell me a fun fact", "Show me a code snippet"}

def _jupyter_token() -> str:
    """Token of the code-execution notebook (config/mnemo/zugaenge/jupyter.env, not in git)."""
    try:
        for zeile in (REPO_ROOT / "config" / "mnemo" / "zugaenge" / "jupyter.env").read_text().splitlines():
            if zeile.startswith("JUPYTER_TOKEN="):
                return zeile.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


CONFIG_SEEDS: dict[str, object] = {
    # ADR-0174: web search through the own SearXNG (compose/ki/searxng.yml, ai-network),
    # code execution and the code interpreter in the notebook container (compose/ki/werkzeuge.yml).
    "web.search.enable": True,
    "web.search.engine": "searxng",
    "web.search.searxng_query_url": "http://searxng:8080/search?q=<query>",
    "web.search.result_count": 5,
    "code_execution.enable": True,
    "code_execution.engine": "jupyter",
    "code_execution.jupyter.url": "http://jupyter:8888",
    "code_execution.jupyter.auth": "token",
    "code_execution.jupyter.auth_token": _jupyter_token(),
    "code_execution.jupyter.timeout": 300,
    "code_interpreter.enable": True,
    "code_interpreter.engine": "jupyter",
    "code_interpreter.jupyter.url": "http://jupyter:8888",
    "code_interpreter.jupyter.auth": "token",
    "code_interpreter.jupyter.auth_token": _jupyter_token(),
    "code_interpreter.jupyter.timeout": 300,
    "ui.default_locale": "de-DE",
    # Open WebUI stores this as a comma-separated string, not a JSON
    # list (open_webui/main.py: `((await Config.get('ui.default_models')) or '').split(',')`).
    "ui.default_models": CHAT["modell"],
    # Read-aloud voice via the TTS bridge (scripts/rag/tts_server.py): the
    # central answer voice from ki-modelle.json ("stimme"), Thorsten otherwise.
    "audio.tts.voice": ki_modelle_roh().get("stimme") or "de_DE-thorsten-medium",
    # Sentence by sentence: the voice starts after the first sentence.
    # 2026-12-01 this was "none" (one clip per answer) against crackling on
    # the iPhone -- it did not cure the crackling, but a 16-s answer then
    # only started after ~8 s of silence, which felt like "no answer" in
    # voice mode (2026-12-02).
    "audio.tts.split_on": "punctuation",
    # ADR-0143: image generation via the local image bridge (ComfyUI + FLUX
    # schnell, scripts/rag/image_server.py). Engine "openai" because the bridge
    # speaks the OpenAI images API; it unloads the chat model per image.
    "image_generation.enable": True,
    "image_generation.engine": "openai",
    "image_generation.openai.api_base_url": "http://host.docker.internal:5051/v1",
    "image_generation.openai.api_key": "lokal",  # the bridge needs none; Open WebUI wants a value
    "image_generation.model": "qwen-image",   # ADR-0150; "flux-schnell" = faster alternative
    "image_generation.size": "1328x1328",     # Qwen-Image's native size (the bridge adapts it for FLUX)
    # ADR-0167: editing an uploaded photo ("im Stil der 90er") through the bridge's
    # /v1/images/edits (Qwen-Image-Edit). Enabling it gives the chat model Open
    # WebUI's built-in tool "edit_image"; without it the model reached for the SVG
    # tool and drew an unrelated logo (2026-12-06).
    "images.edit.enable": True,
    "images.edit.engine": "openai",
    "images.edit.openai.api_base_url": "http://host.docker.internal:5051/v1",
    "images.edit.openai.api_key": "lokal",
    "images.edit.model": "qwen-image-edit",
    "ui.prompt_suggestions": [
        {
            "title": ["Erklaere mir kurz", "wie Mnemosyneum funktioniert"],
            "content": "Erklaere mir in wenigen Saetzen, was Mnemosyneum ist und wie das System aufgebaut ist.",
        },
        {
            "title": ["Was steht", "in der Wissensbasis zu einem Thema?"],
            "content": "Was findest du in der Mnemosyneum-Wissensbasis zum Thema Backups?",
        },
        {
            "title": ["Zeige mir ein Code-Beispiel", "fuer eine sortierte Liste in Python"],
            "content": "Zeige mir ein kurzes Python-Beispiel, das eine Liste sortiert, und erklaere es auf Deutsch.",
        },
        {
            "title": ["Gib mir Ideen", "fuer ein Home-Assistant-Automatisierung"],
            "content": "Gib mir drei Ideen fuer sinnvolle Home-Assistant-Automatisierungen fuer ein Einfamilienhaus.",
        },
    ],
}

# Per-model Open WebUI "Advanced Params" rows. `think`/`function_calling`
# reproduce ADR-0032/ADR-0051 (previously DB-only, undocumented-as-code
# fixes); nothing here changes their already-verified behaviour, it only
# makes it survive a fresh install. No `system` field is seeded here on
# purpose -- the German-language instruction is owned by the always-on,
# git-tracked RAG Filter (scripts/rag/openwebui_filter.py, ADR-0055)
# instead, so it applies identically to every current and future model
# without needing a DB row per model.
# num_ctx 8192 (ADR-0086): Ollama's default (4096) truncated RAG context
# from long imported chats; 8192 is the most that fits a 6 GB GPU fully
# with OLLAMA_FLASH_ATTENTION + q8_0 KV cache (compose/ki/ollama.yml).
# Filter "valves" (ADR-0098): relevance threshold matching the embedding model
# bge-m3 (0.35 was calibrated for all-minilm); top_k unchanged at 5.
FILTER_VALVE_SEEDS: dict[str, object] = {"top_k": 5, "min_score": 0.50}
# ADR-0106: nur diese Open-WebUI-Konten (E-Mail) bekommen private
# Wissensobjekte in den RAG-Kontext; Quelle: config/mnemo/privacy.json.
_PRIVACY_FILE = REPO_ROOT / "config" / "mnemo" / "privacy.json"
try:
    _PRIVACY = json.loads(_PRIVACY_FILE.read_text())
except (OSError, json.JSONDecodeError):
    _PRIVACY = {}  # fail-closed: nobody sees private content
FILTER_VALVE_SEEDS["owner_emails"] = ",".join(_PRIVACY.get("openwebui_owner_emails") or [])

# Owner's measured health data in the chat: privacy.json names the Job API
# client whose health data belongs to the owner ("health_client"); its key
# comes from the local config/mnemo/job-api-clients.json. Both files are
# gitignored, so the key only ever lands in the local webui.db. No entry =
# health context off.
_JOB_CLIENTS_FILE = REPO_ROOT / "config" / "mnemo" / "job-api-clients.json"
try:
    _health_client = _PRIVACY.get("health_client") or ""
    FILTER_VALVE_SEEDS["health_api_key"] = (
        json.loads(_JOB_CLIENTS_FILE.read_text()).get(_health_client, {}).get("key", "")
        if _health_client else "")
except (OSError, json.JSONDecodeError, AttributeError):
    FILTER_VALVE_SEEDS["health_api_key"] = ""

# Reading recipes, the shopping list and articles aloud (ADR-0231): the chat's own Ask API
# client, which sees no private knowledge. No entry = the chat only repeats given texts.
try:
    FILTER_VALVE_SEEDS["ask_api_key"] = json.loads((REPO_ROOT / "config" / "mnemo" / "api-clients.json").read_text()).get("mcpo", {}).get("key", "")
except (OSError, json.JSONDecodeError, AttributeError):
    FILTER_VALVE_SEEDS["ask_api_key"] = ""

# Weather without a place in the question = at home: Home Assistant's home
# location (Settings -> System -> General). Coordinates stay in the local
# webui.db; Open-Meteo only receives them with a weather question.
_HA_CORE_CONFIG = REPO_ROOT / "services" / "smarthome" / "homeassistant" / "config" / ".storage" / "core.config"
try:
    _ha = json.loads(_HA_CORE_CONFIG.read_text())["data"]
    FILTER_VALVE_SEEDS["home_lat"] = float(_ha["latitude"])
    FILTER_VALVE_SEEDS["home_lon"] = float(_ha["longitude"])
    # HA's default name "Home" says nothing; then the chat says "Zuhause".
    _name = (_ha.get("location_name") or "").strip()
    FILTER_VALVE_SEEDS["home_name"] = "" if _name.lower() in ("", "home", "zuhause") else _name
except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
    pass  # no Home Assistant: weather only for questions that name a place

MODEL_PARAM_SEEDS: dict[str, dict] = {
    # The 6 GB defaults stay seeded so switching back keeps working.
    "qwen3:8b": {"think": False, "function_calling": "legacy", "num_ctx": 8192},
    # Central chat model (qwen3 family: thinking off, see ADR-0032).
    # ADR-0151: native tool calls, so "Generate an image" can be on by default and
    # the model itself decides when a picture is wanted (with "legacy" the switch
    # would force an image for every message). ADR-0051's reason for legacy was
    # llama3 without tool support; qwen3 handles tools.
    CHAT["modell"]: {"think": False, "function_calling": "native", "num_ctx": int(CHAT["num_ctx"])},
    "llama3:latest": {"function_calling": "legacy", "num_ctx": 8192},
    # 2026-11-12: local coding assistant (fits completely into a 6 GB GPU
    # with 8192 context); base for "Mnemo-Coder" below.
    "qwen2.5-coder:7b": {"function_calling": "legacy", "num_ctx": 8192},
    CODER["modell"]: {"function_calling": "legacy", "num_ctx": int(CODER["num_ctx"])},
}

# Custom models (Open WebUI "Workspace -> Modelle"): a base model plus
# system prompt and parameters, selectable at the top of the chat. Only created
# if still missing -- changes in the UI are kept (overwrite with
# --force). Owner = first admin account.
CUSTOM_MODEL_SEEDS: dict[str, dict] = {
    "mnemo-coder": {
        "base": CODER["modell"],
        "name": "Mnemo-Coder",
        # ADR-0145: may edit webflyer websites (pages, colours, contact) through this tool.
        # ADR-0152: logos/illustrations as SVG through the image bridge.
        "tools": ["webflyer", "svg_grafik"],
        "description": f"Lokaler Coding-Assistent ({CODER['modell']}, läuft auf der GPU) -- "
                       "Code erklären, schreiben, prüfen; sauber und kommentiert.",
        "params": {
            "num_ctx": int(CODER["num_ctx"]),
            "temperature": 0.2,   # Code: lieber genau als kreativ
            # ADR-0145: native tool calls (Open WebUI runs several rounds: read, then save).
            # "legacy" picks only one tool per message -- the model read the page but
            # never saved it (test 2026-12-05).
            "function_calling": "native",
            "system": (
                "Du bist Mnemo-Coder, ein sorgfältiger Programmier-Assistent. Antworte auf Deutsch. "
                "Schreibe immer sauberen, gut lesbaren Code mit Kommentaren: Kopfkommentar "
                "(Zweck, Aufruf, Abhängigkeiten), sichtbare Abschnitte, Kommentare erklären das Warum. "
                "Keine toten oder auskommentierten Reste. Erkläre kurz, was du änderst, und weise "
                "auf Risiken hin. Wenn dir Informationen fehlen, frage nach, statt zu raten. "
                # 2026-12-05: in a chat about a CMS builder the model claimed several times to
                # have "implemented" files -- it has no tools, nothing existed. So: say it.
                "WICHTIG: Du hast hier KEINEN Zugriff auf Dateien, Terminal oder das Netzwerk. "
                "Du kannst nichts anlegen, speichern, ausführen oder in Kacheln eintragen. Behaupte das "
                "nie. Gib stattdessen den vollständigen Code im Chat aus, mit Dateinamen und Pfad, damit "
                "der Nutzer ihn übernehmen kann. Für Aufgaben, die Dateien wirklich anlegen sollen, "
                "verweise auf den lokalen Agenten: MNEMO_AGENT=lokal mnemo task \"…\" (ADR-0141). "
                # ADR-0145: the one exception -- websites of the webflyer agent.
                "Ausnahme: Für Websites aus Flyern (Webflyer) hast du das Werkzeug Webflyer. Damit kannst du "
                "Projekte auflisten, Seiten lesen und geänderte Seiten speichern, Farben, Schrift und Kontakt "
                "ändern. Lies eine Seite immer zuerst, ändere nur das Gewünschte, gib beim Speichern den "
                "kompletten Markdown-Text samt Kopfdaten zurück und erfinde keine Preise oder Adressen. "
                # A call after an introduction came back as plain text (Ollama 0.17.7
                # only recognises it at the start of the answer, test 2026-12-05).
                "Rufe Werkzeuge direkt auf, ohne vorher anzukündigen, was du tust; erkläre erst danach kurz."
            ),
        },
    },
}


# --- Datenbankzugriff --------------------------------------------------------
def _resolve_db_path() -> Path:
    if _CONTAINER_DB.exists():
        return _CONTAINER_DB
    if _HOST_DB.exists():
        return _HOST_DB
    raise SystemExit(
        f"Open WebUI database not found at {_CONTAINER_DB} or {_HOST_DB} -- "
        "is the openwebui container's data volume present?"
    )


def _get_config(cur: sqlite3.Cursor, key: str):
    cur.execute("SELECT value FROM config WHERE key = ?", (key,))
    row = cur.fetchone()
    if not row:
        return None
    # Open WebUI stores some numbers as plain SQL integers, not JSON text (e.g. result_count, timeouts).
    return row[0] if isinstance(row[0], (int, float)) else json.loads(row[0])


def _set_config(cur: sqlite3.Cursor, key: str, value) -> None:
    now = int(time.time())
    cur.execute(
        "INSERT INTO config (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (key, json.dumps(value), now),
    )


# --- Sollwerte schreiben: Einstellungen und Modelle --------------------------
# Open WebUI's own stock values: a key still holding one counts as "not set by
# anyone" and gets the seed. 2026-12-05: image generation stayed off (stock False)
# and -- worse -- the base URL stayed at api.openai.com, so a test prompt went to
# OpenAI instead of the local bridge. Switching image generation off by hand would
# be undone by the next seed; for this part of the setup (ADR-0143) that is intended.
_STOCK_VALUES = {
    # ADR-0174: Open WebUI's defaults for search and code execution -- replaced by our own services.
    "web.search.enable": (False,),
    "web.search.result_count": (3,),
    "code_execution.engine": ("pyodide",),
    "code_interpreter.engine": ("pyodide",),
    "code_execution.jupyter.timeout": (60,),
    "code_interpreter.jupyter.timeout": (60,),
    "image_generation.enable": (False,),
    "image_generation.openai.api_base_url": ("https://api.openai.com/v1",),
    "image_generation.size": ("512x512", "1024x1024"),
    # Our own earlier seed value counts as "not chosen by anyone" -> new default
    # Qwen-Image (ADR-0150). Choosing FLUX by hand in the admin settings is undone
    # by the next seed run; to keep FLUX, change the seed value above.
    "image_generation.model": ("flux-schnell",),
    # Open WebUI's defaults for photo editing: off, and pointed at OpenAI.
    "images.edit.enable": (False,),
    "images.edit.openai.api_base_url": ("https://api.openai.com/v1",),
}


def seed_config(cur: sqlite3.Cursor, force: bool, dry_run: bool) -> list[str]:
    changed = []
    for key, value in CONFIG_SEEDS.items():
        current = _get_config(cur, key)
        if key == "ui.prompt_suggestions":
            is_stock_or_empty = not current or any(
                (t[0] if isinstance(t, list) else t) in _STOCK_PROMPT_TITLES
                for entry in (current or [])
                for t in [entry.get("title", [""])]
            )
            needs_set = force or is_stock_or_empty
        elif key in _STOCK_VALUES:
            needs_set = force or current is None or current in _STOCK_VALUES[key]
        else:
            needs_set = force or current in (None, "", [], {})
        if not needs_set or current == value:
            continue
        changed.append(f"{key}: {current!r} -> {value!r}")
        if not dry_run:
            _set_config(cur, key, value)
    return changed


def _first_admin(cur: sqlite3.Cursor):
    """ID des ersten Admin-Kontos -- Open WebUI 0.13 verlangt einen Besitzer
    (model.user_id NOT NULL); vor dem ersten Konto gibt es keinen (None)."""
    cur.execute("SELECT id FROM user WHERE role = 'admin' ORDER BY created_at LIMIT 1")
    row = cur.fetchone()
    return row[0] if row else None


# Values this seed wrote earlier and has since changed: a model still holding one
# gets the new value without --force (nobody chose it by hand).
_OLD_MODEL_PARAMS = {CHAT["modell"]: {"function_calling": "legacy"}}   # until ADR-0151

# Meta fields per model, merged in when missing (ADR-0151): "Generate an image"
# switched on in every new chat; with native tool calls this only offers the
# image tool, the model decides.
# Built-in tools Open WebUI offers in native mode that we switch off: the model
# used them unasked -- 2026-12-06 an "SVG logo" wish ended in an ask_user dialog
# (style questions) instead of SVG code. Time/date and knowledge come from our
# filter (scripts/rag/openwebui_filter.py); chats/memory/notes etc. aren't used here.
# "tools" lets the model write and install new Open WebUI tools (it tried
# create_tool for the same SVG wish) -- server-side code, never by the model.
# Kept: image_generation, web_search, code_interpreter, files (attached files).
_BUILTIN_AUS = {k: False for k in ("user_input", "time", "knowledge", "chats", "subagents", "memory", "notes",
                                   "channels", "calendar", "automations", "tasks", "notifications", "skills",
                                   "tools")}

MODEL_META_SEEDS: dict[str, dict] = {
    # ADR-0152: "SVG-Grafik" tool -- logos/illustrations as vector graphics.
    # ADR-0173: "Mnemosyneum Dateien" -- the owner's files, calendars and lists (read; changes after a yes).
    CHAT["modell"]: {"defaultFeatureIds": ["image_generation"], "builtinTools": _BUILTIN_AUS,
                     "toolIds": ["svg_grafik", "mnemo_dateien"]},
    "mnemo-coder": {"builtinTools": _BUILTIN_AUS},
}


def seed_model_meta(cur: sqlite3.Cursor, dry_run: bool) -> list[str]:
    changed = []
    for model_id, felder in MODEL_META_SEEDS.items():
        cur.execute("SELECT meta FROM model WHERE id = ?", (model_id,))
        row = cur.fetchone()
        if row is None:
            continue
        meta = json.loads(row[0] or "{}") or {}
        fehlend = {}
        for k, v in felder.items():
            if k not in meta:
                fehlend[k] = v
            elif isinstance(v, dict) and isinstance(meta[k], dict) and not set(v) <= set(meta[k]):
                fehlend[k] = {**v, **meta[k]}     # new sub-keys; values set by hand stay
            elif isinstance(v, list) and isinstance(meta[k], list) and not set(v) <= set(meta[k]):
                fehlend[k] = meta[k] + [x for x in v if x not in meta[k]]   # e.g. a new tool id
        if not fehlend:
            continue
        changed.append(f"model {model_id}: meta {fehlend!r}")
        if not dry_run:
            cur.execute("UPDATE model SET meta = ?, updated_at = ? WHERE id = ?",
                        (json.dumps({**meta, **fehlend}), int(time.time()), model_id))
    return changed


def seed_models(cur: sqlite3.Cursor, force: bool, dry_run: bool) -> list[str]:
    changed = []
    now = int(time.time())
    owner = _first_admin(cur)
    for model_id, params in MODEL_PARAM_SEEDS.items():
        cur.execute("SELECT params FROM model WHERE id = ?", (model_id,))
        row = cur.fetchone()
        if row is None:
            if owner is None:
                changed.append(f"model {model_id}: übersprungen (noch kein Admin-Konto -- nach dem ersten Login erneut ausführen)")
                continue
            changed.append(f"model {model_id}: created with params {params!r}")
            if not dry_run:
                cur.execute(
                    "INSERT INTO model (id, user_id, base_model_id, name, meta, params, created_at, updated_at, is_active) "
                    "VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 1)",
                    (model_id, owner, model_id, json.dumps({}), json.dumps(params), now, now),
                )
            continue

        current_params = json.loads(row[0]) if row[0] else {}
        # Drop our own outdated seed values so the new seed value wins (see _OLD_MODEL_PARAMS).
        for k, alt in _OLD_MODEL_PARAMS.get(model_id, {}).items():
            if current_params.get(k) == alt:
                current_params = {kk: vv for kk, vv in current_params.items() if kk != k}
        merged = {**current_params, **params} if force else {**params, **current_params}
        if merged == current_params:
            continue
        changed.append(f"model {model_id}: params {current_params!r} -> {merged!r}")
        if not dry_run:
            cur.execute(
                "UPDATE model SET params = ?, updated_at = ? WHERE id = ?",
                (json.dumps(merged), now, model_id),
            )
    return changed


def seed_custom_models(cur: sqlite3.Cursor, force: bool, dry_run: bool) -> list[str]:
    """Create our own models (CUSTOM_MODEL_SEEDS) or align them with --force."""
    changed = []
    now = int(time.time())
    owner = _first_admin(cur)
    for model_id, spec in CUSTOM_MODEL_SEEDS.items():
        if owner is None:
            changed.append(f"model {model_id}: übersprungen (noch kein Admin-Konto)")
            continue
        meta = {"profile_image_url": "/static/favicon.png", "description": spec["description"], "capabilities": None,
                **({"toolIds": spec["tools"]} if spec.get("tools") else {})}
        cur.execute("SELECT meta, params FROM model WHERE id = ?", (model_id,))
        row = cur.fetchone()
        exists = row is not None
        # A newly added tool (ADR-0145) must reach existing models without --force.
        tools_missing = exists and spec.get("tools") and \
            not set(spec["tools"]) <= set((json.loads(row[0] or "{}") or {}).get("toolIds") or [])
        # Likewise a parameter added to the seed later (e.g. function_calling).
        params_missing = exists and not set(spec["params"]) <= set(json.loads(row[1] or "{}") or {})
        if exists and not force and not tools_missing and not params_missing:
            continue
        changed.append(f"model {model_id}: {'updated' if exists else 'created'} (base {spec['base']})")
        if dry_run:
            continue
        if exists:
            cur.execute("UPDATE model SET base_model_id = ?, name = ?, meta = ?, params = ?, updated_at = ? WHERE id = ?",
                        (spec["base"], spec["name"], json.dumps(meta), json.dumps(spec["params"]), now, model_id))
        else:
            cur.execute(
                "INSERT INTO model (id, user_id, base_model_id, name, meta, params, created_at, updated_at, is_active) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
                (model_id, owner, spec["base"], spec["name"], json.dumps(meta), json.dumps(spec["params"]), now, now),
            )
    return changed


# --- RAG-Filterfunktion (scripts/rag/openwebui_filter.py) --------------------
FILTER_ID = "mnemosyneum_rag"
_FILTER_SOURCE_PATH = REPO_ROOT / "scripts" / "rag" / "openwebui_filter.py"


def seed_filter(cur: sqlite3.Cursor, dry_run: bool) -> list[str]:
    """Re-syncs the mnemosyneum_rag Filter's code from git into the
    `function` table -- unconditional (not gated by --force) since a
    Filter's code is meant to be exactly what's in git, never something
    an admin hand-edits in place the way a config value might be."""
    if not _FILTER_SOURCE_PATH.exists():
        return [f"skipped filter sync: {_FILTER_SOURCE_PATH} not found from this run location"]

    source = _FILTER_SOURCE_PATH.read_text(encoding="utf-8")
    cur.execute("SELECT content, valves, is_active, is_global FROM function WHERE id = ?", (FILTER_ID,))
    row = cur.fetchone()
    if row is None:
        return [f"skipped filter sync: no existing '{FILTER_ID}' function row to update (create it via Admin Settings -> Functions first)"]
    changed = []
    # The filter must be active and global, otherwise every chat silently
    # answers without the knowledge base. Found switched off on 2026-12-01
    # (after the core import had failed since 2026-11-23): the chat "knew
    # nothing about the Mnemosyneum". So the seed enforces it, not --force.
    if not (row[2] and row[3]):
        if not dry_run:
            cur.execute("UPDATE function SET is_active = 1, is_global = 1, updated_at = ? WHERE id = ?",
                        (int(time.time()), FILTER_ID))
        changed.append(f"function {FILTER_ID}: activated (is_active/is_global were {row[2]}/{row[3]})")
    if row[0] != source:
        if not dry_run:
            cur.execute(
                "UPDATE function SET content = ?, updated_at = ? WHERE id = ?",
                (source, int(time.time()), FILTER_ID),
            )
        changed.append(f"function {FILTER_ID}: content re-synced from {_FILTER_SOURCE_PATH.relative_to(REPO_ROOT)}")
    # ADR-0098: stored valves override the code defaults -- keep the
    # retrieval threshold in step with the embedding model (bge-m3: 0.50).
    valves = json.loads(row[1]) if row[1] else {}
    want = {**valves, **FILTER_VALVE_SEEDS}
    if want != valves:
        if not dry_run:
            cur.execute("UPDATE function SET valves = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(want), int(time.time()), FILTER_ID))
        changed.append(f"function {FILTER_ID}: valves {valves!r} -> {want!r}")
    return changed


# --- Tool "Webflyer" (scripts/rag/openwebui_webflyer_tool.py, ADR-0145) -------
TOOL_ID = "webflyer"
_TOOL_SOURCE_PATH = REPO_ROOT / "scripts" / "rag" / "openwebui_webflyer_tool.py"
TOOL_CLIENT = "openwebui-webflyer"   # Job API client that may ONLY use /v1/webflyer/...
_WEBFLYER_CLIENT = {"name": "Open WebUI (Werkzeug Webflyer)", "scopes": ["webflyer"],
                    # The owner's own chat edits the owner's projects (created on /webflyer
                    # with the owner's key) -- without this it would see none.
                    "webflyer_alle_projekte": True}
# Tool "SVG-Grafik" (scripts/rag/openwebui_svg_tool.py, ADR-0152/0153): creates
# projects on the logo page through its own key that may ONLY use /v1/logo/...
SVG_TOOL_ID = "svg_grafik"
SVG_TOOL_CLIENT = "openwebui-logo"
_SVG_CLIENT = {"name": "Open WebUI (Werkzeug SVG-Grafik)", "scopes": ["logo"]}
_SVG_TOOL_SOURCE_PATH = REPO_ROOT / "scripts" / "rag" / "openwebui_svg_tool.py"
# Tool "Mnemosyneum Dateien" (ADR-0173): files through the container mounts /daten/...,
# calendars and lists through Home Assistant. Needs no Job API key.
DATEIEN_TOOL_ID = "mnemo_dateien"
_DATEIEN_TOOL_SOURCE_PATH = REPO_ROOT / "services" / "ki" / "openwebui-tools" / "mnemo_dateien.py"
# Open WebUI generates a tool's function specs when it is saved in the editor;
# a row written here needs them too. They come from Open WebUI's own code
# (get_tool_specs), so they match what the editor would store. Importing it
# insists on WEBUI_SECRET_KEY -- a throwaway value, only for this one process.
_SPEC_SNIPPET = ("import sys, json, types; from open_webui.utils.tools import get_tool_specs; "
                 "m = types.ModuleType('t'); exec(sys.stdin.read(), m.__dict__); "
                 "print('SPECS=' + json.dumps(get_tool_specs(m.Tools())))")


def _tool_specs(source: str) -> list | None:
    inside = Path("/app/backend/open_webui").exists()
    cmd = (["python", "-c", _SPEC_SNIPPET] if inside else
           ["docker", "exec", "-i", "-e", "WEBUI_SECRET_KEY=spec-only", "openwebui", "python", "-c", _SPEC_SNIPPET])
    env = {**os.environ, "WEBUI_SECRET_KEY": "spec-only"}
    try:
        r = subprocess.run(cmd, input=source, capture_output=True, text=True, timeout=120, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    line = next((l for l in r.stdout.splitlines() if l.startswith("SPECS=")), "")
    return json.loads(line[6:]) if line else None


def _tool_client_key(dry_run: bool, client: str = TOOL_CLIENT, entry: dict | None = None) -> str:
    """Key of a Job API client that only one Open WebUI tool uses; created once
    (job-api-clients.json, gitignored, 0600). The Job API reloads the file by itself."""
    try:
        clients = json.loads(_JOB_CLIENTS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return ""
    if client not in clients and not dry_run:
        clients[client] = {"key": secrets.token_urlsafe(32), "enabled": True, "rate_limit_per_minute": 30,
                           **(entry or _WEBFLYER_CLIENT)}
        tmp = _JOB_CLIENTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(clients, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(_JOB_CLIENTS_FILE)
    return clients.get(client, {}).get("key", "")


def _seed_tool_row(cur: sqlite3.Cursor, dry_run: bool, tool_id: str, path: Path, name: str,
                   description: str, valves_extra: dict) -> list[str]:
    """Create/re-sync one Open WebUI tool from its file in git, like the RAG filter."""
    if not path.exists():
        return [f"skipped tool sync: {path} not found"]
    owner = _first_admin(cur)
    if owner is None:
        return [f"tool {tool_id}: übersprungen (noch kein Admin-Konto)"]
    source = path.read_text(encoding="utf-8")
    cur.execute("SELECT content, valves FROM tool WHERE id = ?", (tool_id,))
    row = cur.fetchone()
    valves = {**(json.loads(row[1]) if row and row[1] else {}), **valves_extra}
    if row and row[0] == source and json.loads(row[1] or "{}") == valves:
        return []
    specs = _tool_specs(source)
    if specs is None:
        return [f"tool {tool_id}: übersprungen (Funktionsbeschreibung nicht erzeugbar -- läuft der openwebui-Container?)"]
    now = int(time.time())
    meta = {"description": description, "manifest": {"version": "1.0.0"}}
    if not dry_run:
        if row:
            cur.execute("UPDATE tool SET content = ?, specs = ?, valves = ?, updated_at = ? WHERE id = ?",
                        (source, json.dumps(specs), json.dumps(valves), now, tool_id))
        else:
            cur.execute("INSERT INTO tool (id, user_id, name, content, specs, meta, created_at, updated_at, valves, is_active) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
                        (tool_id, owner, name, source, json.dumps(specs), json.dumps(meta), now, now, json.dumps(valves)))
    return [f"tool {tool_id}: {'re-synced' if row else 'created'} from {path.relative_to(REPO_ROOT)}"]


def seed_tool(cur: sqlite3.Cursor, dry_run: bool) -> list[str]:
    """Webflyer and SVG-Grafik, each with its own Job API key limited to its routes."""
    return (_seed_tool_row(cur, dry_run, TOOL_ID, _TOOL_SOURCE_PATH, "Webflyer",
                           "Websites aus Flyern (Webflyer-Agent) im Chat bearbeiten",
                           {"api_key": _tool_client_key(dry_run)})
            + _seed_tool_row(cur, dry_run, SVG_TOOL_ID, _SVG_TOOL_SOURCE_PATH, "SVG-Grafik",
                             "Logos und Illustrationen als SVG (Bildmodell + Vektorisierer)",
                             {"api_key": _tool_client_key(dry_run, SVG_TOOL_CLIENT, _SVG_CLIENT)})
            + _seed_tool_row(cur, dry_run, DATEIEN_TOOL_ID, _DATEIEN_TOOL_SOURCE_PATH, "Mnemosyneum Dateien",
                             "Eigene Dateien, Kalender und Listen; Änderungen nur nach Bestätigung", {}))


# --- Start -------------------------------------------------------------------
# ADR-0191: register the mcpo OpenAPI tool server so the local chat gets the
# MCP tools (wissen_*, web_*, system_status). Only when mcpo is configured
# (compose/ki/mcpo.env exists, created by the installer baustein "mcpo"). A
# MERGE, not a plain set: any tool server an admin added by hand is kept; we only
# add our own connection (info.id == "mnemosyneum") if it is missing.
_MCPO_ENV = REPO_ROOT / "compose" / "ki" / "mcpo.env"
_MCPO_CONNECTION = {
    "url": "http://mcpo:8000", "path": "openapi.json", "type": "openapi",
    "auth_type": "none", "forward_cookies": False, "headers": None, "key": "",
    "config": {"enable": True},
    "info": {"id": "mnemosyneum", "name": "Mnemosyneum",
             "description": "Wissensfragen, Websuche, Seite lesen, Systemstatus (ADR-0191)"},
}


def seed_tool_server(cur: sqlite3.Cursor, dry_run: bool) -> list[str]:
    if not _MCPO_ENV.exists():
        return []                                  # mcpo not enabled -> nothing to wire
    current = _get_config(cur, "tool_server.connections") or []
    if any((c.get("info") or {}).get("id") == "mnemosyneum" for c in current):
        return []                                  # already present -> idempotent
    neu = current + [_MCPO_CONNECTION]
    if not dry_run:
        _set_config(cur, "tool_server.connections", neu)
    return ["tool_server.connections: + mnemosyneum (mcpo)"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Report what would change, write nothing")
    parser.add_argument("--force", action="store_true", help="Overwrite even keys an admin may have since changed")
    args = parser.parse_args()

    db_path = _resolve_db_path()
    con = sqlite3.connect(db_path)
    try:
        cur = con.cursor()
        changed = (
            seed_config(cur, args.force, args.dry_run)
            + seed_models(cur, args.force, args.dry_run)
            # meta after the custom models: their update rewrites meta, the meta seed fills it in again
            + seed_custom_models(cur, args.force, args.dry_run)
            + seed_model_meta(cur, args.dry_run)
            + seed_filter(cur, args.dry_run)
            + seed_tool(cur, args.dry_run)
            + seed_tool_server(cur, args.dry_run)      # ADR-0191: mcpo tool server
        )
        if not args.dry_run:
            con.commit()
    finally:
        con.close()

    if not changed:
        print(f"Already up to date ({db_path}), nothing to change.")
        return 0

    prefix = "[dry-run] would change" if args.dry_run else "Changed"
    print(f"{prefix} in {db_path}:")
    for line in changed:
        print(f"  - {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
