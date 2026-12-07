"""Mac agent ("Nemo für den Mac"): server side of the macOS app (ADR-0172).

Imported by scripts/jobs/job_api.py (routes /v1/mac..., page /mac, tile "Mac-Agent").

Why a Mac agent: with Advanced Data Protection for iCloud (ADR-0095) no server can
read iCloud data -- only the owner's own Apple devices hold the keys. The Mac can,
so it becomes the hands of the Mnemosyneum on the Apple side. The thinking stays
on the server (Nemo, local model); the Mac only runs tools from a fixed list.

How the two talk (the Mac never opens a port):
  POST /v1/mac/melden    the app, every ~30 s: version, tools, state ->
                         answer: queued jobs for it (and marks them "laeuft")
  POST /v1/mac/ergebnis/<id>  the app: {ok, ausgabe} for one job
  GET  /v1/mac           admins: online state, tools, recent jobs (page /mac)
  POST /v1/mac/auftrag   admins (later Nemo): {werkzeug, parameter} -> queued
  POST /v1/mac/schluessel  admins: new key with scope "mac" (shown once)
Only tools in WERKZEUGE are accepted here; the app checks its own list again.

State: config/mnemo/mac-agent/zustand.json (own data, no third-party data). Job
output is stored shortened (MAX_AUSGABE) -- file names from iCloud Drive may be
private, so the page shows it only to administrators and nothing goes into logs.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

from sprache import t  # ADR-0149: messages German/English

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "mac-agent"
ZUSTAND = ORDNER / "zustand.json"
CLIENT_ID = "mac-agent"            # one Mac for now; a new key replaces the old one
ONLINE_SEKUNDEN = 120              # no report for this long -> shown as offline (app reports every ~30 s)
AUFTRAG_TIMEOUT = 6 * 3600         # a job "laeuft" longer than this is shown as lost (Mac asleep, app quit)
MAX_AUFTRAEGE = 200                # history kept on the page
MAX_AUSGABE = 20_000               # characters of a tool's output that are stored

# The tools the server may ask for. "aendert": the tool changes something on the
# Mac or in the owner's data -- such jobs need an administrator (later: approval
# when Nemo asks for them).
WERKZEUGE = {
    "icloud_sync": {"titel": "iCloud Drive abgleichen", "titel_en": "Sync iCloud Drive", "aendert": False},
    "status": {"titel": "Zustand melden", "titel_en": "Report state", "aendert": False},
}

_lock = threading.Lock()


class MacFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- State file --------------------------------------------------------------
def _laden() -> dict:
    try:
        return json.loads(ZUSTAND.read_text())
    except (OSError, ValueError):
        return {"mac": {}, "auftraege": []}


def _speichern(daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = ZUSTAND.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(ZUSTAND)


def _verloren_markieren(daten: dict) -> None:
    """Jobs the Mac took but never answered (asleep, app quit) are marked lost."""
    jetzt = time.time()
    for a in daten["auftraege"]:
        if a["status"] == "laeuft" and jetzt - a.get("abgeholt", jetzt) > AUFTRAG_TIMEOUT:
            a.update(status="verloren", fertig=jetzt)


# --- For the Mac app -----------------------------------------------------------
def melden(bericht: dict) -> dict:
    """Heartbeat of the app; returns the queued jobs, now marked as running."""
    werkzeuge = [w for w in (bericht.get("werkzeuge") or []) if isinstance(w, str)][:50]
    with _lock:
        daten = _laden()
        daten["mac"] = {
            "zuletzt": time.time(),
            "version": str(bericht.get("version") or "")[:40],
            "rechner": str(bericht.get("rechner") or "")[:60],
            "werkzeuge": werkzeuge,
            # Free-form state of the app (last sync, counts) -- only small values
            "zustand": {str(k)[:40]: str(v)[:200] for k, v in (bericht.get("zustand") or {}).items()}
                       if isinstance(bericht.get("zustand"), dict) else {},
        }
        _verloren_markieren(daten)
        offen = [a for a in daten["auftraege"] if a["status"] == "wartet" and a["werkzeug"] in werkzeuge]
        for a in offen:
            a.update(status="laeuft", abgeholt=time.time())
        _speichern(daten)
    return {"auftraege": [{"id": a["id"], "werkzeug": a["werkzeug"], "parameter": a.get("parameter") or {}}
                          for a in offen],
            "intervall": 30}


def ergebnis(auftrag_id: str, ok: bool, ausgabe: str) -> dict:
    with _lock:
        daten = _laden()
        a = next((x for x in daten["auftraege"] if x["id"] == auftrag_id), None)
        if not a:
            raise MacFehler(t("Unbekannter Auftrag", "unknown job"), 404)
        a.update(status="fertig" if ok else "fehler", fertig=time.time(), ausgabe=str(ausgabe or "")[:MAX_AUSGABE])
        _speichern(daten)
    return {"id": auftrag_id, "status": a["status"]}


# --- For administrators (page /mac, later Nemo) ------------------------------------
def auftrag(werkzeug: str, parameter: dict | None = None, von: str = "") -> dict:
    if werkzeug not in WERKZEUGE:
        raise MacFehler(t(f"Unbekanntes Werkzeug: {werkzeug}", f"unknown tool: {werkzeug}"))
    eintrag = {"id": secrets.token_hex(6), "werkzeug": werkzeug,
               "parameter": parameter if isinstance(parameter, dict) else {},
               "status": "wartet", "angelegt": time.time(), "von": str(von)[:40]}
    with _lock:
        daten = _laden()
        daten["auftraege"] = (daten["auftraege"] + [eintrag])[-MAX_AUFTRAEGE:]
        _speichern(daten)
    return eintrag


def uebersicht() -> dict:
    with _lock:
        daten = _laden()
        _verloren_markieren(daten)
    mac = daten.get("mac") or {}
    return {"online": time.time() - mac.get("zuletzt", 0) < ONLINE_SEKUNDEN, "mac": mac,
            "werkzeuge": WERKZEUGE, "auftraege": list(reversed(daten["auftraege"][-30:]))}


def schluessel_neu(anlegen, entfernen) -> dict:
    """New key with scope "mac" for the app, replacing the old one.
    anlegen/entfernen are job_api._add_user/_remove_user (the key file lives there)."""
    entfernen(CLIENT_ID)
    eintrag = anlegen(CLIENT_ID, "Mac-Agent", ["mac"])
    return {"schluessel": eintrag["key"], "id": CLIENT_ID}
