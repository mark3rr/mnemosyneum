"""Nachtschicht-Aufgabe: Wissenskarte projizieren (ADR-0122).

Baut nachts die 2D-Projektion der semantischen Wissenskarte neu
(generated/wissenskarte.json), damit die Dashboard-Seite /wissenskarte.html am
Morgen die aktuelle Lage zeigt, ohne selbst zu rechnen. Die eigentliche Arbeit
steckt in scripts/rag/wissenskarte_projektion.py; hier nur die Anbindung.

Projektion bevorzugt mit UMAP (schoenste lokale Struktur). UMAP/scikit-learn
lassen sich im System-Python nicht halten (Debian 12, PEP 668), liegen daher in
einem eigenen venv unter generated/wissenskarte/venv (siehe
services/ki/wissenskarte/setup.sh). Ist das venv da, laeuft die Projektion per
SUBPROZESS mit dessen Python -- so sind die schweren Pakete sauber entkoppelt.
Fehlt das venv (oder scheitert der Lauf), faellt die Aufgabe auf den
IN-PROCESS-Weg mit PCA (numpy-only) zurueck: robust, nie hart scheitern.

Leichtgewichtig: ein Lauf liest die Qdrant-Vektoren aller Sammlungen, mittelt
je Wissensobjekt und reduziert auf 2D. Das dauert auf dem Referenzserver gut
eine Minute und passt damit bequem ins Budget. Abbruchfest: geschrieben wird
erst am Ende, atomar -- ein abgebrochener Lauf hinterlaesst die vorige Karte
unveraendert.
"""
from __future__ import annotations

# --- Abschnitt: Importe und Pfade --------------------------------------------
import json
import subprocess
import sys
from pathlib import Path

import hilfen  # ergaenzt sys.path um scripts/ (-> from rag import ...)

from rag import wissenskarte_projektion  # noqa: E402

# Feste Pfade relativ zum Repo-Wurzelverzeichnis (zwei Ebenen ueber scripts/rag/).
# Ueber __file__ der Projektion bestimmt -- unabhaengig vom Arbeitsverzeichnis.
REPO_ROOT = Path(wissenskarte_projektion.__file__).resolve().parents[2]
VENV_PYTHON = REPO_ROOT / "generated" / "wissenskarte" / "venv" / "bin" / "python"
PROJEKTION_PY = REPO_ROOT / "scripts" / "rag" / "wissenskarte_projektion.py"
AUSGABE = REPO_ROOT / "generated" / "wissenskarte.json"

AUFGABE = {
    "titel": "Wissenskarte",
    "beschreibung": "Semantische 2D-Karte aller Wissensobjekte neu projizieren (Qdrant-Vektoren -> wissenskarte.json).",
    "aktiv": True,
    "wochentage": [1, 2, 3, 4, 5, 6, 7],   # taeglich -- die Karte soll aktuell sein
    "budget_minuten": 15,
    "einstellungen": {},
    "felder": {},
}


# --- Abschnitt: Meldung aus der geschriebenen Karte ablesen -------------------
def _meldung_aus_ausgabe(fallback_methode: str = "?") -> str:
    """Zahlen fuer die Dashboard-Meldung aus der eben geschriebenen Karte lesen.

    Nach dem Subprozess-Lauf steht das Ergebnis nur als Datei bereit; hieraus
    nur Anzahl und Verfahren melden -- keine Inhalte (die Meldung erscheint im
    Dashboard)."""
    try:
        karte = json.loads(AUSGABE.read_text())
        return (f"{karte.get('anzahl', 0)} Objekte projiziert "
                f"(Verfahren {karte.get('methode', fallback_methode)})")
    except (OSError, json.JSONDecodeError):
        return "Wissenskarte projiziert"


# --- Abschnitt: Ausfuehrung --------------------------------------------------
def ausfuehren(ctx) -> dict:
    if ctx.probelauf:
        return {"fertig": True, "meldung": "Probelauf: wuerde die Wissenskarte neu projizieren"}
    ctx.pruefen()                               # vor dem (laengeren) Lauf: Abbruchbedingungen achten

    # Bevorzugt das eigene venv (UMAP) per Subprozess. Die Projektion haengt sich
    # ihren Pfad selbst zurecht (from rag import core) und schreibt die Datei
    # atomar -- hier nur anstossen und das Ergebnis aus der Datei melden.
    if VENV_PYTHON.exists():
        try:
            subprocess.run([str(VENV_PYTHON), str(PROJEKTION_PY)],
                           cwd=str(REPO_ROOT), check=True)
            ctx.pruefen()
            return {"fertig": True, "meldung": _meldung_aus_ausgabe("umap")}
        except subprocess.CalledProcessError as exc:
            # venv vorhanden, aber Lauf gescheitert -> ehrlich in-process nachziehen,
            # damit die Karte trotzdem aktuell wird (robuster PCA-Fallback statt Abbruch).
            sys.stderr.write(
                f"[wissenskarte] venv-Lauf fehlgeschlagen (rc={exc.returncode}) -> PCA-Fallback\n")

    # Kein venv (oder venv-Lauf gescheitert): in-process mit PCA-Fallback.
    karte = wissenskarte_projektion.projektion_bauen()
    ctx.pruefen()
    wissenskarte_projektion.schreiben(karte)
    # Keine Inhalte in der Meldung (sie erscheint im Dashboard) -- nur Zahlen.
    return {"fertig": True,
            "meldung": f"{karte['anzahl']} Objekte projiziert (Verfahren {karte['methode']})"}
