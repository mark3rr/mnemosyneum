"""Night shift -- task registry (ADR-0107).

Every task is its own module in this folder with
  AUFGABE = {"titel", "beschreibung", "aktiv", "wochentage", "budget_minuten",
             "einstellungen": {feld: standardwert, ...},
             "felder": {feld: "label for the page /nachtschicht"}}
  def ausfuehren(ctx) -> dict   # {"fertig": bool, "meldung": str}
Rules for tasks: idempotent (an abort at any time must not break
anything, the next run continues), call ctx.pruefen() regularly
(raises Abbruch on user activity, end of window, budget, stop), no content
in messages that go to the dashboard.

New task = new file + entry in REIHENFOLGE (only determines the
default order; your own is in config/mnemo/nachtschicht.json).
"""
from __future__ import annotations

import importlib

# Default order: first customer orders (commitment to third parties), then
# our own inbox, then the long cleanup jobs, finally the reports.
# Security check before the weekly report: its embeddings load bge-m3, which
# the night shift then sees as a "foreign" model for a few minutes.
REIHENFOLGE = ["dienst_auftraege", "transkription_eingang", "wissen_aufwerten", "rag_pruefung",
               "wissenskarte", "sicherheitscheck", "wochenbericht"]



def _laden() -> dict:
    """Load the available tasks. Missing modules are skipped: the
    test service task (dienst_auftraege) only belongs to our own system and
    is missing in the installation package -- the night shift should still run there."""
    registry = {}
    for name in REIHENFOLGE:
        try:
            registry[name] = importlib.import_module(f"aufgaben.{name}")
        except ModuleNotFoundError as fehler:
            if fehler.name != f"aufgaben.{name}":
                raise                              # a real import error in the module itself
    return registry


REGISTRY = _laden()
