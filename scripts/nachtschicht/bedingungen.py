"""Nachtschicht -- Ruhe-Erkennung: darf der Server gerade "nebenbei" arbeiten? (ADR-0107)

Die Nachtschicht soll nie spürbar sein. Sie startet bzw. arbeitet nur weiter,
wenn NICHTS davon zutrifft:
  - ein Agent-Auftrag läuft (systemd-Units mnemo-job-*, außer der Job API selbst)
  - eine Wissens-Pipeline oder ein Wissen-Hub-Auftrag läuft
    (mnemo-wissen-*, knowledge-url-*, mnemo-knowledge-pipeline*, mnemo-wiki-pipeline-*)
  - der Nutzer hat ein Ollama-Modell geladen: ein Modell in /api/ps, das die
    Nachtschicht nicht selbst zuletzt benutzt hat (eigene Aufrufe laufen mit
    keep_alive=1m; verlängert jemand anderes das Modell danach mit dem
    Standard von 5 min, liegt dessen Ablaufzeit spürbar hinter unserer)
  - Open WebUI: ein Konto war in den letzten N Minuten aktiv (user.last_active_at)
  - nur beim Start einer Aufgabe: 1-Minuten-Last je Kern über der Schwelle
    (während der Arbeit nicht -- die eigene Arbeit erzeugt ja Last)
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
EIGEN_KEEP_ALIVE_S = 60          # muss zu hilfen.ollama() passen ("1m")
TOLERANZ_S = 45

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
    """Ollama liefert Nanosekunden ("…:01.123456789+01:00") -- auf Mikrosekunden kürzen."""
    text = re.sub(r"(\.\d{6})\d+", r"\1", text.replace("Z", "+00:00"))
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return 0.0


def fremde_modelle(eigene: dict) -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA_PS, timeout=5) as r:
            modelle = json.load(r).get("models", [])
    except (OSError, ValueError):
        return []
    fremd = []
    for m in modelle:
        name = m.get("name") or m.get("model") or "?"
        zuletzt_selbst = float(eigene.get(name, 0))
        ablauf = _zeit(m.get("expires_at", ""))
        unseres = zuletzt_selbst and ablauf <= zuletzt_selbst + EIGEN_KEEP_ALIVE_S + TOLERANZ_S
        if not unseres:
            fremd.append(name)
    return fremd


def webui_aktiv_vor_minuten() -> float | None:
    """Minuten seit der letzten Aktivität eines Open-WebUI-Kontos (None = unbekannt)."""
    if not WEBUI_DB.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{WEBUI_DB}?mode=ro", uri=True, timeout=5)
        letzte = con.execute("SELECT max(last_active_at) FROM user").fetchone()[0]
        con.close()
    except sqlite3.Error:
        return None
    return (time.time() - float(letzte)) / 60 if letzte else None


def last_pro_kern() -> float:
    return os.getloadavg()[0] / (os.cpu_count() or 1)


def blockiert(pausen: dict, eigene_modelle: dict, beim_start: bool) -> str | None:
    """Erster Grund, der gegen Arbeit spricht -- oder None (= Ruhe)."""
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
    if beim_start:
        last = last_pro_kern()
        if last > float(pausen.get("max_last_pro_kern", 0.6)):
            return f"Server ausgelastet (Last {last:.2f}/Kern)"
    return None
