# =============================================================================
# datenschutz.py -- every privacy setting in one place (ADR-0221)
# -----------------------------------------------------------------------------
# The switches existed, but in six places, some only in files. This module collects them
# for the page /datenschutz.html along three questions: who may see private knowledge,
# what may leave the house, what is kept. It stores nothing twice: every value is read
# from and written to the place where it takes effect.
#
#   include_private per client   config/mnemo/api-clients.json          (Ask API, ADR-0106);
#                                "geraete" there: single devices of Home Assistant, and the voice
#                                satellite that uses the terminal's access away from home
#   Alexa                        config/mnemo/alexa.json                (its bridge asks by itself)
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
import subprocess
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
ALEXA = REPO / "config" / "mnemo" / "alexa.json"
RELAIS = REPO / "config" / "mnemo" / "service-webspace.json"
HA_SPEICHER = REPO / "services" / "smarthome" / "homeassistant" / "config" / ".storage"
PRIVACY = REPO / "config" / "mnemo" / "privacy.json"
TAGE_WAHL = (30, 90, 365)
MAX_TABU = 200


class DatenschutzFehler(ValueError):
    """Invalid input; the Job API answers 400."""


# Who asks the knowledge base. Every access may be allowed (owner's rule: all can do everything,
# private knowledge is decided one by one). The kind says what the page has to warn about:
# "raum" answers anybody who asks there, "fremd" passes through foreign servers.
ZUGAENGE = {
    "terminal": (("Mnemo-Terminal", "Mnemo-Terminal"), "", None),
    "mac-app-chat": (("Mac-App", "Mac app"), "", None),
    "apple-watch": (("Apple Watch", "Apple Watch"), "", None),
    "home-assistant": (("Andere Geräte in Home Assistant", "Other devices in Home Assistant"), "raum",
                       ("Antwortet jedem, der dort fragt.", "Answers anybody who asks there.")),
    "alexa": (("Alexa", "Alexa"), "fremd", ("Antworten laufen über Amazon, und jeder im Raum kann fragen.", "Answers pass through Amazon, and anybody in the room can ask.")),
    "telegram-bridge": (("Telegram-Bot", "Telegram bot"), "fremd", ("Antworten laufen über Telegram, an alle freigegebenen Chats.", "Answers pass through Telegram, to every approved chat.")),
    "mcpo": (("Werkzeuge für andere KI-Programme", "Tools for other AI programs"), "fremd",
             ("Kann an KI-Dienste im Internet gehen.", "May reach AI services on the internet.")),
}
VERALTET = {"alexa-bridge"}                      # key of the first Alexa way; the bridge asks by itself today
HA = "home-assistant"
TERMINAL, VOICE = "terminal", "mnemo-voice"      # VOICE: the same name in job_api.py and rag/api_server.py
IM_RAUM = ("Antwortet jedem, der im Raum fragt.", "Answers anybody who asks in the room.")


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


def _ha_geraete() -> list[tuple[str, str, bool]]:
    """(id, name, answers a whole room) of the voice devices and phones Home Assistant knows."""
    try:
        geraete = json.loads((HA_SPEICHER / "core.device_registry").read_text(encoding="utf-8"))["data"]["devices"]
        dinge = json.loads((HA_SPEICHER / "core.entity_registry").read_text(encoding="utf-8"))["data"]["entities"]
        raeume = {a["id"]: a["name"] for a in json.loads((HA_SPEICHER / "core.area_registry").read_text(encoding="utf-8"))["data"]["areas"]}
    except (OSError, ValueError, KeyError):
        return []
    satelliten = {e.get("device_id") for e in dinge if e["entity_id"].startswith("assist_satellite.")}
    handys = {e.get("device_id") for e in dinge if e.get("platform") == "mobile_app"}
    aus = []
    for g in geraete:
        name = g.get("name_by_user") or g.get("name") or ""
        if g["id"] in satelliten:
            # A name given by the owner, else the room, else the model: "Voice 0b0564" says nothing.
            wo = raeume.get(g.get("area_id")) or f"({g.get('model') or name})"
            aus.append((g["id"], g.get("name_by_user") or t(f"Sprachgerät {wo}", f"Voice device {wo}"), True))
        elif g["id"] in handys:
            aus.append((g["id"], t(f"{name} (Home-Assistant-App)", f"{name} (Home Assistant app)"), False))
    return sorted(aus, key=lambda a: a[1].lower())


def uebersicht() -> dict:
    clients, eigene, g = _lesen(ASK_CLIENTS), _lesen(EIGENE), gedaechtnis.uebersicht()

    def zeile(kennung: str, titel: str, privat: bool, art: str = "", hinweis: tuple | None = None) -> dict:
        return {"id": kennung, "titel": titel, "privat": bool(privat), "art": art, "hinweis": t(*hinweis) if hinweis else ""}
    zugaenge = []
    for cid, (name, art, hinweis) in ZUGAENGE.items():
        c = clients.get(cid) or {}
        if cid == "alexa":
            if ALEXA.exists():
                zugaenge.append(zeile(cid, t(*name), _lesen(ALEXA).get("privat") is True, art, hinweis))
        elif c.get("enabled", True) and c:
            if cid == HA:
                einzeln = c.get("geraete") or {}
                zugaenge += [zeile(f"ha:{gid}", titel, einzeln.get(gid, c.get("include_private")), "raum" if raum else "", IM_RAUM if raum else None)
                             for gid, titel, raum in _ha_geraete()]
            zugaenge.append(zeile(cid, t(*name), c.get("include_private"), art, hinweis))
            if cid == TERMINAL and _lesen(RELAIS).get("terminal_enc_key"):
                zugaenge.append(zeile(VOICE, t("Mnemo-Voice unterwegs", "Mnemo-Voice away from home"),
                                      (c.get("geraete") or {}).get(VOICE), "raum", IM_RAUM))
    zugaenge += [zeile(cid, cid, c.get("include_private"), "fremd", ("Eigener Zugang.", "Custom access."))
                 for cid, c in clients.items() if cid not in ZUGAENGE and cid not in VERALTET and c.get("enabled", True)]
    return {
        "zugaenge": zugaenge,
        "telegram_befehle": None if "telegram-bridge" not in clients else not clients["telegram-bridge"].get("nur_fragen"),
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


def _privat_setzen(kennung: str, wert: bool) -> None:
    clients = _lesen(ASK_CLIENTS)
    if kennung == "alexa" and ALEXA.exists():
        _aendern(ALEXA, lambda d: d.update(privat=wert))
        # The bridge has no right to read our files: systemd hands it the settings at its start.
        subprocess.run(["systemctl", "try-restart", "mnemo-alexa-bruecke.service"], capture_output=True, timeout=30)
    elif kennung.startswith("ha:") and kennung[3:] in {g[0] for g in _ha_geraete()} and HA in clients:
        _aendern(ASK_CLIENTS, lambda d: d[HA].setdefault("geraete", {}).update({kennung[3:]: wert}))
    elif kennung == VOICE and TERMINAL in clients:
        _aendern(ASK_CLIENTS, lambda d: d[TERMINAL].setdefault("geraete", {}).update({VOICE: wert}))
    elif kennung in clients:
        _aendern(ASK_CLIENTS, lambda d: d[kennung].update(include_private=wert))
    else:
        raise DatenschutzFehler(t("Diesen Zugang gibt es nicht.", "There is no such access."))


def setzen(feld: str, wert, kennung: str = "") -> None:
    if feld == "privat":
        _privat_setzen(kennung, _ja_nein(wert))
    elif feld == "telegram_befehle":
        if "telegram-bridge" not in _lesen(ASK_CLIENTS):
            raise DatenschutzFehler(t("Der Telegram-Bot ist nicht eingerichtet.", "The Telegram bot is not set up."))
        _ja_nein(wert)
        _aendern(ASK_CLIENTS, lambda d: d["telegram-bridge"].update(nur_fragen=not wert))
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
