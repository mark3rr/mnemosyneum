"""Nachtschicht -- Laufzustand und Verlauf (ADR-0107).

Datei: generated/nachtschicht/state.json (nicht versioniert). Schreibt nur der
Runner (genau einer gleichzeitig, flock); Job API und system_stats lesen.
Enthält keine Inhalte -- nur Status, Zeiten, kurze Meldungen und Zähler.

  status        laeuft | pausiert | wartet | fertig | aus
  grund         warum pausiert/wartet (für Dashboard-Chip und Seite)
  aufgabe       gerade laufende Aufgabe (id)
  aufgaben.<id> nacht, fertig, verbraucht_s, letzte[] (max. 10 Läufe)
  eigene_modelle  Ollama-Modelle, die die Nachtschicht selbst geladen hat
                  (Name -> Zeitstempel) -- Grundlage, um Nutzer-Modelle zu erkennen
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
