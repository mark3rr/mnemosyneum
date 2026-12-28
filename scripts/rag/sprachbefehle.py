"""Custom voice commands: trigger a stored command by voice/text.

What for: besides knowledge questions ("Wer war …?") and house commands ("Schalte das Licht
ein"), a sentence like "Drucke den Einkaufszettel" should start a custom command on
the server. The capability belongs in the package, the concrete commands
don't: they depend on your own devices and projects and therefore live in a
private file.

Where it applies: in the Ask API (scripts/rag/api_server.py), i.e. on every path
that arrives there -- voice satellite ("Nemo"), Home Assistant Assist, iPhone
and Watch app. The Alexa bridge (alexa/bruecke/alexa_bruecke.py) reads
the same file with its own, identically structured logic.

Configuration: config/mnemo/zugaenge/sprachbefehle.json (root only, not in Git
and not in the installation package). A list of entries:

    [{"stichwoerter": ["druck", "einkauf"],          # all must occur
      "befehl": ["python3", "scripts/mein-skript.py"],  # without shell, fixed arguments
      "antwort": "Ich drucke den Einkaufszettel.",   # is read out
      "ausgabe_sprechen": true,                      # optional: wait and say what the command prints
      "timeout_s": 30}]                              # optional

Security: only what the operator stored in this file is executed
-- as a fixed argument list without shell. Nothing from the spoken
sentence gets into the command; it only decides WHICH entry
runs. Errors land in the journal, never as a technical announcement in the room.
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
    """Read entries fresh (changes apply without restart). If the
    file is missing or unreadable, there are simply no custom commands."""
    try:
        daten = json.loads(DATEI.read_text())
    except (OSError, ValueError):
        return []
    return [b for b in daten if isinstance(b, dict)] if isinstance(daten, list) else []


def passender_befehl(frage: str) -> dict | None:
    """First entry whose keywords all occur (as partial words) in the sentence.
    Partial word, so "druck" also matches "drucke", "ausdrucken" and "Druck"."""
    text = (frage or "").lower()
    for b in laden():
        woerter = [str(w).lower() for w in b.get("stichwoerter", []) if str(w).strip()]
        befehl = b.get("befehl")
        if woerter and isinstance(befehl, list) and befehl and all(w in text for w in woerter):
            return b
    return None


def _ausfuehren(b: dict) -> None:
    """Start the command and only log the result."""
    try:
        r = subprocess.run([str(x) for x in b["befehl"]], cwd=str(REPO), capture_output=True,
                           text=True, timeout=b.get("timeout_s", STANDARD_TIMEOUT_S))
        if r.returncode != 0:
            sys.stderr.write(f"[sprachbefehl] Kommando endete mit {r.returncode}: "
                             f"{(r.stderr or r.stdout or '').strip()[-200:]}\n")
    except Exception as exc:  # noqa: BLE001 -- a command must never disturb the service
        sys.stderr.write(f"[sprachbefehl] fehlgeschlagen: {type(exc).__name__}\n")


def _gesprochen(b: dict) -> str:
    """Wait for the command and say its last line: "9 Sachen gedruckt" or "Der Drucker antwortet
    nicht" is worth a second of patience, a promise without a result is not."""
    try:
        r = subprocess.run([str(x) for x in b["befehl"]], cwd=str(REPO), capture_output=True, text=True, timeout=min(b.get("timeout_s", 20), 40))
        zeilen = [z.strip() for z in r.stdout.splitlines() if z.strip()]
        if r.returncode == 0 and zeilen:
            return zeilen[-1][:300]
        sys.stderr.write(f"[sprachbefehl] Kommando endete mit {r.returncode}\n")
    except Exception as exc:  # noqa: BLE001 -- a command must never disturb the service
        sys.stderr.write(f"[sprachbefehl] fehlgeschlagen: {type(exc).__name__}\n")
    return "Das hat gerade nicht geklappt."


def antwort_fuer(frage: str) -> str | None:
    """Does a custom command match? Then start it in the background and return the
    stored answer; otherwise None (the normal path continues).
    Background, so the voice answer comes immediately and doesn't wait for a
    printer or a slow device."""
    b = passender_befehl(frage)
    if b is None:
        return None
    if b.get("ausgabe_sprechen"):
        return _gesprochen(b)
    threading.Thread(target=_ausfuehren, args=(b,), daemon=True).start()
    return str(b.get("antwort") or "Erledigt.")
