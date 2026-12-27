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
import urllib.request
from pathlib import Path

import verlauf  # ADR-0179: shared, configurable limit for histories/messages

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "nachrichten"
POSTFACH = ORDNER / "postfach.json"
# Anzahl der behaltenen Nachrichten: jetzt die gemeinsame, einstellbare Grenze
# (verlauf.grenze(), ADR-0179) statt einer festen Zahl.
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
# Models answer by themselves: a message to "sprachmodell" goes to the Ask API (with the
# knowledge search), a message to "coder" to the coding router (model "coder-auto",
# picks the fast or the large coding model). The reply lands in the same conversation.
ASK_URL = "http://127.0.0.1:5060/v1/ask"
CODER_URL = "http://127.0.0.1:11438/api/chat"
ASK_SCHLUESSEL_CLIENT = "mac-app-chat"         # Ask API client (config/mnemo/api-clients.json), no private knowledge
MODELL_ADRESSEN = {"sprachmodell", "coder"}
# Devices that are told about a new message. The phone gets a web push (home-screen web app,
# push_notify.py) which the watch mirrors; the Mac app and the native iPhone app ask
# hinweis() on their own and show a local notification.
GERAETE_ADRESSEN = {"mac", "iphone", "watch"}
PUSH_ADRESSEN = {"iphone", "watch"}
VERLAUF_NACHRICHTEN = 8                        # earlier messages the coding model sees
MODELL_TIMEOUT = 600

# Jobs a message may start without asking the owner (see the Mac app's job list).
AUFTRAEGE_OHNE_RUECKFRAGE = {"icloud_sync", "fotos_sync"}

_lock = threading.Lock()
_sitzungen: dict[str, dict] = {}      # token -> {"zuletzt": time, "adresse": the sender this session may write as}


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
def sitzung_oeffnen(adresse: str) -> dict:
    """A new session token bound to one sender address (the device that unlocked it).
    The address "claude" is never handed to a device: it belongs to the server session."""
    if adresse not in ADRESSEN or adresse == "claude":
        raise NachrichtenFehler("Diese Adresse kann keine Sitzung binden", 400)
    token = secrets.token_urlsafe(32)
    with _lock:
        _sitzungen[token] = {"zuletzt": time.time(), "adresse": adresse}
    return {"token": token, "adresse": adresse, "leerlauf_sekunden": SITZUNG_LEERLAUF}


def sitzung_pruefen(token: str) -> str | None:
    """The bound address while the session is alive (activity refreshed); None when it is
    unknown or has been idle longer than SITZUNG_LEERLAUF (then it is removed)."""
    with _lock:
        eintrag = _sitzungen.get(token)
        if eintrag is None:
            return None
        if time.time() - eintrag["zuletzt"] > SITZUNG_LEERLAUF:
            del _sitzungen[token]
            return None
        eintrag["zuletzt"] = time.time()
        return eintrag["adresse"]


def sitzung_beenden(token: str) -> None:
    with _lock:
        _sitzungen.pop(token, None)


# --- Mailboxes --------------------------------------------------------------------
def senden(von: str, an: str, text: str, antwort_auf: str = "", gebunden: str = "") -> dict:
    """Stores one message. Nothing is executed here; see AUFTRAEGE_OHNE_RUECKFRAGE.
    gebunden: the address the session was opened for; the sender must be that address."""
    if an not in ADRESSEN or von not in ADRESSEN:
        raise NachrichtenFehler("unbekannte Adresse", 400)
    if gebunden and von != gebunden:
        raise NachrichtenFehler("Die Sitzung gehört zu einer anderen Adresse", 403)
    text = str(text or "").strip()[:MAX_TEXT]
    if not text:
        raise NachrichtenFehler("leere Nachricht", 400)
    eintrag = {"id": secrets.token_hex(6), "von": von, "an": an, "text": text,
               "zeit": time.time(), "antwort_auf": antwort_auf, "gelesen": False}
    _ablegen(eintrag)
    if an in MODELL_ADRESSEN and von not in MODELL_ADRESSEN:
        # Answer in the background: the sender gets its 201 at once, the reply follows in the mailbox.
        threading.Thread(target=_modell_antworten, args=(eintrag,), daemon=True).start()
    return eintrag


def _ablegen(eintrag: dict) -> None:
    with _lock:
        daten = _laden()
        daten["nachrichten"].append(eintrag)
        daten["nachrichten"] = verlauf.kappen(daten["nachrichten"])
        _speichern(daten)
    if eintrag["an"] in PUSH_ADRESSEN:
        # In the background: the push service may take seconds, the sender should not wait.
        threading.Thread(target=_push, args=(eintrag,), daemon=True).start()


def _push(eintrag: dict) -> None:
    """Web push "new message from X". Only the sender's name -- the text stays behind
    Face ID, it would otherwise show on the lock screen. Never breaks storing the message."""
    try:
        import mitteilungen
        mitteilungen.senden("nachrichten", "Neue Nachricht", f"von {ADRESSEN.get(eintrag['von'], eintrag['von'])}",
                             url="/", tag="nachrichten")
    except Exception:  # noqa: BLE001 -- no push setup on this installation
        pass


def leeren() -> dict:
    """ADR-0179: alle Postfach-Nachrichten löschen (Verwalter, mit Rückfrage auf der Seite)."""
    with _lock:
        daten = _laden()
        n = len(daten.get("nachrichten", []))
        daten["nachrichten"] = []
        _speichern(daten)
    return {"entfernt": n}


def loeschen(eintrag_id: str, adresse: str) -> dict:
    """ADR-0180: eine einzelne Nachricht löschen (Wischen in der App). Nur Nachrichten,
    an denen die entsperrte Adresse beteiligt ist (Absender oder Empfänger)."""
    with _lock:
        daten = _laden()
        behalten = [n for n in daten.get("nachrichten", [])
                    if not (n.get("id") == eintrag_id and (n.get("von") == adresse or n.get("an") == adresse))]
        entfernt = len(daten.get("nachrichten", [])) - len(behalten)
        if entfernt:
            daten["nachrichten"] = behalten
            _speichern(daten)
    if not entfernt:
        raise NachrichtenFehler("Nachricht nicht gefunden", 404)
    return {"entfernt": entfernt}


def hinweis(adresse: str) -> dict:
    """The newest message to a device, without its text: enough for a local notification
    ("new message from X") without opening a session. The app remembers the last id it
    announced and notifies only when it changes."""
    if adresse not in GERAETE_ADRESSEN:
        raise NachrichtenFehler("unbekannte Adresse", 404)
    with _lock:
        an_geraet = [n for n in _laden()["nachrichten"] if n["an"] == adresse]
    if not an_geraet:
        return {"neueste": None}
    n = an_geraet[-1]
    return {"neueste": {"id": n["id"], "von": n["von"], "name": ADRESSEN.get(n["von"], n["von"]), "zeit": n["zeit"]}}


def _post_json(url: str, koerper: dict, kopf: dict | None = None) -> dict:
    anfrage = urllib.request.Request(url, data=json.dumps(koerper).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(kopf or {})})
    with urllib.request.urlopen(anfrage, timeout=MODELL_TIMEOUT) as antwort:
        return json.loads(antwort.read())


def _modell_antworten(frage: dict) -> None:
    """Asks the model a message was addressed to and stores its answer as a reply."""
    modell, absender = frage["an"], frage["von"]
    try:
        if modell == "sprachmodell":
            clients = json.loads((REPO / "config" / "mnemo" / "api-clients.json").read_text())
            schluessel = clients[ASK_SCHLUESSEL_CLIENT]["key"]
            antwort = _post_json(ASK_URL, {"question": frage["text"]}, {"X-Mnemo-Api-Key": schluessel})
            text = antwort.get("answer", "").strip()
            quellen = [q.get("title") or q.get("source") for q in antwort.get("sources", [])[:3]]
            quellen = [q for q in quellen if q]
            if quellen:
                text += "\n\nQuellen: " + "; ".join(quellen)
        else:
            # Short history of this conversation, oldest first, so follow-up questions work.
            verlauf = [n for n in postfach(absender) if {n["von"], n["an"]} == {absender, modell}][-VERLAUF_NACHRICHTEN:]
            nachrichten = [{"role": "assistant" if n["von"] == modell else "user", "content": n["text"]} for n in verlauf]
            antwort = _post_json(CODER_URL, {"model": "coder-auto", "messages": nachrichten, "stream": False})
            text = (antwort.get("message") or {}).get("content", "").strip()
    except Exception as exc:  # noqa: BLE001 -- any failure becomes a visible reply, never a silent loss
        text = f"Keine Antwort vom Modell ({exc.__class__.__name__}: {exc})"
    _ablegen({"id": secrets.token_hex(6), "von": modell, "an": absender, "text": (text or "(leere Antwort)")[:MAX_TEXT * 4],
              "zeit": time.time(), "antwort_auf": frage["id"], "gelesen": False})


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
