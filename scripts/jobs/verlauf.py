# =============================================================================
# verlauf.py -- eine gemeinsame Obergrenze für Verläufe und Nachrichten (ADR-0179)
# -----------------------------------------------------------------------------
# Früher hatte jeder Speicher seine eigene feste Zahl (Mac-Nachrichten 200,
# Auftrags-Verlauf 200, Postfach 500). Wunsch des Nutzers (2026-12-15): EINE
# einstellbare Grenze für alles, plus Leeren-Knöpfe je Bereich.
#
# Diese Datei hält nur die Zahl: grenze() liest sie (mit Standard), grenze_setzen()
# schreibt sie, kappen() kürzt eine Liste auf die letzten `grenze()` Einträge.
# Das Leeren selbst macht jeder Speicher in seinem eigenen Modul (mac_agent,
# nachrichten), weil nur er seine Struktur kennt.
#
# Gespeichert in config/mnemo/verlauf.json (eigene Daten, kein Dritter-Inhalt).
# Genutzt von: mac_agent.py, nachrichten.py; eingestellt/gelesen über die Seite
# /mac (Job API, nur Verwalter).
# =============================================================================
from __future__ import annotations

import json
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATEI = REPO / "config" / "mnemo" / "verlauf.json"

# Standard = das bisherige Maximum, damit beim Einführen nichts ungewollt
# weggekürzt wird; der Nutzer kann die Zahl danach frei senken.
STANDARD = 500
MIN, MAX = 20, 5000

_lock = threading.Lock()


def grenze() -> int:
    """Aktuelle Obergrenze (Anzahl Einträge), begrenzt auf [MIN, MAX]."""
    try:
        n = int(json.loads(DATEI.read_text()).get("grenze", STANDARD))
    except (OSError, ValueError, TypeError):
        return STANDARD
    return max(MIN, min(MAX, n))


def grenze_setzen(n) -> int:
    """Setzt die Obergrenze (auf [MIN, MAX] begrenzt) und gibt den wirksamen Wert zurück."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise ValueError("Zahl erwartet")
    n = max(MIN, min(MAX, n))
    with _lock:
        DATEI.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATEI.with_suffix(".tmp")
        tmp.write_text(json.dumps({"grenze": n}))
        tmp.replace(DATEI)
    return n


def kappen(liste: list) -> list:
    """Nur die letzten `grenze()` Einträge behalten."""
    g = grenze()
    return liste[-g:] if len(liste) > g else liste
