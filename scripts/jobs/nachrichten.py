# =============================================================================
# nachrichten.py -- the message module: addressed mailboxes for the devices,
# the language models and the server session (ADR-0173)
# -----------------------------------------------------------------------------
# Every endpoint has a mailbox: "mac", "iphone", "watch" (the apps),
# "sprachmodell" and "coder" (the models), "claude" (the server session).
# Messages are stored in config/mnemo/nachrichten/postfach.json (0600, not in git).
#
# Access sessions: a client opens a session after unlocking the app (Face ID /
# Touch ID on the device, checked there); the server only sees the session token.
# A session ends after SITZUNG_LEERLAUF seconds without activity (30 minutes).
#
# Actions: messages never trigger actions by themselves. Only the fixed list
# AUFTRAEGE_OHNE_RUECKFRAGE may be started from a message; everything else needs
# an explicit confirmation by the owner in the app (see docs/architecture/NACHRICHTEN.md).
#
# Used by: job_api.py (routes /v1/nachrichten/...), the apps (Nachrichten view).
# =============================================================================
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "nachrichten"
POSTFACH = ORDNER / "postfach.json"
MAX_NACHRICHTEN = 500            # history kept per mailbox set
MAX_TEXT = 4000                  # characters per message
SITZUNG_LEERLAUF = 30 * 60       # seconds without activity -> the session ends

# Mailboxes (address -> label shown in the apps)
ADRESSEN = {
    "claude": "Diese Sitzung (Claude)",
    "sprachmodell": "Chat-Modell",
    "coder": "Coding-Modell",
    "mac": "Mac",
    "iphone": "iPhone",
    "watch": "Uhr",
}
# Jobs a message may start without asking the owner (see the Mac app's job list).
AUFTRAEGE_OHNE_RUECKFRAGE = {"icloud_sync", "fotos_sync"}

_lock = threading.Lock()
_sitzungen: dict[str, float] = {}     # token -> last activity (monotonic-like time.time())


class NachrichtenFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


def _laden() -> dict:
    try:
        return json.loads(POSTFACH.read_text())
    except (OSError, ValueError):
        return {"nachrichten": []}


def _speichern(daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = POSTFACH.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(POSTFACH)


# --- Sessions -------------------------------------------------------------------
def sitzung_oeffnen() -> dict:
    """A new session token; the app keeps it and sends it with each request."""
    token = secrets.token_urlsafe(32)
    with _lock:
        _sitzungen[token] = time.time()
    return {"token": token, "leerlauf_sekunden": SITZUNG_LEERLAUF}


def sitzung_pruefen(token: str) -> bool:
    """True and refreshes the activity while the session is alive; expired sessions are removed."""
    with _lock:
        zuletzt = _sitzungen.get(token)
        if zuletzt is None:
            return False
        if time.time() - zuletzt > SITZUNG_LEERLAUF:
            del _sitzungen[token]
            return False
        _sitzungen[token] = time.time()
        return True


def sitzung_beenden(token: str) -> None:
    with _lock:
        _sitzungen.pop(token, None)


# --- Mailboxes --------------------------------------------------------------------
def senden(von: str, an: str, text: str, antwort_auf: str = "") -> dict:
    """Stores one message. Nothing is executed here; see AUFTRAEGE_OHNE_RUECKFRAGE."""
    if an not in ADRESSEN or von not in ADRESSEN:
        raise NachrichtenFehler("unbekannte Adresse", 400)
    text = str(text or "").strip()[:MAX_TEXT]
    if not text:
        raise NachrichtenFehler("leere Nachricht", 400)
    eintrag = {"id": secrets.token_hex(6), "von": von, "an": an, "text": text,
               "zeit": time.time(), "antwort_auf": antwort_auf, "gelesen": False}
    with _lock:
        daten = _laden()
        daten["nachrichten"].append(eintrag)
        daten["nachrichten"] = daten["nachrichten"][-MAX_NACHRICHTEN:]
        _speichern(daten)
    return eintrag


def postfach(adresse: str, nur_neu: bool = False) -> list[dict]:
    """Messages to or from one address, oldest first."""
    if adresse not in ADRESSEN:
        raise NachrichtenFehler("unbekannte Adresse", 404)
    with _lock:
        daten = _laden()
        liste = [n for n in daten["nachrichten"] if n["an"] == adresse or n["von"] == adresse]
        if nur_neu:
            liste = [n for n in liste if n["an"] == adresse and not n["gelesen"]]
            ids = {n["id"] for n in liste}
            for n in daten["nachrichten"]:
                if n["id"] in ids:
                    n["gelesen"] = True
            _speichern(daten)
    return liste


def adressen() -> dict:
    return dict(ADRESSEN)
