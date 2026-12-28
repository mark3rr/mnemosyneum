"""Night shift -- idle detection: may the server work "on the side" right now? (ADR-0107)

The night shift should never be noticeable. It only starts or keeps working
if NONE of these apply:
  - an agent job is running (systemd units mnemo-job-*, except the Job API itself)
  - a knowledge pipeline or a knowledge hub job is running
    (mnemo-wissen-*, knowledge-url-*, mnemo-knowledge-pipeline*, mnemo-wiki-pipeline-*)
  - the user has loaded an Ollama model: a model in /api/ps that the
    night shift didn't use last itself (our own calls run with
    keep_alive=1m; if someone else then extends the model with the
    default of 5 min, its expiry lies noticeably behind ours).
    The CPU search model is shared infrastructure and can stay resident all day,
    and a model kept loaded for good (OLLAMA_KEEP_ALIVE=-1) is no sign of a user.
  - Open WebUI: an account was active in the last N minutes (user.last_active_at)
  - only when starting a task: 1-minute load per core above the threshold
    (not during work -- our own work produces load, after all)
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OLLAMA_PS = "http://127.0.0.1:11434/api/ps"
WEBUI_DB = REPO / "services" / "ki" / "openwebui" / "data" / "webui.db"
EIGEN_KEEP_ALIVE_S = 60          # must match hilfen.ollama() ("1m")
TOLERANZ_S = 45
DAUERHAFT_AB_S = 30 * 86400     # an expiry this far away means "never"

AGENT_MUSTER = ["mnemo-job-*"]
WISSEN_MUSTER = ["mnemo-wissen-*", "knowledge-url-*", "mnemo-knowledge-pipeline*", "mnemo-wiki-pipeline-*", "mnemo-adr*"]


def _aktive_units(muster: list[str]) -> list[str]:
    try:
        r = subprocess.run(["systemctl", "list-units", "--type=service", "--state=active,activating", "--no-legend",
                            "--plain", *muster], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [z.split()[0] for z in r.stdout.splitlines() if z.strip() and not z.startswith("mnemo-job-api")]


def _zeit(text: str) -> float:
    """Ollama returns nanoseconds ("...:01.123456789+01:00") -- cut to microseconds."""
    text = re.sub(r"(\.\d{6})\d+", r"\1", text.replace("Z", "+00:00"))
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return 0.0


def _geladene_modelle() -> list[dict]:
    try:
        with urllib.request.urlopen(OLLAMA_PS, timeout=5) as r:
            return json.load(r).get("models", [])
    except (OSError, ValueError):
        return []


def dauerhaft_geladen(name: str) -> bool:
    """Is this model kept loaded for good (OLLAMA_KEEP_ALIVE=-1, ADR-0208)? Then the night
    shift must not send a keep_alive of its own: "1m" unloaded the chat model, and the first
    question in the morning waited three seconds for it (2026-12-28)."""
    return any(name in (m.get("name"), m.get("model")) and _zeit(m.get("expires_at", "")) > time.time() + DAUERHAFT_AB_S
               for m in _geladene_modelle())


def fremde_modelle(eigene: dict) -> list[str]:
    fremd = []
    for m in _geladene_modelle():
        name = m.get("name") or m.get("model") or "?"
        # rag/core.py keeps the CPU search model resident for 24 hours.
        # A summary can load it during the night shift itself. Only exempt
        # this exact model when Ollama explicitly reports zero GPU memory.
        vram = m.get("size_vram")
        if name in ("bge-m3", "bge-m3:latest") and type(vram) is int and vram == 0:
            continue
        zuletzt_selbst = float(eigene.get(name, 0))
        ablauf = _zeit(m.get("expires_at", ""))
        if ablauf > time.time() + DAUERHAFT_AB_S:
            continue                         # always loaded, says nothing about a user
        unseres = zuletzt_selbst and ablauf <= zuletzt_selbst + EIGEN_KEEP_ALIVE_S + TOLERANZ_S
        if not unseres:
            fremd.append(name)
    return fremd


def webui_aktiv_vor_minuten() -> float | None:
    """Minutes since an Open WebUI account's last activity (None = unknown)."""
    if not WEBUI_DB.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{WEBUI_DB}?mode=ro", uri=True, timeout=5)
        letzte = con.execute("SELECT max(last_active_at) FROM user").fetchone()[0]
        con.close()
    except sqlite3.Error:
        return None
    return (time.time() - float(letzte)) / 60 if letzte else None


ASK_AKTIVITAET = REPO / "generated" / "reports" / "last-ask-activity"


def ask_aktiv_vor_minuten() -> float | None:
    """Minutes since the last terminal/voice/Assist question (ADR-0208). Those go
    through the Ask API, which touches this file -- they do NOT show up in Open
    WebUI's last_active_at, so without this the night shift kept hammering the
    embedding model while someone was talking to the terminal."""
    try:
        return (time.time() - ASK_AKTIVITAET.stat().st_mtime) / 60
    except OSError:
        return None


def last_pro_kern() -> float:
    return os.getloadavg()[0] / (os.cpu_count() or 1)


def blockiert(pausen: dict, eigene_modelle: dict, beim_start: bool) -> str | None:
    """The first reason against working -- or None (= quiet)."""
    if pausen.get("agent_jobs_blockieren", True):
        jobs = _aktive_units(AGENT_MUSTER)
        if jobs:
            return f"Agent-Auftrag läuft ({len(jobs)})"
    if pausen.get("wissen_jobs_blockieren", True):
        jobs = _aktive_units(WISSEN_MUSTER)
        if jobs:
            return f"Wissens-Job läuft ({jobs[0].removesuffix('.service')[:40]})"
    if pausen.get("fremde_modelle_blockieren", True):
        fremd = fremde_modelle(eigene_modelle)
        if fremd:
            return f"KI-Modell vom Nutzer geladen ({fremd[0]})"
    grenze = float(pausen.get("nutzer_inaktiv_minuten", 20))
    vor = webui_aktiv_vor_minuten()
    if grenze > 0 and vor is not None and vor < grenze:
        return f"Nutzer im Chat aktiv (vor {vor:.0f} min)"
    # ADR-0208: terminal/voice/Assist counts as activity too (goes via the Ask API).
    vor_ask = ask_aktiv_vor_minuten()
    if grenze > 0 and vor_ask is not None and vor_ask < grenze:
        return f"Sprach-/Terminal-Anfrage aktiv (vor {vor_ask:.0f} min)"
    if beim_start:
        last = last_pro_kern()
        if last > float(pausen.get("max_last_pro_kern", 0.6)):
            return f"Server ausgelastet (Last {last:.2f}/Kern)"
    return None
