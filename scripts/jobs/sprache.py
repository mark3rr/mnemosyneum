"""Language of server-generated texts: German or English per request (ADR-0136, ADR-0149).

Imported by scripts/jobs/job_api.py and the managers it calls.

How it works:
  - The UIs send the chosen language with every API request (header
    "X-Mnemo-Lang: de|en", added by services/system/mnemo-tools/dashboard/
    mnemo-i18n.js). job_api.py calls setzen() at the start of each request.
  - Texts created while handling a request use t("Deutsch", "English") --
    both languages side by side, like mnemoT() in the UIs. No translation
    files to keep in sync (AGENTS.md "Alles zweisprachig").
  - Texts that are STORED and shown later (status words of background jobs,
    e.g. "liest Flyer") cannot know the reader's language. They stay German in
    the files and are translated on the way out with gespeichert() -- a small
    table of fixed phrases.

Background threads have no request: there t() falls back to German, which is
what gets stored -- and gespeichert() translates it when it is delivered.
"""
from __future__ import annotations

import re
import threading

_lokal = threading.local()


def setzen(header_value: str | None, accept_language: str | None = None) -> str:
    """Language for the current request thread: the UI's choice, else the browser's."""
    wert = (header_value or "").strip().lower()
    if wert not in ("de", "en"):
        wert = "de" if re.match(r"^\s*de\b", accept_language or "", re.I) else ("en" if accept_language else "de")
    _lokal.sprache = wert
    return wert


def aktuell() -> str:
    return getattr(_lokal, "sprache", "de")


def t(de: str, en: str) -> str:
    """The text in the language of the current request (German outside requests)."""
    return en if aktuell() == "en" else de


# --- Stored phrases (status words written by background jobs) -------------------
# Exact phrases only; anything not listed is delivered as stored.
_GESPEICHERT_EN = {
    # Backup manager (backup_manager.py)
    "Ein OMV-Datenträger ist nicht eingebunden. Prüfe die Laufwerke in OpenMediaVault.":
        "An OMV drive is not mounted. Check the drives in OpenMediaVault.",
    # Webflyer (webflyer_manager.py)
    "neu": "new", "flyer da": "flyer uploaded", "liest Flyer": "reading the flyer",
    "schreibt Seiten": "writing the pages", "baut": "building", "passt an": "adjusting",
    "fertig": "done", "fehler": "error", "übergeben": "handed over",
    "im Testbetrieb": "in test mode", "live": "live",
    # 3D from photos (dreid_manager.py)
    "wartet": "waiting", "läuft": "running", "abgebrochen": "cancelled",
    # Chat import (job_api.py, written by the background analysis)
    "Dienst wurde während der Analyse neu gestartet -- bitte erneut hochladen.":
        "The service restarted during the analysis -- please upload again.",
    # Logo & SVG (logo_manager.py)
    "zeichnet": "drawing",
    # 3D from photos: steps written by services/ki/3d-aus-fotos/worker/
    "Fotos hochladen": "uploading photos", "Upload abgebrochen": "upload cancelled",
    "wartet auf den Dienst": "waiting for the service", "Fotos prüfen": "checking the photos",
    "Modell laden": "loading the model", "Merkmale finden": "finding features",
    "Fotos abgleichen": "matching photos", "Kamerapositionen berechnen": "computing camera positions",
    "Fotos entzerren": "undistorting photos", "Szene übernehmen": "taking over the scene",
    "Dichte Punktwolke (dauert am längsten)": "dense point cloud (takes longest)",
    "Netz bauen": "building the mesh", "Textur aus den Fotos": "texture from the photos",
    "Speichern": "saving",
    "Upload wurde unterbrochen (Verbindung abgebrochen). Bitte neu starten.":
        "The upload was interrupted (connection lost). Please start again.",
    # Night shift (scripts/nachtschicht/nachtschicht.py, bedingungen.py)
    "ausgeschaltet": "switched off", "außerhalb des Zeitfensters": "outside the time window",
    "alle Aufgaben dieser Nacht erledigt": "all tasks of this night done",
    "manueller Lauf beendet": "manual run finished",
    "Kreativstudio geprüft": "Creative studio checked",
    "Kreativstudio noch nicht fertig": "Creative studio not finished yet",
}

# Stored texts with a variable part: (pattern, English with \1 ...). Checked in order.
_MUSTER_EN = [
    (r"^(.+) \((\d+)/(\d+)\)$", None),                       # "<step> (i/n)" -> step translated, numbers kept
    (r"^pausiert: (.+)$", "paused: {0}"),                      # night shift: reason after the prefix
    (r"^Agent-Auftrag läuft \((\d+)\)$", "agent job running ({0})"),
    (r"^Wissens-Job läuft \((.+)\)$", "knowledge job running ({0})"),
    (r"^KI-Modell vom Nutzer geladen \((.+)\)$", "AI model loaded by the user ({0})"),
    (r"^Nutzer im Chat aktiv \(vor (\d+) min\)$", "user active in the chat ({0} min ago)"),
    (r"^Server ausgelastet \(Last (.+)/Kern\)$", "server busy (load {0}/core)"),
]


def gespeichert(text):
    """Translate a stored status phrase for the current reader (unknown text unchanged)."""
    if aktuell() != "en" or not isinstance(text, str):
        return text
    if text in _GESPEICHERT_EN:
        return _GESPEICHERT_EN[text]
    for muster, englisch in _MUSTER_EN:
        m = re.match(muster, text)
        if m and englisch is None:              # "<step> (i/n)"
            return f"{gespeichert(m.group(1))} ({m.group(2)}/{m.group(3)})"
        if m:
            return englisch.format(*(gespeichert(g) for g in m.groups()))
    return text


def gespeichert_felder(daten: dict, *felder: str) -> dict:
    """Copy of a dict with the given stored text fields translated for the reader."""
    if aktuell() != "en" or not isinstance(daten, dict):
        return daten
    return {**daten, **{f: gespeichert(daten[f]) for f in felder if f in daten}}
