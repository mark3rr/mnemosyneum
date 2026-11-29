"""Nachtschicht -- Aufgaben-Registry (ADR-0107).

Jede Aufgabe ist ein eigenes Modul in diesem Ordner mit
  AUFGABE = {"titel", "beschreibung", "aktiv", "wochentage", "budget_minuten",
             "einstellungen": {feld: standardwert, ...},
             "felder": {feld: "Beschriftung für die Seite /nachtschicht"}}
  def ausfuehren(ctx) -> dict   # {"fertig": bool, "meldung": str}
Regeln für Aufgaben: idempotent (ein Abbruch zu jeder Zeit darf nichts
kaputtmachen, der nächste Lauf macht weiter), regelmäßig ctx.pruefen() aufrufen
(wirft Abbruch bei Nutzeraktivität, Fensterende, Budget, Stopp), keine Inhalte
in Meldungen, die ins Dashboard gehen.

Neue Aufgabe = neue Datei + Eintrag in REIHENFOLGE (bestimmt nur die
Standard-Reihenfolge; die eigene steht in config/mnemo/nachtschicht.json).
"""
from __future__ import annotations

import importlib

# Standard-Reihenfolge: zuerst Kundenaufträge (Zusage an Dritte), dann die
# eigenen Eingänge, dann die langen Aufräumarbeiten, zuletzt die Berichte.
# Sicherheitscheck vor dem Wochenbericht: seine Einbettungen laden bge-m3, das
# die Nachtschicht danach einige Minuten als "fremdes" Modell sieht.
REIHENFOLGE = ["dienst_auftraege", "transkription_eingang", "wissen_aufwerten", "rag_pruefung",
               "wissenskarte", "sicherheitscheck", "wochenbericht"]



def _laden() -> dict:
    """Vorhandene Aufgaben laden. Fehlende Module werden übersprungen: die
    Testdienst-Aufgabe (dienst_auftraege) gehört nur zum eigenen System und
    fehlt im Installationspaket -- dort soll die Nachtschicht trotzdem laufen."""
    registry = {}
    for name in REIHENFOLGE:
        try:
            registry[name] = importlib.import_module(f"aufgaben.{name}")
        except ModuleNotFoundError as fehler:
            if fehler.name != f"aufgaben.{name}":
                raise                              # echter Importfehler im Modul selbst
    return registry


REGISTRY = _laden()
