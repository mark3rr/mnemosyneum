# =============================================================================
# datenschutz.py -- every privacy setting in one place (ADR-0221)
# -----------------------------------------------------------------------------
# The switches existed, but in six places, some only in files. This module collects them
# for the page /datenschutz.html along three questions: who may see private knowledge,
# what may leave the house, what is kept. It stores nothing twice: every value is read
# from and written to the place where it takes effect.
#
#   include_private per client   config/mnemo/api-clients.json          (Ask API, ADR-0106)
#   web search                   config/mnemo/datenschutz.json          (rag/core.py)
#   words never searched for     config/mnemo/zugaenge/web-tabu.txt     (rag/core.py)
#   external model               config/mnemo/zugaenge/externes-llm.json
#   the terminal's memory        gedaechtnis.py     histories           verlauf.py
#   keys of devices              config/mnemo/job-api-clients.json      (job_api.py)
#
# Used by: job_api.py (GET/POST /v1/datenschutz, administrators only)
# =============================================================================
from __future__ import annotations

import fcntl
import json
import os
import re
from pathlib import Path

import gedaechtnis
import hoerkorrektur
import verlauf
from sprache import t  # ADR-0149: German/English per request

REPO = Path(__file__).resolve().parents[2]
ASK_CLIENTS = REPO / "config" / "mnemo" / "api-clients.json"
EIGENE = REPO / "config" / "mnemo" / "datenschutz.json"
EXTERN = REPO / "config" / "mnemo" / "zugaenge" / "externes-llm.json"
TABU = REPO / "config" / "mnemo" / "zugaenge" / "web-tabu.txt"
PRIVACY = REPO / "config" / "mnemo" / "privacy.json"
TAGE_WAHL = (30, 90, 365)
MAX_TABU = 200


class DatenschutzFehler(ValueError):
    """Invalid input; the Job API answers 400."""


# Who asks the knowledge base: name, and why private knowledge may not be allowed at all
# (its answers pass through foreign servers) or needs a second thought.
ZUGAENGE = {
    "terminal": (("Mnemo-Terminal", "Mnemo-Terminal"), "", ""),
    "mac-app-chat": (("Mac-App", "Mac app"), "", ""),
    "apple-watch": (("Apple Watch", "Apple Watch"), "", ""),
    "home-assistant": (("Home Assistant und Sprachgeräte", "Home Assistant and voice devices"), "",
                       ("Antwortet jedem, der im Raum fragt.", "Answers anybody who asks in the room.")),
    "alexa-bridge": (("Alexa", "Alexa"), ("Antworten laufen über Amazon.", "Answers pass through Amazon."), ""),
    "telegram-bridge": (("Telegram-Bot", "Telegram bot"), ("Antworten laufen über Telegram.", "Answers pass through Telegram."), ""),
    "mcpo": (("Werkzeuge für andere KI-Programme", "Tools for other AI programs"),
             ("Kann an KI-Dienste im Internet gehen.", "May reach AI services on the internet."), ""),
}


# --- Files -------------------------------------------------------------------
def _lesen(pfad: Path) -> dict:
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _aendern(pfad: Path, tun) -> None:
    """Change one file under a lock and keep its owner and mode (it may hold keys)."""
    with open(pfad.with_suffix(".lock"), "w") as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        daten = _lesen(pfad)
        tun(daten)
        st = pfad.stat() if pfad.exists() else None
        neu = pfad.with_suffix(".tmp")
        with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=2)
            f.write("\n")
        if st:
            os.chown(neu, st.st_uid, st.st_gid)
            os.chmod(neu, st.st_mode & 0o777)
        os.replace(neu, pfad)


# --- Everything the page shows --------------------------------------------------
def _tabu() -> list[str]:
    try:
        return [z.strip().lower() for z in TABU.read_text(encoding="utf-8").splitlines() if z.strip() and not z.startswith("#")]
    except OSError:
        return []


def _extern() -> dict:
    k = _lesen(EXTERN)
    return {"eingerichtet": all(k.get(f) for f in ("base_url", "api_key", "modell")), "aktiv": bool(k.get("aktiv"))}


def uebersicht() -> dict:
    clients, eigene, g = _lesen(ASK_CLIENTS), _lesen(EIGENE), gedaechtnis.uebersicht()
    zugaenge = []
    for cid, c in clients.items():
        name, gesperrt, warnung = ZUGAENGE.get(cid, ((cid, cid), "", ("Eigener Zugang.", "Custom access.")))
        if c.get("enabled", True):
            zugaenge.append({"id": cid, "titel": t(*name), "privat": bool(c.get("include_private")) and not gesperrt,
                             "moeglich": not gesperrt, "hinweis": t(*(gesperrt or warnung)) if gesperrt or warnung else ""})
    reihe = list(ZUGAENGE)
    zugaenge.sort(key=lambda z: reihe.index(z["id"]) if z["id"] in reihe else 99)
    return {
        "zugaenge": zugaenge,
        "chat_konten": len(_lesen(PRIVACY).get("openwebui_owner_emails") or []),
        "websuche": bool(eigene.get("websuche", True)),
        "tabu": _tabu(),
        "extern": _extern(),
        "gedaechtnis": {"aktiv": g["aktiv"], "anzahl": g["anzahl"], "tage": g["tage"], "wahl": list(TAGE_WAHL)},
        "verlauf": {"grenze": verlauf.grenze(), "min": verlauf.MIN, "max": verlauf.MAX},
    }


# --- Changing one thing at a time ---------------------------------------------------
def _ja_nein(wert) -> bool:
    if not isinstance(wert, bool):
        raise DatenschutzFehler(t("Ungültiger Wert.", "Invalid value."))
    return wert


def setzen(feld: str, wert, kennung: str = "") -> None:
    if feld == "privat":
        if kennung not in _lesen(ASK_CLIENTS):
            raise DatenschutzFehler(t("Diesen Zugang gibt es nicht.", "There is no such access."))
        if _ja_nein(wert) and ZUGAENGE.get(kennung, ("", "", ""))[1]:
            raise DatenschutzFehler(t("Hier geht das nicht: Die Antworten verlassen das Haus.", "Not possible here: the answers leave the house."))
        _aendern(ASK_CLIENTS, lambda d: d[kennung].update(include_private=wert))
    elif feld == "websuche":
        _ja_nein(wert)
        _aendern(EIGENE, lambda d: d.update(websuche=wert))
    elif feld == "tabu":
        if not isinstance(wert, list) or len(wert) > MAX_TABU:
            raise DatenschutzFehler(t("Ungültige Liste.", "Invalid list."))
        worte = sorted({re.sub(r"\s+", " ", str(w)).strip().lower()[:60] for w in wert} - {""})
        # Matched as a part of the question: "a" would block every search.
        if any(len(w) < 3 for w in worte):
            raise DatenschutzFehler(t("Bitte Wörter mit mindestens drei Buchstaben.", "Please use words of at least three letters."))
        neu = TABU.with_suffix(".tmp")
        with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write("# Questions with one of these words are never searched for on the web (page Datenschutz).\n" + "".join(w + "\n" for w in worte))
        os.replace(neu, TABU)
    elif feld == "extern":
        if _ja_nein(wert) and not _extern()["eingerichtet"]:
            raise DatenschutzFehler(t("Es ist kein externes Modell eingerichtet.", "No external model is set up."))
        if EXTERN.exists():
            _aendern(EXTERN, lambda d: d.update(aktiv=wert))
    elif feld == "gedaechtnis":
        gedaechtnis.aktiv_setzen(_ja_nein(wert))
    elif feld == "tage":
        if wert not in TAGE_WAHL:
            raise DatenschutzFehler(t("Ungültiger Wert.", "Invalid value."))
        gedaechtnis.tage_setzen(wert)
    elif feld == "gedaechtnis_leeren":
        if wert is not True:
            raise DatenschutzFehler(t("Ungültiger Wert.", "Invalid value."))
        gedaechtnis.loeschen()
        hoerkorrektur.vergessen()              # learned mistakes quote what was said
    elif feld == "verlauf":
        verlauf.grenze_setzen(wert)
    else:
        raise DatenschutzFehler(t("Unbekannte Einstellung.", "Unknown setting."))
