"""Night shift -- shared helpers for the tasks (ADR-0107).

  ollama()          text generation with keep_alive=1m, unless the model stays loaded
                    for good anyway; remembers the model as
                    "own" (so bedingungen.fremde_modelle distinguishes
                    night shift load from user activity)
  push()            notification to the owner (scripts/jobs/mitteilungen.py, ADR-0216)
  offene_doku()      documentation pages not learned yet
  pipeline_starten() knowledge pipeline + index in the background (like the Job API)
  dienstnutzer_besitz() give new files to the service user (the pipeline container
                    runs under its uid and writes status back)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import bedingungen
import zustand

REPO = Path(__file__).resolve().parents[2]
OLLAMA = "http://127.0.0.1:11434"
sys.path.insert(0, str(REPO / "scripts"))           # from rag import core
sys.path.insert(0, str(REPO / "scripts" / "jobs"))  # push_notify, health_manager, system_stats


def ollama(modell: str, prompt: str, num_ctx: int | None = None, max_token: int = 400) -> str:
    # Default num_ctx: the central one when this is the central chat model
    # (ki-modelle.json) -- a different value would make Ollama reload it.
    if num_ctx is None:
        from rag.core import ki_modelle
        chat = ki_modelle()["chat"]
        num_ctx = int(chat["num_ctx"]) if modell == chat["modell"] else 8192
    zustand.modell_merken(modell)
    # A model that stays loaded anyway keeps its own setting (bedingungen.dauerhaft_geladen).
    halten = {} if bedingungen.dauerhaft_geladen(modell) else {"keep_alive": "1m"}
    daten = json.dumps({"model": modell, "prompt": prompt, "stream": False, "think": False, **halten,
                        "options": {"num_ctx": num_ctx, "temperature": 0.2, "num_predict": max_token}}).encode()
    req = urllib.request.Request(OLLAMA + "/api/generate", data=daten, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        antwort = (json.load(r).get("response") or "").strip()
    zustand.modell_merken(modell)                    # Ablaufzeit beginnt nach der Antwort
    return antwort


def push(titel: str, text: str, url: str = "/nachtschicht", tag: str = "nachtschicht") -> dict:
    try:
        import mitteilungen
        return mitteilungen.senden("nachtschicht", titel, text, url=url, tag=tag)
    except Exception as exc:  # noqa: BLE001 -- ohne Push-Einrichtung einfach weiter
        return {"sent": 0, "fehler": type(exc).__name__}


def dienstnutzer() -> str:
    import yaml
    try:
        return (yaml.safe_load((REPO / "config" / "mnemo" / "deployment.yml").read_text()) or {}).get("service_user") or ""
    except OSError:
        return ""


def dienstnutzer_besitz(*pfade: Path) -> None:
    nutzer = dienstnutzer()
    if nutzer:
        subprocess.run(["chown", f"{nutzer}:", *map(str, pfade)], check=False, capture_output=True)


def pipeline_starten(grund: str) -> Path:
    """Same chain as the Job API (pipeline controller, then Qdrant index)."""
    log = REPO / "generated" / "reports" / f"knowledge-url-pipeline-{time.strftime('%Y%m%d-%H%M%S')}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["systemd-run", f"--unit=knowledge-url-nachtschicht-{int(time.time())}", "--collect",
                    f"--working-directory={REPO}", "--nice=15", "bash", "-c",
                    f"'{REPO}/scripts/knowledge-pipeline-run.sh' > '{log}' 2>&1"], check=False, capture_output=True)
    return log


def offene_doku() -> int:
    """Number of active sources under docs/ whose file changed since it was last learned.
    Same test as in knowledge-pipeline-run.sh."""
    import hashlib
    import json
    offen = 0
    for f in (REPO / "knowledge" / "sources").glob("*.json"):
        try:
            quelle = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        uri = quelle.get("uri") or ""
        datei = REPO / uri
        if quelle.get("active") and uri.startswith("docs/") and datei.is_file():
            offen += hashlib.sha256(datei.read_bytes()).hexdigest() != quelle.get("last_known_checksum")
    return offen


def slug(text: str, ersatz: str = "eintrag") -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80] or ersatz
