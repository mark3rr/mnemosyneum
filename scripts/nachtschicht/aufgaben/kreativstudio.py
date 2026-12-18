"""Prepare new, settled videos in the dedicated studio inbox (ADR-0183)."""
from pathlib import Path
import sys

AUFGABE = {
    "titel": "Kreativstudio",
    "beschreibung": "Eigene Videos in Archive/Kreativstudio für Titelbilder, Schnitt und Hochformat vorbereiten.",
    "titel_en": "Creative studio",
    "beschreibung_en": "Prepare thumbnails, cut suggestions and vertical clips for your own videos in Archive/Kreativstudio.",
    "aktiv": True, "budget_minuten": 60,
    "einstellungen": {}, "felder": {}, "felder_en": {},
}


def ausfuehren(ctx):
    ctx.pruefen()
    if not ctx.probelauf:
        jobs = str(Path(__file__).resolve().parents[2] / "jobs")
        if jobs not in sys.path:
            sys.path.insert(0, jobs)
        import studio_manager
        try:
            if not studio_manager.night(ctx.pruefen):
                return {"fertig": False, "meldung": "Kreativstudio noch nicht fertig"}
        except OSError:
            return {"fertig": False, "meldung": "Kreativstudio noch nicht fertig"}
    return {"fertig": True, "meldung": "Kreativstudio geprüft"}
