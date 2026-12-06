"""Night shift task: project the knowledge map (ADR-0122).

Rebuilds the 2D projection of the semantic knowledge map at night
(generated/wissenskarte.json), so the dashboard page /wissenskarte.html shows
the current state in the morning without computing anything itself. The actual work
lives in scripts/rag/wissenskarte_projektion.py; here only the integration.

The projection prefers UMAP (nicest local structure). UMAP/scikit-learn
can't be kept in the system Python (Debian 12, PEP 668), so they live in
their own venv under generated/wissenskarte/venv (see
services/ki/wissenskarte/setup.sh). If the venv exists, the projection runs as a
SUBPROCESS with its Python -- so the heavy packages are cleanly decoupled.
If the venv is missing (or the run fails), the task falls back to the
IN-PROCESS path with PCA (numpy only): robust, never fails hard.

Lightweight: a run reads the Qdrant vectors of all collections, averages
per knowledge object and reduces to 2D. That takes a good minute on the reference server
and fits comfortably into the budget. Abort-safe: writing only happens
at the end, atomically -- an aborted run leaves the previous map
unchanged.
"""
from __future__ import annotations

# --- Section: imports and paths ----------------------------------------------
import json
import subprocess
import sys
from pathlib import Path

import hilfen  # noqa: F401 -- imported for its side effect: puts scripts/ on sys.path (-> from rag import ...)

from rag import wissenskarte_projektion  # noqa: E402

# Fixed paths relative to the repo root (two levels above scripts/rag/).
# Determined via the projection's __file__ -- independent of the working directory.
REPO_ROOT = Path(wissenskarte_projektion.__file__).resolve().parents[2]
VENV_PYTHON = REPO_ROOT / "generated" / "wissenskarte" / "venv" / "bin" / "python"
PROJEKTION_PY = REPO_ROOT / "scripts" / "rag" / "wissenskarte_projektion.py"
AUSGABE = REPO_ROOT / "generated" / "wissenskarte.json"

AUFGABE = {
    # *_en: English texts for the night shift page's language switch (ADR-0136)
    "titel_en": 'Knowledge map',
    "beschreibung_en": 'Re-project the semantic 2D map of all knowledge objects (Qdrant vectors -> wissenskarte.json).',
    "titel": "Wissenskarte",
    "beschreibung": "Semantische 2D-Karte aller Wissensobjekte neu projizieren (Qdrant-Vektoren -> wissenskarte.json).",
    "aktiv": True,
    "wochentage": [1, 2, 3, 4, 5, 6, 7],   # daily -- the map should be current
    "budget_minuten": 15,
    "einstellungen": {},
    "felder": {},
}


# --- Section: read the message from the written map ---------------------------
def _meldung_aus_ausgabe(fallback_methode: str = "?") -> str:
    """Read numbers for the dashboard message from the map just written.

    After the subprocess run the result is only available as a file; from it
    only report count and method -- no content (the message appears in the
    dashboard)."""
    try:
        karte = json.loads(AUSGABE.read_text())
        return (f"{karte.get('anzahl', 0)} Objekte projiziert "
                f"(Verfahren {karte.get('methode', fallback_methode)})")
    except (OSError, json.JSONDecodeError):
        return "Wissenskarte projiziert"


# --- Section: execution ------------------------------------------------------
def ausfuehren(ctx) -> dict:
    if ctx.probelauf:
        return {"fertig": True, "meldung": "Probelauf: wuerde die Wissenskarte neu projizieren"}
    ctx.pruefen()                               # before the (longer) run: respect abort conditions

    # Prefer our own venv (UMAP) via subprocess. The projection sets up
    # its path itself (from rag import core) and writes the file
    # atomically -- here we only trigger it and report the result from the file.
    if VENV_PYTHON.exists():
        try:
            subprocess.run([str(VENV_PYTHON), str(PROJEKTION_PY)],
                           cwd=str(REPO_ROOT), check=True)
            ctx.pruefen()
            return {"fertig": True, "meldung": _meldung_aus_ausgabe("umap")}
        except subprocess.CalledProcessError as exc:
            # venv present, but the run failed -> honestly redo it in-process,
            # so the map still gets updated (robust PCA fallback instead of aborting).
            sys.stderr.write(
                f"[wissenskarte] venv-Lauf fehlgeschlagen (rc={exc.returncode}) -> PCA-Fallback\n")

    # No venv (or venv run failed): in-process with PCA fallback.
    karte = wissenskarte_projektion.projektion_bauen()
    ctx.pruefen()
    wissenskarte_projektion.schreiben(karte)
    # No content in the message (it appears in the dashboard) -- only numbers.
    return {"fertig": True,
            "meldung": f"{karte['anzahl']} Objekte projiziert (Verfahren {karte['methode']})"}
