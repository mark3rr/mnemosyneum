"""Night shift -- run state and history (ADR-0107).

File: generated/nachtschicht/state.json (not versioned). Only the
runner writes (exactly one at a time, flock); Job API and system_stats read.
Contains no content -- only status, times, short messages and counters.

  status        laeuft | pausiert | wartet | fertig | aus
  grund         why paused/waiting (for dashboard chip and page)
  aufgabe       task currently running (id)
  aufgaben.<id> nacht, fertig, verbraucht_s, letzte[] (max. 10 runs)
  eigene_modelle  Ollama models the night shift loaded itself
                  (name -> timestamp) -- basis for detecting user models
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "generated" / "nachtschicht"
DATEI = ORDNER / "state.json"
STOP = ORDNER / "stop"
MAX_VERLAUF = 10


def lesen() -> dict:
    try:
        return json.loads(DATEI.read_text())
    except (OSError, json.JSONDecodeError):
        return {"status": "wartet", "aufgaben": {}, "eigene_modelle": {}}


def schreiben(zustand: dict) -> None:
    ORDNER.mkdir(parents=True, exist_ok=True)
    zustand["aktualisiert"] = time.time()
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(zustand, ensure_ascii=False, indent=1))
    os.chmod(tmp, 0o644)                  # Dashboard-Statistik liest mit
    tmp.replace(DATEI)


def setzen(**felder) -> dict:
    z = lesen()
    z.update(felder)
    schreiben(z)
    return z


def aufgabe(z: dict, aid: str) -> dict:
    return z.setdefault("aufgaben", {}).setdefault(aid, {"nacht": "", "fertig": False, "verbraucht_s": 0, "letzte": []})


def lauf_eintragen(aid: str, start: float, ergebnis: str, meldung: str, nacht: str, fertig: bool) -> None:
    """Einen Lauf protokollieren und den Nacht-Zähler (Budget) fortschreiben."""
    z = lesen()
    a = aufgabe(z, aid)
    dauer = round(time.time() - start, 1)
    if a.get("nacht") != nacht:
        a.update({"nacht": nacht, "fertig": False, "verbraucht_s": 0})
    a["verbraucht_s"] = round(a.get("verbraucht_s", 0) + dauer, 1)
    a["fertig"] = a["fertig"] or fertig
    a["letzte"] = ([{"start": start, "dauer_s": dauer, "ergebnis": ergebnis, "meldung": meldung[:300]}]
                   + a.get("letzte", []))[:MAX_VERLAUF]
    schreiben(z)


def modell_merken(name: str) -> None:
    z = lesen()
    z.setdefault("eigene_modelle", {})[name] = time.time()
    schreiben(z)
