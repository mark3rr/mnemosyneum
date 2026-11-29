"""Night shift -- load, validate, save the configuration (ADR-0107).

File: config/mnemo/nachtschicht.json (not versioned: changed via the page
/nachtschicht and belongs to your own instance). Template in the repo:
config/mnemo/nachtschicht.example.json. If the file is missing, the
defaults below apply -- so the night shift also runs without setup.

Structure:
  aktiv            main switch
  fenster          {"start": "01:00", "ende": "06:00"} -- may cross midnight
  pausen           pause conditions (see bedingungen.py)
  aufgaben         list in execution order; per task:
                   id, aktiv, wochentage (ISO 1=Mon..7=Sun), budget_minuten
                   + task-specific fields (defaults in the task module)
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATEI = REPO / "config" / "mnemo" / "nachtschicht.json"
ALLE_TAGE = [1, 2, 3, 4, 5, 6, 7]

STANDARD = {
    "aktiv": True,
    "fenster": {"start": "01:00", "ende": "06:00"},
    "pausen": {
        # 1-minute load per CPU core above which a task doesn't even start
        "max_last_pro_kern": 0.6,
        # Open WebUI: user active in the last N minutes -> wait or abort
        "nutzer_inaktiv_minuten": 20,
        "agent_jobs_blockieren": True,     # running sprints/tasks (mnemo-job-*)
        "wissen_jobs_blockieren": True,    # knowledge pipeline, knowledge hub jobs
        "fremde_modelle_blockieren": True, # Ollama model loaded by the user
    },
    "aufgaben": [],                        # filled from the registry with defaults
}


def _aufgaben_standard() -> list[dict]:
    from aufgaben import REGISTRY
    liste = []
    for aid, modul in REGISTRY.items():
        info = modul.AUFGABE
        liste.append({"id": aid, "aktiv": info.get("aktiv", True), "wochentage": list(info.get("wochentage", ALLE_TAGE)),
                      "budget_minuten": info.get("budget_minuten", 30), **copy.deepcopy(info.get("einstellungen", {}))})
    return liste


def laden() -> dict:
    """Configuration completed with defaults; unknown tasks are dropped,
    new ones (e.g. after an update) are appended at the end."""
    cfg = copy.deepcopy(STANDARD)
    gespeichert = {}
    if DATEI.exists():
        try:
            gespeichert = json.loads(DATEI.read_text())
        except (OSError, json.JSONDecodeError):
            gespeichert = {}
    cfg["aktiv"] = bool(gespeichert.get("aktiv", cfg["aktiv"]))
    cfg["fenster"].update({k: v for k, v in (gespeichert.get("fenster") or {}).items() if k in ("start", "ende")})
    cfg["pausen"].update({k: v for k, v in (gespeichert.get("pausen") or {}).items() if k in cfg["pausen"]})
    standard = {a["id"]: a for a in _aufgaben_standard()}
    reihenfolge = [a.get("id") for a in gespeichert.get("aufgaben") or [] if a.get("id") in standard]
    reihenfolge += [aid for aid in standard if aid not in reihenfolge]
    eigene = {a.get("id"): a for a in gespeichert.get("aufgaben") or []}
    cfg["aufgaben"] = [{**standard[aid], **{k: v for k, v in (eigene.get(aid) or {}).items() if k in standard[aid]}}
                       for aid in reihenfolge]
    return cfg


def pruefen(cfg: dict) -> list[str]:
    fehler = []
    for k in ("start", "ende"):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(cfg.get("fenster", {}).get(k, ""))):
            fehler.append(f"Zeitfenster {k}: Format HH:MM")
    p = cfg.get("pausen", {})
    if not 0.05 <= float(p.get("max_last_pro_kern", 0.6)) <= 4:
        fehler.append("max_last_pro_kern: 0.05 bis 4")
    if not 0 <= int(p.get("nutzer_inaktiv_minuten", 20)) <= 240:
        fehler.append("nutzer_inaktiv_minuten: 0 bis 240")
    for a in cfg.get("aufgaben", []):
        if not 1 <= int(a.get("budget_minuten", 0)) <= 600:
            fehler.append(f"{a.get('id')}: Zeitbudget 1 bis 600 Minuten")
        if not a.get("wochentage") or any(int(t) not in ALLE_TAGE for t in a["wochentage"]):
            fehler.append(f"{a.get('id')}: Wochentage 1-7, mindestens einer")
    return fehler


def speichern(neu: dict) -> dict:
    """Von der Seite /nachtschicht: prüfen, mit Standard zusammenführen, atomar schreiben."""
    basis = laden()
    basis["aktiv"] = bool(neu.get("aktiv", basis["aktiv"]))
    basis["fenster"].update({k: str(v) for k, v in (neu.get("fenster") or {}).items() if k in ("start", "ende")})
    for k, v in (neu.get("pausen") or {}).items():
        if k in basis["pausen"]:
            basis["pausen"][k] = type(basis["pausen"][k])(v)
    if neu.get("aufgaben"):
        alt = {a["id"]: a for a in basis["aufgaben"]}
        liste = []
        for a in neu["aufgaben"]:
            if a.get("id") in alt and a["id"] not in [x["id"] for x in liste]:
                eintrag = dict(alt[a["id"]])
                for k, v in a.items():
                    if k in eintrag and k != "id":
                        eintrag[k] = [int(t) for t in v] if k == "wochentage" else type(eintrag[k])(v) if eintrag[k] is not None else v
                liste.append(eintrag)
        liste += [a for a in basis["aufgaben"] if a["id"] not in [x["id"] for x in liste]]
        basis["aufgaben"] = liste
    fehler = pruefen(basis)
    if fehler:
        raise ValueError("; ".join(fehler))
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(basis, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, 0o644)
    tmp.replace(DATEI)
    return basis
