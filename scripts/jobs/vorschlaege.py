# =============================================================================
# vorschlaege.py -- generic "propose, then confirm in the app" queue (ADR-0213)
# -----------------------------------------------------------------------------
# The shared tool list (werkzeuge.py) lets the chat, voice/terminal and `mnemo`
# all reach the same tools. Read-only tools run straight away; a tool that
# CHANGES something outside the server never runs on a request alone. It is
# queued here as a proposal, and the owner approves or rejects it in the iPhone
# app -- the same "nothing happens without a Yes on the phone" idea as the shared
# shopping list (erinnerungen.py, ADR-0173), but for any tool, with the actual
# action carried as a free-form parameter block.
#
# Why a second queue next to erinnerungen's: that one is reminder-specific
# ({liste, titel, aktion}) and the app renders it as list items. A note or an
# iMessage needs its own shape, so mixing them there would misrender. This queue
# is tool-agnostic: {werkzeug, parameter, titel, ...}.
#
# The confirmation boundary is the security line of ADR-0191: the chat/terminal
# may PROPOSE a change, but applying it needs an administrator (the app, behind
# Face ID / Touch ID). The terminal's read-only device key can never confirm --
# the confirm route in the Job API is admin-only. So a lost terminal cannot push
# a change through; at worst it leaves a proposal the owner then declines.
#
# Storage: config/mnemo/vorschlaege.json (gitignored, private -- it can hold a
#          note body or a message, i.e. the owner's own content).
# Used by: werkzeuge.py (queues here for mutating tools), job_api.py (routes
#          /v1/vorschlaege/..., and runs the stored action on a "Yes").
# =============================================================================
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo"
DATEI = ORDNER / "vorschlaege.json"

MAX_OFFEN = 100          # open proposals at once; when full, new ones are refused
MAX_VERLAUF = 200        # answered proposals kept for the app's history
MAX_TEXT = 4000          # a note body can be long; cap so the file can't grow unbounded

_lock = threading.Lock()


class VorschlagFehler(Exception):
    """A proposal could not be queued or answered (bad input, unknown id)."""

    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- storage -----------------------------------------------------------------
def _laden() -> dict:
    try:
        d = json.loads(DATEI.read_text())
    except (OSError, ValueError):
        d = {}
    d.setdefault("offen", [])      # proposals waiting for the owner's answer
    d.setdefault("verlauf", [])    # answered proposals (newest first), for the app
    return d


def _speichern(daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(DATEI)


# --- proposing ---------------------------------------------------------------
def vorschlagen(werkzeug: str, titel: str, parameter: dict | None = None,
                von: str = "") -> dict:
    """Queue a tool call for the owner to confirm. Nothing is executed here.

    werkzeug   registry name of the tool to run on "Yes" (werkzeuge.py checks it)
    titel      one human line shown in the app ("Notiz anlegen: Einkaufsliste")
    parameter  the action's arguments, carried verbatim to the tool on confirm
    von        where the proposal came from (chat/sprache/terminal/mnemo), for
               the app to show and for the audit line -- never a user identity
    """
    werkzeug = str(werkzeug or "").strip()[:60]
    titel = str(titel or "").strip()[:MAX_TEXT]
    if not werkzeug:
        raise VorschlagFehler("Werkzeug fehlt")
    if not titel:
        raise VorschlagFehler("Titel fehlt")
    eintrag = {
        "id": secrets.token_hex(6),
        "werkzeug": werkzeug,
        "titel": titel,
        "parameter": parameter if isinstance(parameter, dict) else {},
        "von": str(von)[:40],
        "zeit": time.time(),
        "status": "offen",
    }
    with _lock:
        d = _laden()
        # Refuse instead of dropping the oldest: a flood must never push out a
        # genuine proposal the owner has not seen yet.
        if len(d["offen"]) >= MAX_OFFEN:
            raise VorschlagFehler("Zu viele offene Vorschläge – bitte erst in der App beantworten", 429)
        d["offen"].append(eintrag)
        _speichern(d)
    return eintrag


def offen() -> list[dict]:
    """The proposals waiting for an answer, oldest first (as the app shows them)."""
    with _lock:
        return list(_laden()["offen"])


def hinweis() -> dict:
    """Light poll for a badge: how many wait and the newest id (for a push once)."""
    with _lock:
        off = _laden()["offen"]
    return {"offen": len(off), "neueste": off[-1]["id"] if off else None}


# --- answering ---------------------------------------------------------------
def ergebnis(vorschlag_id: str, ok: bool, grund: str = "") -> dict:
    """The app reports the owner's answer. On "Yes" the stored tool is run now;
    on "No" the proposal is simply filed in the history, nothing runs.

    The tool is executed through werkzeuge.ausfuehren_bestaetigt(), imported
    lazily to avoid an import cycle (werkzeuge.py imports this module). The run's
    result (or error) is stored on the proposal so the app can show the outcome.
    """
    vorschlag_id = str(vorschlag_id or "").strip()
    with _lock:
        d = _laden()
        eintrag = next((e for e in d["offen"] if e["id"] == vorschlag_id), None)
        if eintrag is None:
            raise VorschlagFehler("Unbekannter oder bereits beantworteter Vorschlag", 404)
        d["offen"] = [e for e in d["offen"] if e["id"] != vorschlag_id]
        eintrag["beantwortet"] = time.time()
        eintrag["grund"] = str(grund or "")[:300]
        eintrag["status"] = "ja" if ok else "nein"
        # Save the removal BEFORE running anything: this claims the proposal, so a
        # second "Yes" (double tap, retry after a timeout) gets a 404 and a
        # declined one stays declined. Without it the entry stayed open and an
        # iMessage could go out twice (found 2026-12-26). If the process dies
        # during the action it is lost, not repeated -- the safer way to fail.
        _speichern(d)

    if ok:
        # Run the real action only after the owner's confirmation. A tool error
        # is an outcome, not a crash: record it and still file the proposal.
        try:
            import werkzeuge  # lazy: werkzeuge imports this module at top level
            ausgabe = werkzeuge.ausfuehren_bestaetigt(eintrag["werkzeug"], eintrag["parameter"])
            eintrag["ergebnis"] = str(ausgabe)[:MAX_TEXT]
        except Exception as exc:  # noqa: BLE001 -- surface the failure to the app
            eintrag["status"] = "fehler"
            eintrag["ergebnis"] = f"Fehler: {exc}"[:MAX_TEXT]

    with _lock:
        d = _laden()
        d["verlauf"] = ([eintrag] + d["verlauf"])[:MAX_VERLAUF]
        _speichern(d)
    return {"id": eintrag["id"], "status": eintrag["status"],
            "ergebnis": eintrag.get("ergebnis", "")}


def verlauf(anzahl: int = 50) -> list[dict]:
    """Recently answered proposals (newest first), for the app's history view."""
    with _lock:
        return list(_laden()["verlauf"])[: max(1, min(int(anzahl or 50), MAX_VERLAUF))]
