# =============================================================================
# erinnerungen.py -- shared reminder lists via the iPhone app (ADR-0173)
# -----------------------------------------------------------------------------
# Lists that iCloud shares do not reach Home Assistant (CalDAV). The iPhone app
# reads the lists the owner selects (EventKit) and sends a snapshot here; the
# server keeps the last snapshot per list and a queue of proposed changes.
# A change is never applied on the server: the app asks the owner for each
# queued change and writes it to the shared list only after a "Ja" on the phone.
#
# Storage: config/mnemo/erinnerungen/listen.json (gitignored, private).
# Access: the message module's session token (nachrichten.sitzung_pruefen),
# so the app uses the same Face ID / Touch ID unlock as the messages.
# Used by: job_api.py (routes /v1/erinnerungen/...), the iPhone app, the Open WebUI tool.
# =============================================================================
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "erinnerungen"
DATEI = ORDNER / "listen.json"
MAX_EINTRAEGE = 300
MAX_TEXT = 300

# ADR-0178: per-list routing. Lists in "mac_listen" are managed by the Mac agent
# (EventKit, autonomous -- it applies changes without a "Ja"); every other list
# stays with the iPhone bridge (ADR-0173, confirmed with Ja/Nein). So no reminder
# is ever handled by both paths -> no double writes, no conflicts.
MAC_LISTEN_STANDARD = ["KI-Aufgaben"]

_lock = threading.Lock()


class ErinnerungFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


def _laden() -> dict:
    try:
        return json.loads(DATEI.read_text())
    except (OSError, ValueError):
        return {"listen": {}, "schreiben": []}


def _speichern(daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(DATEI)


def _snapshot_rows(entries: list[dict]) -> list[dict]:
    """ADR-0178. Older Macs send the entire EventKit history in arbitrary order.

    Bound the working set, preserve duplicates and source order within each
    group, and never let completed history displace an open reminder.
    """
    pending, history = [], []
    for entry in entries:
        done = bool(entry.get("erledigt"))
        if done and len(history) == MAX_EINTRAEGE:
            continue
        row = {"titel": str(entry.get("titel", ""))[:MAX_TEXT], "erledigt": done}
        if done:
            history.append(row)
        else:
            pending.append(row)
            if len(pending) == MAX_EINTRAEGE:
                break
    return pending + history[:MAX_EINTRAEGE - len(pending)]


def snapshot(name: str, eintraege: list[dict]) -> dict:
    """Replace one server snapshot. This does not change the source list."""
    name = str(name or "").strip()[:80]
    if not name:
        raise ErinnerungFehler("Listenname fehlt")
    saubere = _snapshot_rows(eintraege or [])
    with _lock:
        daten = _laden()
        daten["listen"][name] = {"stand": time.time(), "eintraege": saubere}
        _speichern(daten)
    return {"liste": name, "anzahl": len(saubere)}


def listen() -> dict:
    with _lock:
        return _laden()["listen"]


def vorschlagen(liste: str, titel: str, aktion: str = "hinzufuegen") -> dict:
    """Queues a change. Nothing is written to the shared list here."""
    if aktion not in ("hinzufuegen", "abhaken"):
        raise ErinnerungFehler("Aktion unbekannt")
    titel = str(titel or "").strip()[:MAX_TEXT]
    if not titel:
        raise ErinnerungFehler("Titel fehlt")
    eintrag = {"id": secrets.token_hex(6), "liste": str(liste)[:80], "titel": titel,
               "aktion": aktion, "zeit": time.time(), "status": "offen"}
    with _lock:
        daten = _laden()
        daten["schreiben"].append(eintrag)
        daten["schreiben"] = daten["schreiben"][-200:]
        _speichern(daten)
    # The push "proposal waits" is sent by push_notify's watcher in the Job API, not here:
    # this function also runs inside the Open WebUI container (chat tool), where the push
    # subscriptions are not readable -- a direct push silently failed there (2026-12-12).
    return eintrag


def mac_konfig() -> dict:
    """Which lists the Mac agent manages, whether that path is switched on, and
    the reminder lists the Mac has reported as available (so the page can show
    them as checkboxes instead of a free-text field). Default off (opt-in)."""
    with _lock:
        d = _laden()
        return {"aktiv": bool(d.get("mac_aktiv", False)),
                "listen": list(d.get("mac_listen", MAC_LISTEN_STANDARD)),
                "verfuegbar": list(d.get("mac_verfuegbar", []))}


def verfuegbare_setzen(liste) -> None:
    """The Mac reports the names of its reminder lists (EventKit), so the page can
    offer them as one-click checkboxes. Read access only -- no list is synced
    until the owner picks it (mac_listen)."""
    sauber = []
    for n in (liste or [])[:100]:
        n = str(n or "").strip()[:80]
        if n and n not in sauber:
            sauber.append(n)
    with _lock:
        d = _laden()
        d["mac_verfuegbar"] = sauber
        _speichern(d)


def mac_konfig_setzen(aktiv: bool, listen) -> dict:
    """Administrator sets the Mac-managed lists (per-list routing) and the switch.
    An empty list is allowed: with the switch on but no list picked, the Mac only
    reports its available lists (so they show as checkboxes) and syncs nothing yet."""
    sauber = []
    for n in (listen or [])[:20]:
        n = str(n or "").strip()[:80]
        if n and n not in sauber:
            sauber.append(n)
    with _lock:
        d = _laden()
        d["mac_aktiv"] = bool(aktiv)
        d["mac_listen"] = sauber
        _speichern(d)
    return {"aktiv": bool(aktiv), "listen": sauber}


def mac_mitnehmen(namen) -> list[str]:
    """Lists somebody chose elsewhere (the morning briefing) are synced from now on as well. Before, the
    page offered every list the Mac knows, the briefing never got them and said "nothing open"
    (2026-12-29). Only lists the Mac has reported, and only if that path is switched on."""
    with _lock:
        d = _laden()
        bisher = list(d.get("mac_listen", MAC_LISTEN_STANDARD))
        neu = [n for n in dict.fromkeys(namen or []) if n in d.get("mac_verfuegbar", []) and n not in bisher] if d.get("mac_aktiv") else []
        if neu:
            d["mac_listen"] = bisher + neu
            _speichern(d)
    return neu


def offene_aenderungen(ziel: str = "alle") -> list[dict]:
    """Open proposals. ziel routes them: "mac" = only Mac-managed lists (the Mac
    applies them autonomously), "iphone" = every other list (the iPhone asks the
    owner), "alle" = unfiltered."""
    with _lock:
        d = _laden()
        maclisten = set(d.get("mac_listen", MAC_LISTEN_STANDARD))
        offen = [e for e in d["schreiben"] if e["status"] == "offen"]
    if ziel == "mac":
        return [e for e in offen if e.get("liste") in maclisten]
    if ziel == "iphone":
        return [e for e in offen if e.get("liste") not in maclisten]
    return offen


def vorschlag_loeschen(eintrag_id: str) -> dict:
    """ADR-0180: einen einzelnen Änderungsvorschlag löschen (Wischen in der App)."""
    with _lock:
        daten = _laden()
        behalten = [e for e in daten.get("schreiben", []) if e.get("id") != eintrag_id]
        entfernt = len(daten.get("schreiben", [])) - len(behalten)
        if entfernt:
            daten["schreiben"] = behalten
            _speichern(daten)
    if not entfernt:
        raise ErinnerungFehler("Vorschlag nicht gefunden", 404)
    return {"entfernt": entfernt}


def ergebnis(eintrag_id: str, ok: bool, grund: str = "") -> dict:
    """The app reports what happened after the owner's answer. ok=false is "declined" or
    "failed"; grund (optional) says which, e.g. "abgelehnt" or "schreiben fehlgeschlagen"."""
    with _lock:
        daten = _laden()
        for e in daten["schreiben"]:
            if e["id"] == eintrag_id:
                e["status"] = "erledigt" if ok else "abgelehnt"
                e["grund"] = str(grund or "")[:200]
                _speichern(daten)
                return e
    raise ErinnerungFehler("unbekannte Änderung", 404)
