"""Night shift task: teach the knowledge base the current documentation (ADR-0214).

A new or changed page in docs/ was only searchable after someone ran
register-wiki-sources.py and knowledge-pipeline-run.sh by hand. Pages stayed
unknown for days, and the chat then invented answers about our own devices
(2026-12-27, Cardputer keys). This task registers new wiki pages and starts the
pipeline when a page differs from what was last learned.

The pipeline runs as its own systemd unit (hilfen.pipeline_starten). While it is
running the night shift pauses by itself (bedingungen.WISSEN_MUSTER) and goes on
at the next timer tick, so this task comes first and needs only a short budget.
"""
from __future__ import annotations

import subprocess
import sys

import hilfen

AUFGABE = {
    "titel": "Doku lernen",
    "titel_en": "Learn the documentation",
    "beschreibung": "Neue und geänderte Wiki-Seiten in die Wissensbasis aufnehmen, damit der Chat sie kennt.",
    "beschreibung_en": "Add new and changed wiki pages to the knowledge base, so the chat knows them.",
    "aktiv": True,
    "wochentage": [1, 2, 3, 4, 5, 6, 7],
    "budget_minuten": 5,
    "einstellungen": {},
    "felder": {},
}


def ausfuehren(ctx) -> dict:
    ctx.pruefen()
    if not ctx.probelauf:
        subprocess.run([sys.executable, str(hilfen.REPO / "scripts" / "register-wiki-sources.py")],
                       check=True, capture_output=True, timeout=60)
    offen = hilfen.offene_doku()
    if not offen:
        return {"fertig": True, "meldung": "Doku ist auf dem Stand"}
    if ctx.probelauf:
        return {"fertig": True, "meldung": f"Probelauf: {offen} Seiten wären zu lernen"}
    hilfen.pipeline_starten("doku")
    return {"fertig": True, "meldung": f"{offen} Seiten werden gelernt"}
