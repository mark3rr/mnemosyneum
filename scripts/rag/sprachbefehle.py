"""Eigene Sprachbefehle: per Sprache/Text ein hinterlegtes Kommando auslösen.

Wozu: Neben Wissensfragen ("Wer war …?") und Hausbefehlen ("Schalte das Licht
ein") soll ein Satz wie "Drucke den Einkaufszettel" ein eigenes Kommando auf
dem Server starten. Die Möglichkeit gehört zum Paket, die konkreten Befehle
nicht: Sie hängen an eigenen Geräten und Projekten und stehen deshalb in einer
privaten Datei.

Wo es greift: in der Ask API (scripts/rag/api_server.py), also auf jedem Weg,
der dort ankommt -- Sprach-Satellit ("Nemo"), Home-Assistant-Assist, iPhone-
und Watch-App. Die Alexa-Brücke (alexa/bruecke/alexa_bruecke.py) liest
dieselbe Datei mit eigener, gleich aufgebauter Logik.

Konfiguration: config/mnemo/zugaenge/sprachbefehle.json (nur root, nicht in Git
und nicht im Installationspaket). Eine Liste von Einträgen:

    [{"stichwoerter": ["druck", "einkauf"],          # alle müssen vorkommen
      "befehl": ["python3", "scripts/mein-skript.py"],  # ohne Shell, feste Argumente
      "antwort": "Ich drucke den Einkaufszettel.",   # wird vorgelesen
      "timeout_s": 30}]                              # optional

Sicherheit: Ausgeführt wird ausschließlich, was der Betreiber in dieser Datei
hinterlegt hat -- als feste Argumentliste ohne Shell. Aus dem gesprochenen
Satz gelangt nichts in das Kommando; er entscheidet nur, WELCHER Eintrag
läuft. Fehler landen im Journal, nie als technische Ansage im Raum.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATEI = REPO / "config" / "mnemo" / "zugaenge" / "sprachbefehle.json"
STANDARD_TIMEOUT_S = 30


def laden() -> list[dict]:
    """Einträge frisch lesen (Änderungen greifen ohne Neustart). Fehlt die
    Datei oder ist sie unlesbar, gibt es schlicht keine eigenen Befehle."""
    try:
        daten = json.loads(DATEI.read_text())
    except (OSError, ValueError):
        return []
    return [b for b in daten if isinstance(b, dict)] if isinstance(daten, list) else []


def passender_befehl(frage: str) -> dict | None:
    """Erster Eintrag, dessen Stichwörter alle (als Teilwort) im Satz vorkommen.
    Teilwort, damit "druck" auch "drucke", "ausdrucken" und "Druck" trifft."""
    text = (frage or "").lower()
    for b in laden():
        woerter = [str(w).lower() for w in b.get("stichwoerter", []) if str(w).strip()]
        befehl = b.get("befehl")
        if woerter and isinstance(befehl, list) and befehl and all(w in text for w in woerter):
            return b
    return None


def _ausfuehren(b: dict) -> None:
    """Kommando starten und Ergebnis nur protokollieren."""
    try:
        r = subprocess.run([str(x) for x in b["befehl"]], cwd=str(REPO), capture_output=True,
                           text=True, timeout=b.get("timeout_s", STANDARD_TIMEOUT_S))
        if r.returncode != 0:
            sys.stderr.write(f"[sprachbefehl] Kommando endete mit {r.returncode}: "
                             f"{(r.stderr or r.stdout or '').strip()[-200:]}\n")
    except Exception as exc:  # noqa: BLE001 -- ein Befehl darf den Dienst nie stören
        sys.stderr.write(f"[sprachbefehl] fehlgeschlagen: {type(exc).__name__}\n")


def antwort_fuer(frage: str) -> str | None:
    """Passt ein eigener Befehl? Dann im Hintergrund starten und die
    hinterlegte Antwort zurückgeben; sonst None (normaler Weg geht weiter).
    Hintergrund, damit die Sprachantwort sofort kommt und nicht auf einen
    Drucker oder ein langsames Gerät wartet."""
    b = passender_befehl(frage)
    if b is None:
        return None
    threading.Thread(target=_ausfuehren, args=(b,), daemon=True).start()
    return str(b.get("antwort") or "Erledigt.")
