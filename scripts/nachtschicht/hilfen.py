"""Nachtschicht -- gemeinsame Helfer für die Aufgaben (ADR-0107).

  ollama()          Textgenerierung mit keep_alive=1m; merkt sich das Modell als
                    "eigenes" (bedingungen.fremde_modelle unterscheidet so
                    Nachtschicht-Last von Nutzer-Aktivität)
  push()            Web-Push an die Mnemosyneum-App (scripts/jobs/push_notify.py)
  pipeline_starten() Wissenspipeline + Index im Hintergrund (wie die Job API)
  dienstnutzer_besitz() neue Dateien dem Dienstnutzer geben (Pipeline-Container
                    läuft unter dessen uid und schreibt Status zurück)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import zustand

REPO = Path(__file__).resolve().parents[2]
OLLAMA = "http://127.0.0.1:11434"
sys.path.insert(0, str(REPO / "scripts"))           # from rag import core
sys.path.insert(0, str(REPO / "scripts" / "jobs"))  # push_notify, health_manager, system_stats


def ollama(modell: str, prompt: str, num_ctx: int = 8192, max_token: int = 400) -> str:
    zustand.modell_merken(modell)
    daten = json.dumps({"model": modell, "prompt": prompt, "stream": False, "think": False, "keep_alive": "1m",
                        "options": {"num_ctx": num_ctx, "temperature": 0.2, "num_predict": max_token}}).encode()
    req = urllib.request.Request(OLLAMA + "/api/generate", data=daten, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        antwort = (json.load(r).get("response") or "").strip()
    zustand.modell_merken(modell)                    # Ablaufzeit beginnt nach der Antwort
    return antwort


def push(titel: str, text: str, url: str = "/nachtschicht", tag: str = "nachtschicht") -> dict:
    try:
        import push_notify
        return push_notify.send_all(titel, text, url=url, tag=tag)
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
    """Gleiche Kette wie die Job API (Pipeline Controller, dann Qdrant-Index)."""
    log = REPO / "generated" / "reports" / f"knowledge-url-pipeline-{time.strftime('%Y%m%d-%H%M%S')}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["systemd-run", f"--unit=knowledge-url-nachtschicht-{int(time.time())}", "--collect",
                    f"--working-directory={REPO}", "--nice=15", "bash", "-c",
                    f"'{REPO}/scripts/knowledge-pipeline-run.sh' > '{log}' 2>&1"], check=False, capture_output=True)
    return log


def slug(text: str, ersatz: str = "eintrag") -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80] or ersatz
