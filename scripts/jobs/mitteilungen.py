#!/usr/bin/env python3
# =============================================================================
# mitteilungen.py -- one place for every notification (ADR-0216)
# -----------------------------------------------------------------------------
# Every service reports through senden(); the owner decides per service on the
# page /mitteilungen.html whether it reports, on which way (push, spoken, Telegram,
# iMessage, Mnemo-Terminal, native app) and on which phone or tablet. Without a
# setting everything behaves as it did before this module existed.
#
# Rules that hold for every service:
#   - A message is never lost silently: if no chosen way works, it goes out as push.
#   - Private content only travels end-to-end encrypted (web push). Spoken, on the
#     terminal, via Telegram or iMessage a private service only says THAT there is news.
#     "iPhone laut" (critical alert of the Home Assistant app) never carries content at all.
#   - Quiet hours hold messages back and deliver them afterwards; services marked
#     "nachts" still come through.
#   - senden() never raises: a notification must not break the work it reports on.
#
# Not routed through here, because their recipients are people with their own
# settings: morning briefing (morgenbriefing.py) and workflow steps (workflow.py).
# The page links to both.
#
# Files (not in git):
#   config/mnemo/mitteilungen.json     the owner's settings (0600: may hold a chat id
#                                      and an iMessage address)
#   generated/push/mitteilungen.json   last messages WITHOUT text, and the messages
#                                      waiting for the end of the quiet hours (0600)
#
# Used by: job_api.py (/v1/mitteilungen*), push_notify.watch_loop (nachholen),
#          alarme_manager.py and every script that reports something.
# CLI:     mitteilungen.py senden <dienst> <titel> <text> [url]   for shell scripts
# =============================================================================
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import ha_tts
import push_notify
from sprache import t  # ADR-0149: German/English per request

REPO = Path(__file__).resolve().parents[2]
KONFIG = REPO / "config" / "mnemo" / "mitteilungen.json"
STAND = REPO / "generated" / "push" / "mitteilungen.json"
TELEGRAM = REPO / "config" / "mnemo" / "zugaenge" / "telegram.json"
BRIEFING = REPO / "config" / "mnemo" / "zugaenge" / "morgenbriefing.json"
CLIENTS = REPO / "config" / "mnemo" / "job-api-clients.json"

VERLAUF_MAX = 40
WARTEND_MAX = 50
TERMINAL_STUNDEN = 12          # how long the terminal keeps showing a message
UHRZEIT_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
PUSH_GERAET_RE = re.compile(r"push:[0-9a-f]{10}")
# Phone number or e-mail address, as Messages on the Mac accepts it.
IMESSAGE_RE = re.compile(r"\+?[0-9 ]{6,20}|[^@\s]{1,64}@[^@\s]{1,120}\.[a-zA-Z]{2,}")


class MitteilungFehler(ValueError):
    """Invalid input; the Job API answers 400."""


# --- What can report, and where to -------------------------------------------
UEBERALL = ("push", "voice", "telegram", "imessage", "terminal", "laut")
LAUT_MAL, LAUT_PAUSE_S = 3, 7      # the alert sounds once per message; a timer deserves more


@dataclass(frozen=True)
class Dienst:
    id: str
    gruppe: str
    titel: tuple[str, str]                      # German, English
    text: tuple[str, str]
    vorgabe: tuple[str, ...] = ("push",)        # behaviour without a setting
    wege: tuple[str, ...] = UEBERALL
    privat: bool = False                        # content only via encrypted push
    nachts: bool = False                        # default: comes through in quiet hours
    # The terminal already lists these live (hinweise.py); no extra entry needed.
    terminal_live: bool = False
    nur_wenn: str = ""                          # path that shows the service exists here


GRUPPEN = {"wichtig": ("Wichtig", "Important"), "ich": ("Für mich", "For me"),
           "arbeit": ("Fertig gemeldet", "Finished work")}

DIENSTE = (
    Dienst("alarme", "wichtig", ("Alarme", "Alarms"), ("Deine Wächter: Preise, Ausfälle, 3D-Drucker", "Your watchers: prices, outages, 3D printer"),
           nachts=True),
    Dienst("system", "wichtig", ("Störungen", "Faults"), ("Dienst gestört, Festplatte voll, iCloud-Anmeldung", "Service down, disk full, iCloud sign-in"),
           vorgabe=("terminal",), wege=("terminal",), terminal_live=True),
    Dienst("backup", "wichtig", ("Backup", "Backup"), ("Ein Backup ist fehlgeschlagen", "A backup failed"),
           vorgabe=("push", "terminal"), terminal_live=True),
    Dienst("wartung", "wichtig", ("Wartung", "Maintenance"), ("Claude-Anmeldung läuft ab, Chat ohne Wissensbasis", "Claude sign-in runs out, chat without knowledge base")),
    Dienst("sicherheit", "wichtig", ("Sicherheitscheck", "Security check"), ("Neue dringende Sicherheitslücken", "New urgent vulnerabilities"),
           nur_wenn="scripts/sicherheit/sicherheitscheck.py"),
    # No iMessage: the Mac would have to deliver the message that the Mac is not running.
    Dienst("mac", "wichtig", ("Mac-Agent", "Mac agent"), ("Ein Werkzeug schlägt fehl oder lief lange nicht", "A tool fails or has not run for days"),
           wege=("push", "voice", "telegram", "terminal", "laut")),
    Dienst("webspace", "wichtig", ("Webspace", "Web space"), ("Der Webspace ist wieder erreichbar", "The web space is reachable again"),
           nur_wenn="scripts/webspace/sperre-pruefen.sh"),
    # Comes through in quiet hours: the owner chose the time.
    Dienst("zeiterinnerung", "ich", ("Erinnerungen mit Uhrzeit", "Timed reminders"), ("„Erinnere mich um 18 Uhr …“", "\"Remind me at 6 pm …\""),
           vorgabe=("push", "terminal"), nachts=True, terminal_live=True),
    Dienst("timer", "ich", ("Timer und Wecker", "Timers and alarms"), ("„Timer 10 Minuten“, „Weck mich um 7“", "\"Timer 10 Minuten\", \"Weck mich um 7\""),
           vorgabe=("push", "terminal", "laut"), nachts=True, terminal_live=True),
    Dienst("nachrichten", "ich", ("Nachrichten", "Messages"), ("Neue Nachricht im Postfach, nur der Absender", "New message in the mailbox, sender only"),
           vorgabe=("push", "app"), wege=(*UEBERALL, "app"), privat=True),
    Dienst("erinnerungen", "ich", ("Vorschläge für Listen", "List proposals"), ("Einkauf oder Erinnerung wartet auf dein Ja", "A shopping item or reminder waits for your yes"),
           vorgabe=("push", "app", "terminal"), wege=(*UEBERALL, "app"), privat=True, terminal_live=True),
    Dienst("vorschlaege", "ich", ("Vorschläge aus dem Chat", "Chat proposals"), ("Notiz oder iMessage wartet auf dein Ja", "A note or iMessage waits for your yes"),
           vorgabe=("app", "terminal"), wege=(*UEBERALL, "app"), privat=True, terminal_live=True),
    Dienst("fokus", "ich", ("Fokus-Briefing", "Focus briefing"), ("Was heute offen ist", "What is open today"),
           privat=True, nur_wenn="config/mnemo/zugaenge/briefing.json"),
    Dienst("nachtschicht", "ich", ("Wochenbericht", "Weekly report"), ("Ergebnis der Nachtschicht", "Result of the night shift"), privat=True),
    Dienst("auftraege", "arbeit", ("Aufträge und Sprints", "Tasks and sprints"), ("Fertig oder fehlgeschlagen", "Finished or failed")),
    Dienst("werkstatt", "arbeit", ("Projektwerkstatt", "Project workshop"), ("Fertig oder braucht einen Hinweis", "Finished or needs a hint")),
    Dienst("logo", "arbeit", ("Logo & SVG", "Logo & SVG"), ("Das Bild ist gezeichnet", "The picture is drawn")),
    Dienst("netzscan", "arbeit", ("Netzwerk-Scan", "Network scan"), ("Der Scan ist fertig", "The scan is finished")),
    Dienst("karte", "arbeit", ("Karte", "Map"), ("Orte sind im Wissen angekommen", "Places have reached the knowledge base")),
    Dienst("downloads", "arbeit", ("Downloads", "Downloads"), ("Jemand hat das Paket geladen", "Somebody downloaded the package"),
           nur_wenn="scripts/dienst/download-melder.py"),
)
_DIENST = {d.id: d for d in DIENSTE}


def _dienst(dienst_id: str) -> Dienst:
    if dienst_id not in _DIENST:
        raise MitteilungFehler(t("Unbekannter Dienst.", "Unknown service."))
    return _DIENST[dienst_id]


def vorhanden(d: Dienst) -> bool:
    return not d.nur_wenn or (REPO / d.nur_wenn).exists()


# --- Files -------------------------------------------------------------------
def _lesen(pfad: Path) -> dict:
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


@contextmanager
def _aendern(pfad: Path):
    """Read, change, write back. A file lock, because the Job API, the alarm service
    and timer scripts are separate processes."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad.with_suffix(".lock"), "w") as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        daten = _lesen(pfad)
        yield daten
        neu = pfad.with_suffix(".tmp")
        with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=1)
        os.replace(neu, pfad)


# --- Settings ----------------------------------------------------------------
def weg_gueltig(weg: str, erlaubt=UEBERALL) -> bool:
    """"push" is every device, "push:<id>" a single one."""
    return weg in erlaubt or ("push" in erlaubt and bool(PUSH_GERAET_RE.fullmatch(str(weg))))


def einstellung(dienst_id: str) -> dict:
    d = _dienst(dienst_id)
    roh = (_lesen(KONFIG).get("dienste") or {}).get(dienst_id) or {}
    wege = [w for w in roh.get("kanaele", d.vorgabe) if weg_gueltig(w, d.wege)]
    if "kanaele" not in roh and "laut" in wege and not _laut_ziel():
        wege.remove("laut")                     # a default nobody can use here is no failed way
    return {"aktiv": bool(roh.get("aktiv", True)), "kanaele": wege, "nachts": bool(roh.get("nachts", d.nachts))}


def dienst_setzen(dienst_id: str, *, aktiv=None, kanaele=None, nachts=None) -> dict:
    """Change one service; only what is given. No way left means: switched off."""
    if dienst_id.startswith("alarm:"):
        import alarme_manager
        return alarme_manager.kanaele_setzen(dienst_id[6:], kanaele=kanaele, aktiv=aktiv)
    d = _dienst(dienst_id)
    if kanaele is not None and (not isinstance(kanaele, list) or not all(weg_gueltig(w, d.wege) for w in kanaele)):
        raise MitteilungFehler(t("Diesen Weg gibt es hier nicht.", "This way is not available here."))
    neu = einstellung(dienst_id)
    if kanaele:
        neu["kanaele"] = list(dict.fromkeys(kanaele))
    elif kanaele is not None:
        neu["aktiv"] = False                    # keep the ways for switching it on again
    if aktiv is not None:
        neu["aktiv"] = bool(aktiv)
    if nachts is not None:
        neu["nachts"] = bool(nachts)
    with _aendern(KONFIG) as k:
        k.setdefault("dienste", {})[dienst_id] = neu
    return neu


def ruhezeit() -> dict:
    r = _lesen(KONFIG).get("ruhezeit") or {}
    return {"aktiv": bool(r.get("aktiv")), "von": r.get("von") or "22:00", "bis": r.get("bis") or "07:00"}


def ist_ruhe(jetzt: datetime | None = None) -> bool:
    r = ruhezeit()
    uhr = (jetzt or datetime.now()).strftime("%H:%M")
    if not r["aktiv"] or r["von"] == r["bis"]:
        return False
    if r["von"] < r["bis"]:
        return r["von"] <= uhr < r["bis"]
    return uhr >= r["von"] or uhr < r["bis"]    # across midnight


def _kennung(chat) -> str:
    """What the page sees instead of the chat id."""
    return hashlib.sha256(str(chat).encode()).hexdigest()[:8]


def _telegram_chats() -> list[dict]:
    """Chats the bot may write to: {"id", "name", "chat"}. The name comes from the morning
    briefing, if somebody is entered there with this chat. "id" is what the page sees."""
    k = _lesen(TELEGRAM)
    if not (k.get("enabled") and k.get("token")):
        return []
    namen = {str(w.get("chat_id")): e.get("name") for e in _lesen(BRIEFING).get("empfaenger", [])
             for w in e.get("kanaele", []) if w.get("typ") == "telegram"}
    return [{"id": _kennung(c), "name": namen.get(str(c)) or f"Chat …{str(c)[-4:]}", "chat": c}
            for c in k.get("allowlist") or []]


def _laut_ziel() -> str:
    """The phone for loud alerts: the chosen one, or the only one there is."""
    alle, ziel = ha_tts.handys(), _lesen(KONFIG).get("laut_ziel")
    return ziel if ziel in alle else alle[0] if len(alle) == 1 else ""


def _telegram_ziel():
    """The chosen chat. Several people may be on the bot's list, so there is no automatic
    choice: system messages must not reach somebody who never asked for them."""
    ziel = _lesen(KONFIG).get("telegram_chat")
    return ziel if any(c["chat"] == ziel for c in _telegram_chats()) else None


def einstellungen_setzen(b: dict) -> None:
    """Quiet hours and targets; only the fields that are given."""
    neu: dict = {}
    if "ruhezeit" in b:
        r = b["ruhezeit"] or {}
        neu["ruhezeit"] = {"aktiv": bool(r.get("aktiv")), "von": str(r.get("von")), "bis": str(r.get("bis"))}
        if not all(UHRZEIT_RE.fullmatch(neu["ruhezeit"][k]) for k in ("von", "bis")):
            raise MitteilungFehler(t("Bitte Uhrzeiten wie 22:00 angeben.", "Please give times like 22:00."))
    if "telegram" in b:
        chat = next((c["chat"] for c in _telegram_chats() if c["id"] == str(b["telegram"])), None)
        if b["telegram"] and chat is None:
            raise MitteilungFehler(t("Diesen Chat kennt der Bot nicht.", "The bot does not know this chat."))
        neu["telegram_chat"] = chat
    if "imessage" in b:
        ziel = str(b["imessage"] or "").strip()
        if ziel and not IMESSAGE_RE.fullmatch(ziel):
            raise MitteilungFehler(t("Bitte eine Telefonnummer oder E-Mail-Adresse angeben.", "Please give a phone number or e-mail address."))
        neu["imessage_ziel"] = ziel or None
    if "lautsprecher" in b and not ha_tts.ansage_ziel_setzen(str(b["lautsprecher"] or "")):
        raise MitteilungFehler(t("Diesen Lautsprecher gibt es nicht.", "There is no such speaker."))
    if "laut" in b:
        if b["laut"] and b["laut"] not in ha_tts.handys():
            raise MitteilungFehler(t("Dieses Handy kennt Home Assistant nicht.", "Home Assistant does not know this phone."))
        neu["laut_ziel"] = b["laut"] or None
    with _aendern(KONFIG) as k:
        k.update(neu)


# --- Sending -----------------------------------------------------------------
def senden(dienst: str, titel: str, text: str, url: str = "/", tag: str = "", urgency: str = "normal",
           kanaele: list | None = None) -> dict:
    """Report something for a service. ``kanaele`` overrides the service's ways (each alarm
    has its own). Returns {"sent": <ways that worked>, "wege": {...}}; never raises."""
    try:
        e = einstellung(dienst)
        if not e["aktiv"]:
            return {"sent": 0, "aus": True}
        nachricht = {"dienst": dienst, "titel": titel, "text": text, "url": url, "tag": tag, "urgency": urgency,
                     "kanaele": e["kanaele"] if kanaele is None else kanaele}
        if ist_ruhe() and not e["nachts"]:
            with _aendern(STAND) as s:
                # Same tag = same matter: only the newest state is worth waking up to.
                rest = [w for w in s.get("wartend", []) if not tag or w["tag"] != tag]
                s["wartend"] = [*rest, {**nachricht, "id": secrets.token_hex(4)}][-WARTEND_MAX:]
            return {"sent": 0, "wartet": True}
        return _verteilen(nachricht)
    except Exception as exc:  # noqa: BLE001 -- the reported work must go on
        sys.stderr.write(f"[mitteilungen] {dienst}: {type(exc).__name__}\n")
        return {"sent": 0, "fehler": type(exc).__name__}


def nachholen() -> int:
    """Deliver what waited for the end of the quiet hours (called by push_notify.watch_loop)."""
    if ist_ruhe():
        return 0
    wartend = _lesen(STAND).get("wartend") or []
    for n in wartend:
        if einstellung(n["dienst"])["aktiv"]:
            _verteilen(n)
        # Removed only after sending: a crash repeats a message rather than losing it.
        with _aendern(STAND) as s:
            s["wartend"] = [w for w in s.get("wartend", []) if w["id"] != n["id"]]
    return len(wartend)


def _verteilen(n: dict, ersatz: bool = True) -> dict:
    d, wege = _DIENST[n["dienst"]], list(n["kanaele"])
    ergebnis = {w: _ein_weg(w, d, n) for w in wege if not w.startswith("push")}
    push = [w for w in wege if w.startswith("push")]
    # Replacement push: only if nothing else worked and push was not chosen anyway.
    if push or (ersatz and not any(ergebnis.values())):
        geraete = None if "push" in push or not push else {w[5:] for w in push}
        r = push_notify.send_all(n["titel"], n["text"], url=n["url"], tag=n["tag"], urgency=n["urgency"], geraete=geraete)
        ergebnis["push"] = r["sent"] > 0
    with _aendern(STAND) as s:
        s["verlauf"] = [*s.get("verlauf", []), {"id": secrets.token_hex(6), "dienst": n["dienst"],
                                                "zeit": int(time.time()), "wege": ergebnis}][-VERLAUF_MAX:]
    return {"sent": sum(ergebnis.values()), "wege": ergebnis}


def _ein_weg(weg: str, d: Dienst, n: dict) -> bool:
    """One message on one way other than push; True if it was handed over."""
    titel, text = n["titel"], n["text"]
    if weg == "laut":
        return _laut(d, wiederholen=d.id == "timer" and n["tag"] != "test")
    if d.privat:
        titel, text = t(*d.titel), t("Es gibt etwas Neues. Mehr steht in der App.", "There is something new. See the app.")
    try:
        if weg == "voice":
            gesprochen = f"{titel}: {text}".replace("€", "Euro").replace("—", ",").replace("%", "Prozent")
            return bool(ha_tts.ansage(gesprochen).get("ok"))
        if weg == "telegram":
            import morgenbriefing
            return bool(morgenbriefing._sende_telegram(_telegram_ziel(), titel, text).get("ok"))
        if weg == "imessage":
            import morgenbriefing
            return bool(morgenbriefing._sende_imessage(_lesen(KONFIG).get("imessage_ziel"), titel, text).get("ok"))
    except Exception as exc:  # noqa: BLE001 -- one broken way must not stop the others
        sys.stderr.write(f"[mitteilungen] {weg}: {type(exc).__name__}\n")
        return False
    # The app and the terminal ask by themselves (weg_offen, terminal_eintraege).
    return weg in ("app", "terminal")


def _laut(d: Dienst, wiederholen: bool) -> bool:
    """Loud on the iPhone, always without content: the message leaves the house through
    foreign servers. A timer sounds several times, under one tag, so one entry stays."""
    ziel = _laut_ziel()
    text = "Die Zeit ist um" if d.id == "timer" else f"{d.titel[0]}: neue Mitteilung"
    if not ziel or not ha_tts.handy_laut(ziel, text):
        return False
    if wiederholen:
        def nochmal():
            for _ in range(LAUT_MAL - 1):
                time.sleep(LAUT_PAUSE_S)
                ha_tts.handy_laut(ziel, text)
        threading.Thread(target=nochmal, daemon=True).start()
    return True


def testen(dienst_id: str) -> dict:
    """A harmless sample on the ways set for a service, regardless of switch and quiet hours.
    Without the replacement push: the owner wants to see which way fails."""
    if dienst_id.startswith("alarm:"):
        import alarme_manager
        wege, dienst_id = alarme_manager.kanaele_von(dienst_id[6:]), "alarme"
    else:
        wege = einstellung(dienst_id)["kanaele"]
    return _verteilen({"dienst": dienst_id, "titel": t(*_dienst(dienst_id).titel),
                       "text": t("Probe: So kommt diese Mitteilung an.", "Sample: this is how the message arrives."),
                       "url": "/mitteilungen.html", "tag": "test", "urgency": "normal", "kanaele": wege}, ersatz=False)


# --- Ways that ask by themselves ---------------------------------------------
def weg_offen(dienst_id: str, weg: str) -> bool:
    """May the native app or the terminal announce this service right now?"""
    e = einstellung(dienst_id)
    return e["aktiv"] and weg in e["kanaele"] and (e["nachts"] or not ist_ruhe())


def terminal_eintraege(jetzt: float | None = None) -> list[dict]:
    """Recent messages for the Mnemo-Terminal: the service's name only, never the content
    (the device can be lost). Services it lists live anyway are left out."""
    ab = (jetzt or time.time()) - TERMINAL_STUNDEN * 3600
    return [{"id": v["id"][:12], "art": "mitteilung", "zeit": v["zeit"], "text": f"{_DIENST[v['dienst']].titel[0]}: neue Mitteilung"}
            for v in _lesen(STAND).get("verlauf", [])
            if v["zeit"] >= ab and v["wege"].get("terminal") and v["dienst"] in _DIENST and not _DIENST[v["dienst"]].terminal_live]


# --- Everything the page needs -----------------------------------------------
def _kanaele() -> list[dict]:
    clients = _lesen(CLIENTS)
    terminal = any("terminal" in (c.get("scopes") or []) for c in (clients.get("clients") or clients).values() if isinstance(c, dict))
    return [
        {"id": "push", "titel": t("Handy", "Phone"), "bereit": bool(push_notify.load_subscriptions())},
        {"id": "app", "titel": t("Eigene App", "Native app"), "bereit": True},
        {"id": "terminal", "titel": "Mnemo-Terminal", "bereit": terminal},
        {"id": "voice", "titel": t("Ansage", "Spoken"), "bereit": bool(ha_tts.ansage_ziel())},
        {"id": "laut", "titel": t("iPhone laut", "iPhone loud"), "bereit": bool(_laut_ziel())},
        {"id": "telegram", "titel": "Telegram", "bereit": _telegram_ziel() is not None},
        {"id": "imessage", "titel": "iMessage", "bereit": bool(_lesen(KONFIG).get("imessage_ziel"))},
    ]


def _verdeckt(ziel: str | None) -> str:
    """Enough to recognise the own number, not enough to read it off a screenshot."""
    return f"…{ziel[-4:]}" if ziel else ""


def uebersicht() -> dict:
    import alarme_manager
    dienste = [{"id": d.id, "gruppe": d.gruppe, "titel": t(*d.titel), "text": t(*d.text), "wege": list(d.wege),
                "privat": d.privat, **einstellung(d.id)} for d in DIENSTE if vorhanden(d)]
    stand, telegram = _lesen(STAND), _telegram_ziel()
    return {
        "gruppen": [{"id": g, "titel": t(*namen)} for g, namen in GRUPPEN.items()],
        "dienste": dienste,
        "alarme": [{"id": f"alarm:{w['id']}", "titel": w["titel"], "wege": list(UEBERALL), "aktiv": w["aktiv"], "kanaele": w["kanaele"]}
                   for w in alarme_manager.status()["waechter"]],
        "kanaele": _kanaele(),
        "geraete": [{"id": f"push:{push_notify.geraet_id(s)}", "titel": (s.get("label") or t("Gerät", "Device")).split(" (")[0].split(" · ")[0]}
                    for s in push_notify.load_subscriptions()],
        "ruhezeit": ruhezeit(),
        "wartend": len(stand.get("wartend", [])),
        "telegram": {"chats": [{"id": c["id"], "name": c["name"]} for c in _telegram_chats()],
                     "gewaehlt": _kennung(telegram) if telegram is not None else ""},
        "imessage": _verdeckt(_lesen(KONFIG).get("imessage_ziel")),
        "laut": {"gewaehlt": _laut_ziel(), "liste": [{"id": h, "name": h.removeprefix("mobile_app_").replace("_", " ").title()} for h in ha_tts.handys()]},
        "lautsprecher": {"gewaehlt": ha_tts.ansage_ziel(), "liste": ha_tts.lautsprecher()},
        "verlauf": [{"titel": t(*_DIENST[v["dienst"]].titel), "zeit": v["zeit"], "wege": v["wege"]}
                    for v in reversed(stand.get("verlauf", [])[-10:]) if v["dienst"] in _DIENST],
    }


if __name__ == "__main__":
    if len(sys.argv) < 5 or sys.argv[1] != "senden":
        sys.exit("mitteilungen.py senden <dienst> <titel> <text> [url]")
    print(json.dumps(senden(sys.argv[2], sys.argv[3], sys.argv[4], url=sys.argv[5] if len(sys.argv) > 5 else "/")))
