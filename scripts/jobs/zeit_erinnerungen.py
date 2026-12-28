# =============================================================================
# zeit_erinnerungen.py -- "Erinnere mich um 18 Uhr an den Ofen" (ADR-0218)
# -----------------------------------------------------------------------------
# Reminders with a time, kept on this server. One sentence in, one sentence out:
# antwort() understands setting, listing and deleting; faellige_melden() reports
# what is due through mitteilungen.py (service "zeiterinnerung"), so the owner
# chooses the ways on the notifications page.
#
# The time is read by fixed rules, not by a language model: a wrong time would only
# be noticed when the reminder is missed. The answer always names day and time.
#
# Not to be confused with erinnerungen.py: the shared Apple lists carry no times.
#
# Storage: config/mnemo/erinnerungen/zeiten.json (0600, gitignored).
# Used by: job_api.py (terminal, page /erinnerungen.html), scripts/rag/api_server.py
#          (Home Assistant, Mac app), the Open WebUI tool (imports it inside its
#          container, hence the stored time zone). job_api.main starts schleife().
#
# A timer is a reminder that also rings: the Mnemo-Terminal gets every running one with
# its remaining seconds (laufende_timer) and sounds the alarm itself, even without a network.
# =============================================================================
from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import re
import secrets
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
DATEI = REPO / "config" / "mnemo" / "erinnerungen" / "zeiten.json"
_WEICHE = REPO / "services/smarthome/homeassistant/config/custom_components/mnemosyneum_conversation/weiche.py"
DIENST = "zeiterinnerung"
TIMER_DIENST = "timer"

MAX_OFFEN = 200
MAX_TEXT = 200
RUECKFRAGE_S = 180             # how long "Wann?" waits for its answer
ANZEIGE_S = 12 * 3600          # the terminal shows a reported reminder this long
TAKT_S = 1                     # how exact a timer is
AUFGEBEN_S = 1800              # so long an undeliverable one is tried again,
WIEDERHOLEN_S = 20             # this often
TIMER_VORSCHAU_S = 24 * 3600   # the terminal learns of timers and alarms this far ahead
SPAET_S = 600                  # later than this, the message says when it was due


def _erkennung():
    """One rule for every path, kept in the Home Assistant component (it cannot import ours)."""
    try:
        spec = importlib.util.spec_from_file_location("mnemo_weiche_erinnerung", _WEICHE)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return modul.erinnerungsbitte
    except (OSError, AttributeError):          # installation without the component
        return lambda text: False


erinnerungsbitte = _erkennung()


# --- Storage -----------------------------------------------------------------
def _laden() -> dict:
    try:
        d = json.loads(DATEI.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


@contextmanager
def _aendern():
    """Read, change, write back under a file lock (Job API, Ask API and the chat container)."""
    DATEI.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(DATEI.with_suffix(".lock"), "w") as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        d = _laden()
        d.setdefault("offen", [])
        d.setdefault("gemeldet", [])
        if not Path("/.dockerenv").exists():
            d["zone"] = _systemzone()
        yield d
        neu = DATEI.with_suffix(".tmp")
        with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(neu, DATEI)


def _systemzone() -> str:
    try:
        return os.readlink("/etc/localtime").split("zoneinfo/")[1]
    except (OSError, IndexError):
        return "Europe/Berlin"


def _jetzt() -> datetime:
    """Now in the server's zone. Containers run in UTC, so the zone comes from the file."""
    return datetime.now(ZoneInfo(_laden().get("zone") or _systemzone()))


# --- Understanding the time ---------------------------------------------------
_ZAHLEN = {w: i for i, w in enumerate(
    "null ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn "
    "achtzehn neunzehn zwanzig einundzwanzig zweiundzwanzig dreiundzwanzig vierundzwanzig".split())}
_ZAHLEN.update({"eins": 1, "eine": 1, "einem": 1, "einen": 1, "einer": 1, "fünfundzwanzig": 25, "dreißig": 30, "fünfunddreißig": 35,
                "vierzig": 40, "fünfundvierzig": 45, "fünfzig": 50, "sechzig": 60, "neunzig": 90})
_Z = r"(\d{1,3}|" + "|".join(sorted(_ZAHLEN, key=len, reverse=True)) + ")"
_TAGE = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]
_TAG = r"(" + "|".join(_TAGE) + "|sonnabend)"
_MONATE = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"]
_TZ = r"(früh|vormittag|mittag|nachmittag|abend|nacht)"
# Part of the day -> time if only that was said.
_VORGABE = {"früh": 8, "vormittag": 10, "mittag": 12, "nachmittag": 15, "abend": 19, "nacht": 22}
STANDARD_STUNDE = 9            # "morgen" without a time


def _zahl(wort: str) -> int:
    return int(wort) if wort.isdigit() else _ZAHLEN[wort.lower()]


class _Leser:
    """Takes what it understands out of the sentence; the rest is what to be reminded of."""

    def __init__(self, text: str):
        self.rest = text

    def nimm(self, muster: str):
        m = re.search(muster, self.rest, re.I)
        if m:
            self.rest = self.rest[:m.start()] + " " + self.rest[m.end():]
        return m


def _uhrzeit(l: _Leser) -> tuple[int, int, bool] | None:
    """(hour, minute, unambiguous) -- "um 6" may mean morning or evening, "18 Uhr" may not."""
    vor = r"\b(?:um|gegen|ab|auf|für)\s+(?:etwa\s+|ca\.?\s+)?"
    m = l.nimm(rf"\b(?:um|gegen)\s+mitternacht\b")
    if m:
        return 0, 0, True
    m = l.nimm(rf"(?:{vor})?\b(?:{_Z}\s+(?:minuten\s+)?(vor|nach)\s+)?(halb|viertel vor|viertel nach|dreiviertel|viertel)\s+{_Z}(?:\s+uhr)?\b")
    if m:
        stunde, art = _zahl(m.group(4)), m.group(3).lower()
        minuten = {"halb": -30, "viertel vor": -15, "viertel nach": 15, "dreiviertel": -15, "viertel": -45}[art]
        if m.group(1):
            minuten += _zahl(m.group(1)) * (1 if m.group(2).lower() == "nach" else -1)
        gesamt = (stunde * 60 + minuten) % 1440
        return gesamt // 60, gesamt % 60, stunde > 12
    m = l.nimm(rf"(?:{vor})?\b{_Z}\s+(?:minuten\s+)?(vor|nach)\s+{_Z}(?:\s+uhr)?\b")
    if m:
        stunde = _zahl(m.group(3))
        gesamt = (stunde * 60 + _zahl(m.group(1)) * (1 if m.group(2).lower() == "nach" else -1)) % 1440
        return gesamt // 60, gesamt % 60, stunde > 12
    m = l.nimm(r"(?:" + vor + r")?\b(\d{1,2})[:.](\d{2})(?!\d|\.)(?:\s*uhr)?") \
        or l.nimm(rf"(?:{vor})?\b{_Z}\s*uhr(?:\s+{_Z}\b(?!\s*(?:minuten|stunden|tage)))?") or l.nimm(rf"\b(?:um|gegen)\s+{_Z}\b(?!\s*(?:minuten|stunden|tage))")
    if not m:
        return None
    stunde, minute = _zahl(m.group(1)), _zahl(m.group(2)) if m.lastindex and m.lastindex > 1 and m.group(2) else 0
    if stunde > 24 or minute > 59:
        return None
    return stunde % 24, minute, stunde == 0 or stunde > 12 or m.group(1).startswith("0")


def zeit_lesen(text: str, jetzt: datetime) -> tuple[datetime | None, str, str]:
    """(when, what is left of the sentence, repetition). when is None if no time was found.
    ValueError with a German sentence if the time cannot be used."""
    l = _Leser(text)
    # --- repetition
    wdh = ""
    m = l.nimm(rf"\b(?:jeden\s+(tag|morgen|abend|mittag|werktag|{_TAG[1:-1]})|(täglich|werktags|{_TAG[1:-1]})s?\b(?<=lich|tags))")
    teil = ""
    if m:
        wort = (m.group(1) or m.group(2)).lower().removesuffix("s") if (m.group(1) or m.group(2)).lower() != "werktags" else "werktag"
        wdh = "werktags" if wort == "werktag" else wort if wort in _TAGE else "samstag" if wort == "sonnabend" else "täglich"
        teil = {"morgen": "früh", "abend": "abend", "mittag": "mittag"}.get(wort, "")
    # --- "in 20 Minuten", exact from now
    m = l.nimm(r"\bin\s+(?:einer?\s+)?(halben?|dreiviertel|viertel)\s*stunde\b")
    if m:
        return jetzt + timedelta(minutes={"dreiviertel": 45, "viertel": 15}.get(m.group(1).lower(), 30)), l.rest, wdh
    m = l.nimm(r"\bin\s+(eineinhalb|anderthalb|zweieinhalb|dreieinhalb)\s+stunden\b")
    if m:
        return jetzt + timedelta(minutes={"zweieinhalb": 150, "dreieinhalb": 210}.get(m.group(1).lower(), 90)), l.rest, wdh
    m = l.nimm(rf"\bin\s+(?:etwa\s+|ca\.?\s+)?{_Z}\s*(sekunden?|minuten?|min\b\.?|stunden?|std\b\.?|h\b)(?:\s+(?:und\s+)?(?:{_Z}\s*(?:minuten?|min\b\.?)|(einer\s+halben)))?")
    if m:
        n, einheit = _zahl(m.group(1)), m.group(2).lower()
        dauer = timedelta(seconds=n) if einheit.startswith("sek") else timedelta(minutes=n) if einheit.startswith("min") else timedelta(hours=n)
        return jetzt + dauer + timedelta(minutes=_zahl(m.group(3)) if m.group(3) else 30 if m.group(4) else 0), l.rest, wdh
    # --- the day
    tag, genannt, streng = jetzt.date(), False, False
    m = l.nimm(rf"\bin\s+{_Z}\s+(tag(?:en)?|wochen?|monat(?:en)?)\b")
    if m:
        n = _zahl(m.group(1))
        if m.group(2).lower().startswith("monat"):
            monat = tag.month - 1 + n
            jahr, monat = tag.year + monat // 12, monat % 12 + 1
            letzter = (datetime(jahr + monat // 12, monat % 12 + 1, 1) - timedelta(days=1)).day
            tag = tag.replace(year=jahr, month=monat, day=min(tag.day, letzter))
        else:
            tag += timedelta(days=n * (7 if m.group(2).lower().startswith("woche") else 1))
        genannt = streng = True
    m = None if genannt else l.nimm(r"\b(?:am\s+|den\s+)?(\d{1,2})\.\s*(?:(\d{1,2})\.(?:\s*(\d{4}|\d{2})\b)?|(" + "|".join(_MONATE) + r")\b(?:\s+(\d{4}))?)")
    if m:
        monat = int(m.group(2)) if m.group(2) else _MONATE.index(m.group(4).lower()) + 1
        jahr = int(m.group(3) or m.group(5) or 0)
        jahr += 2000 if 0 < jahr < 100 else 0
        try:
            tag = tag.replace(year=jahr or tag.year, month=monat, day=int(m.group(1)))
            if not jahr and tag < jetzt.date():
                tag = tag.replace(year=tag.year + 1)
        except ValueError:
            raise ValueError("Dieses Datum gibt es nicht.") from None
        genannt = streng = True
    if not genannt:
        m = l.nimm(rf"\b(übermorgen|heute|(?<!am )(?<!jeden )morgen)(?:\s+{_TZ}s?)?\b") if not wdh else None
        if m:
            tag += timedelta(days={"heute": 0, "morgen": 1, "übermorgen": 2}[m.group(1).lower()])
            teil, genannt = (m.group(2) or teil).lower(), True
        elif not wdh:
            m = l.nimm(rf"\b(?:am\s+|(nächsten?|kommenden?)\s+|diesen\s+)?{_TAG}(?:\s?(früh|morgen|vormittag|mittag|nachmittag|abend|nacht))?\b")
            if m:
                wunsch = _TAGE.index("samstag" if m.group(2).lower() == "sonnabend" else m.group(2).lower())
                tage = (wunsch - tag.weekday()) % 7
                tag += timedelta(days=tage or (7 if m.group(1) else 0))
                teil, genannt = (m.group(3) or teil).lower().replace("morgen", "früh"), True
                streng = tage > 0 or bool(m.group(1))
    # --- the time
    uhr = _uhrzeit(l)
    m = l.nimm(rf"\b(?:(?:am|in der|heute)\s+)?(?:(morgen)s?|{_TZ}s?)\b") if not teil else None
    if m:
        teil = "früh" if m.group(1) else m.group(2).lower()
    if uhr is None and not teil and not genannt and not wdh:
        return None, text, ""
    if uhr is None:
        stunde, minute, eindeutig = _VORGABE.get(teil, STANDARD_STUNDE), 0, True
    else:
        stunde, minute, eindeutig = uhr
        if teil:                                    # "um 8 abends", "um 12 nachts"
            if teil in ("nachmittag", "abend") and stunde < 12 or teil == "mittag" and stunde < 6:
                stunde += 12
            elif teil == "nacht" and 6 <= stunde <= 12:
                stunde = (stunde + 12) % 24
                tag += timedelta(days=1) if stunde == 0 and genannt else timedelta()
            eindeutig = True
        elif (genannt or wdh) and 1 <= stunde <= 5 and not eindeutig:
            stunde += 12                            # "morgen um 3" is hardly meant at night
    wann = datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=jetzt.tzinfo)
    if wdh:
        return _naechste(wann - timedelta(days=1), wdh, jetzt), l.rest, wdh
    if wann <= jetzt:
        if not eindeutig and stunde < 12 and wann + timedelta(hours=12) > jetzt:
            wann += timedelta(hours=12)             # "um 6" said at noon
        elif not genannt:
            wann = datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=jetzt.tzinfo) + timedelta(days=1)
        elif not streng and tag == jetzt.date() and re.search(_TAG, text, re.I):
            wann += timedelta(days=7)               # "am Montag um 9" said on Monday at noon
        else:
            raise ValueError("Diese Zeit ist schon vorbei.")
    return wann, l.rest, wdh


def _naechste(vorher: datetime, wdh: str, jetzt: datetime) -> datetime:
    """Next date of a repeating reminder after now; wall-clock time stays across daylight saving."""
    wann = vorher
    while True:
        wann += timedelta(days=1)
        if wann > jetzt and (wdh == "täglich" or wdh == "werktags" and wann.weekday() < 5
                             or wdh in _TAGE and wann.weekday() == _TAGE.index(wdh)):
            return wann


# --- What to be reminded of -----------------------------------------------------
def _inhalt(rest: str) -> str:
    t = re.sub(r"\b(?:hey|hallo|nemo|mnemo|bitte)\b[,!]?", " ", rest, flags=re.I)
    t = re.sub(r"\b(?:kannst|könntest|würdest|wirst|sollst|willst)\s+du\b|\bdu\s+(?:sollst|kannst|musst)\b", " ", t, flags=re.I)
    t = re.sub(r"\b(?:erinner(?:e|n|st)?|weck(?:e|en|st)?)\s+(?:du\s+)?mich\b|^\W*mich\b|\bmich\b(?=.*\berinner)|\berinnern\b\W*$", " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,.;:!?-")
    t = re.sub(r"^(?:(?:doch|mal|noch|dann|wieder)\s+)+", "", t, flags=re.I)
    m = re.match(r"(?:daran,?\s+)?dass\s+(?:ich\s+)?(.+?)(?:\s+(?:muss|soll|sollte|will|möchte|wollte))?$", t, re.I)
    t = m.group(1) if m else re.sub(r"^daran\b,?\s*", "", t, flags=re.I)
    t = re.sub(r"^(?:(?:an|ans|zum|zur)\b\s*:?\s+|an:\s*)", "", t, flags=re.I)
    t = re.sub(r"^(?:den|die|das|dem|der|einen?|einem)\s+(?=\S)", "", t, flags=re.I).strip(" ,.;:!?-")
    return (t[:1].upper() + t[1:])[:MAX_TEXT]


def sagen(wann: datetime, jetzt: datetime) -> str:
    """ "heute um 18 Uhr", "am Freitag um 9:30 Uhr", "am 3. Februar um 9 Uhr"."""
    uhr = f"{wann.hour}:{wann.minute:02d} Uhr" if wann.minute else f"{wann.hour} Uhr"
    tage = (wann.date() - jetzt.date()).days
    tag = {0: "heute", 1: "morgen", 2: "übermorgen"}.get(tage) or (
        f"am {_TAGE[wann.weekday()].capitalize()}" if 0 < tage < 7 else
        f"am {wann.day}. {_MONATE[wann.month - 1].capitalize()}" + (f" {wann.year}" if wann.year != jetzt.year else ""))
    return f"{tag} um {uhr}"


def _zeile(e: dict, jetzt: datetime) -> str:
    wann = datetime.fromtimestamp(e["wann"], jetzt.tzinfo)
    if not e.get("wdh"):
        return f"{sagen(wann, jetzt)}: {e['text']}"
    uhr = sagen(wann, jetzt).split(" um ")[1]
    return f"{ {'täglich': 'jeden Tag', 'werktags': 'werktags'}.get(e['wdh'], 'jeden ' + e['wdh'].capitalize())} um {uhr}: {e['text']}"


# --- The conversation ------------------------------------------------------------
_rueckfragen: dict[str, tuple[float, str]] = {}     # channel -> (time, what to be reminded of)
# "Wie lange läuft der Timer noch?", "Stopp den Timer", "Timer aus"
_TIMER_REST = re.compile(r"\b(?:wie\s+(?:lange|viel)|wann)\b.*\b(?:timer|wecker)\b|\b(?:timer|wecker)\b.*\bnoch\b", re.I)
_TIMER_STOPP = re.compile(r"^(?:\W|bitte)*(?:(?:stopp?e?|beende|lösche?|brich|storniere?|schalte?)\b.*\b(?:timer|wecker)\b"
                          r"|(?:(?:den|alle)\s+)?(?:timer|wecker)\s+(?:\w+\s+){0,4}(?:stopp(?:en)?|aus|ausmachen|ausschalten|abbrechen|beenden|löschen)\W*$)", re.I)
# "8 Minuten Timer für die Nudeln" -> "Timer 8 Minuten für die Nudeln"
_DAUER_ZUERST = re.compile(rf"^((?:\W|bitte|einen?\b|stelle?\b|starte?\b|setze?\b|mir\b)*)({_Z}\s*-?\s*(?:sekunden?|minuten?|stunden?))\s*-?\s*timer\b", re.I)
_TIMER = re.compile(r"^\W*(?:(?:bitte|kannst du|stelle?|setze?|mache?|starte?)\s+)*(?:mir\s+)?(?:bitte\s+)?(?:einen?\s+|den\s+)?(timer|wecker)\b", re.I)


def antwort(text: str, kanal: str = "", jetzt: datetime | None = None) -> str | None:
    """The answer if the sentence is about reminders, otherwise None. ``kanal`` keeps the
    question "Wann?" of one device apart from the next."""
    satz = re.sub(r"\s+", " ", str(text or "")).strip()[:500]
    jetzt = jetzt or _jetzt()
    klein = satz.lower()
    gefragt = _rueckfragen.pop(kanal, None)
    if gefragt and time.time() - gefragt[0] < RUECKFRAGE_S and not erinnerungsbitte(satz):
        try:
            wann, rest, wdh = zeit_lesen(satz, jetzt)
        except ValueError as exc:
            _rueckfragen[kanal] = gefragt
            return f"{exc} Wann soll ich dich erinnern?"
        if wann and len(_inhalt(rest).split()) <= 1:       # only a time, nothing else
            return _stellen(gefragt[1], wann, wdh, jetzt)
    if _TIMER_STOPP.match(satz):
        return _timer_stoppen(satz, jetzt)
    if _TIMER_REST.search(satz) and not erinnerungsbitte(satz):
        return _timer_rest(jetzt)
    satz = _DAUER_ZUERST.sub(r"Timer \2 ", satz)
    timer = _TIMER.match(satz)
    if not timer and not erinnerungsbitte(satz):
        return None
    if re.search(r"\berinnerung(?:en)?\b", klein) and not re.search(r"\berinner(?:e|n|st)?\s+(?:du\s+)?mich\b", klein):
        if re.search(r"\b(?:lösch|streich|entfern|stornier|vergiss|brich)", klein):
            return _loeschen_satz(satz, jetzt)
        return _auflisten(jetzt)
    if timer:
        satz = satz[timer.end():]
        satz = re.sub(rf"^\s*(?:(?:auf|für|von|über|mit)\s+)?(?=(?:einer?\s+)?(?:{_Z}|halbe|viertel|dreiviertel|eineinhalb|anderthalb|zweieinhalb)\s*(?:sek|min|stund|std))", " in ", satz, flags=re.I)
    try:
        wann, rest, wdh = zeit_lesen(satz, jetzt)
    except ValueError as exc:
        return f"{exc} Ich habe nichts gespeichert."
    was = _inhalt(rest)
    wecken = bool(timer and timer.group(1).lower() == "wecker" or re.search(r"\bweck(?:e|en|st)?\b", klein))
    if timer:
        was = re.sub(r"^(?:für|wegen|namens)\s+(?:den|die|das|dem|der)?\s*", "", was, flags=re.I)
        was = was[:1].upper() + was[1:] or ("Timer" if not wecken else "Aufstehen")
    if wann is None:
        _rueckfragen[kanal] = (time.time(), was or "Erinnerung")
        return "Wann soll ich dich erinnern?"
    if timer and not wecken and wann - jetzt <= timedelta(hours=24) and not wdh:
        return _timer_stellen(was, wann, jetzt)
    fertig = _stellen(was or ("Aufstehen" if wecken else "Erinnerung"), wann, wdh, jetzt, klingelt=wecken)
    # The terminal rings (firmware 1.0.57). The phone's notification obeys its silent mode:
    # nobody should rely on that one to get up.
    return fertig + (" Am Handy kommt nur eine Mitteilung." if wecken else "")


def _eintragen(was: str, wann: datetime, wdh: str = "", **mehr) -> dict | None:
    """None if there are too many already."""
    eintrag = {"id": secrets.token_hex(6), "text": was, "wann": int(round(wann.timestamp())), "wdh": wdh, "erstellt": int(time.time()), **mehr}
    with _aendern() as d:
        if len(d["offen"]) >= MAX_OFFEN:
            return None
        d["offen"].append(eintrag)
    return eintrag


ZU_VIELE = "Es sind schon zu viele Erinnerungen offen. Lösche zuerst eine."


# --- Timers -------------------------------------------------------------------------
def _dauer(sekunden: float) -> str:
    """ "8 Minuten", "1 Stunde und 5 Minuten", "3 Minuten und 20 Sekunden"."""
    s = max(0, round(sekunden))
    teile = [(s // 3600, "Stunde"), (s % 3600 // 60, "Minute"), (s % 60 if s < 600 else 0, "Sekunde")]
    return " und ".join(f"{n} {wort}{'n' if n != 1 else ''}" for n, wort in teile if n) or "0 Sekunden"


def _timer_offen() -> list[dict]:
    return [e for e in offene() if e.get("timer")]


def _timer_stellen(was: str, wann: datetime, jetzt: datetime) -> str:
    if _eintragen(was, wann, timer=True, klingelt=True) is None:
        return ZU_VIELE
    name = "" if was == "Timer" else f" für {was}"
    return f"Timer{name} läuft: {_dauer((wann - jetzt).total_seconds())}." + _warnung(TIMER_DIENST)


def _timer_rest(jetzt: datetime) -> str:
    alle = _timer_offen()
    if not alle:
        return "Es läuft kein Timer."
    return " ".join(("Noch " if e["text"] == "Timer" else f"{e['text']}: noch ") + _dauer(e["wann"] - jetzt.timestamp()) + "." for e in alle[:5])


def _timer_stoppen(satz: str, jetzt: datetime) -> str:
    """The one that is running, the named one, or all. A sentence that names none of several asks back."""
    alle = [e for e in offene() if e.get("klingelt")]
    if not alle:
        return "Es läuft kein Timer."
    genannt = [e for e in alle if e["text"] not in ("Timer", "Aufstehen") and any(w[:5] in satz.lower() for w in re.findall(r"\w{4,}", e["text"].lower()))]
    weg = alle if len(alle) == 1 or re.search(r"\balle\b", satz, re.I) else genannt
    if not weg:
        return "Es laufen mehrere: " + ", ".join(e["text"] for e in alle[:5]) + ". Welchen soll ich stoppen? Oder sag „Stopp alle Timer“."
    for e in weg:
        loeschen(e["id"])
    return "Timer gestoppt." if len(weg) == 1 else f"{len(weg)} Timer gestoppt."


def laufende_timer(jetzt: float | None = None) -> list[dict]:
    """For the terminal, which rings by itself: seconds from now instead of a time of day, so
    its own clock does not matter. A repeating one gets a new id for every date: the terminal
    remembers ids that rang, and "Weck mich jeden Tag um 7" would ring on the first day only."""
    jetzt = jetzt or time.time()
    return [{"id": f"{e['id']}-{e['wann'] // 60:x}" if e.get("wdh") else e["id"], "in_s": max(0, int(round(e["wann"] - jetzt))), "text": e["text"][:40]}
            for e in offene() if e.get("klingelt") and e["wann"] - jetzt < TIMER_VORSCHAU_S][:5]


def _stellen(was: str, wann: datetime, wdh: str, jetzt: datetime, klingelt: bool = False) -> str:
    eintrag = _eintragen(was, wann, wdh, **({"klingelt": True} if klingelt else {}))
    if eintrag is None:
        return ZU_VIELE
    return f"Gut, ich erinnere dich {_zeile(eintrag, jetzt)}." + _warnung()


def _warnung(dienst: str = DIENST) -> str:
    """Say it now if the reminder could not arrive later."""
    try:
        import mitteilungen
        if not mitteilungen.einstellung(dienst)["aktiv"]:
            return f" Achtung: Mitteilungen für {'Timer' if dienst == TIMER_DIENST else 'Erinnerungen'} sind gerade ausgeschaltet."
    except Exception:  # noqa: BLE001 -- not available inside the chat container
        pass
    return ""


def offene() -> list[dict]:
    return sorted(_laden().get("offen", []), key=lambda e: e["wann"])


def _auflisten(jetzt: datetime) -> str:
    alle = offene()
    if not alle:
        return "Du hast keine offenen Erinnerungen."
    zeilen = [_zeile(e, jetzt) for e in alle[:10]]
    mehr = f" Und {len(alle) - 10} weitere." if len(alle) > 10 else ""
    return f"Du hast {len(alle)} offene Erinnerung{'en' if len(alle) != 1 else ''}: " + "; ".join(zeilen) + "." + mehr


def loeschen(erinnerung_id: str) -> bool:
    with _aendern() as d:
        vorher = len(d["offen"])
        d["offen"] = [e for e in d["offen"] if e["id"] != erinnerung_id]
        return len(d["offen"]) < vorher


def _loeschen_satz(satz: str, jetzt: datetime) -> str:
    alle = offene()
    if not alle:
        return "Du hast keine offenen Erinnerungen."
    if re.search(r"\balle\b", satz, re.I):
        if not re.search(r"\bwirklich\b", satz, re.I):
            return f"Das sind {len(alle)}. Sag „Lösch wirklich alle Erinnerungen“, dann sind sie weg."
        with _aendern() as d:
            d["offen"] = []
        return "Alle Erinnerungen sind gelöscht."
    was = re.sub(r"^.*?\berinnerung(?:en)?\b", "", satz, flags=re.I)
    try:
        wann, rest, _ = zeit_lesen(was, jetzt)
    except ValueError:
        wann, rest = None, was
    worte = {w for w in re.findall(r"\w{3,}", rest.lower()) if w not in ("den", "die", "das", "der", "dem", "von", "für", "mit", "wieder", "bitte")}
    # %I: "die um 9" means the one at 9 in the morning as well as at 21.
    treffer = [e for e in alle if (not worte or any(w[:5] in e["text"].lower() for w in worte))
               and (wann is None or datetime.fromtimestamp(e["wann"], jetzt.tzinfo).strftime("%I%M") == wann.strftime("%I%M"))]
    if not worte and wann is None and len(alle) > 1:
        return "Welche meinst du? " + _auflisten(jetzt)
    if not treffer:
        return "Diese Erinnerung finde ich nicht. " + _auflisten(jetzt)
    if len(treffer) > 1:
        return "Das passt auf mehrere: " + "; ".join(_zeile(e, jetzt) for e in treffer[:5]) + ". Welche soll weg?"
    loeschen(treffer[0]["id"])
    return f"Gelöscht: {_zeile(treffer[0], jetzt)}."


# --- Reporting -------------------------------------------------------------------
def faellige_melden() -> int:
    """Called every second by schleife(). An entry leaves the list only after it was
    delivered: a crash repeats a reminder rather than losing it."""
    import mitteilungen
    stempel = time.time()
    faellig = [e for e in offene() if e["wann"] <= stempel and e.get("versuch", 0) <= stempel - WIEDERHOLEN_S]
    for e in faellig:
        jetzt = _jetzt()
        wann = datetime.fromtimestamp(e["wann"], jetzt.tzinfo)
        spaet = f" (war fällig {sagen(wann, jetzt)})" if stempel - e["wann"] > SPAET_S and wann.date() == jetzt.date() else \
            f" (war fällig am {wann.day}.{wann.month}. um {wann:%H:%M} Uhr)" if stempel - e["wann"] > SPAET_S else ""
        dienst, titel, text = (TIMER_DIENST, "Timer abgelaufen", "Die Zeit ist um." if e["text"] == "Timer" else e["text"]) if e.get("timer") else (DIENST, "Erinnerung", e["text"])
        r = mitteilungen.senden(dienst, titel, text + spaet, url="/erinnerungen.html",
                                tag=f"zeiterinnerung:{e['id']}", urgency="high")
        angekommen = r.get("sent") or r.get("wartet") or r.get("aus")
        with _aendern() as d:
            for o in d["offen"]:
                if o["id"] != e["id"]:
                    continue
                if not angekommen and stempel - o["wann"] < AUFGEBEN_S:
                    o["versuch"] = stempel
                    break
                d["gemeldet"].append({"id": secrets.token_hex(6), "text": "Timer: " + o["text"] if o.get("timer") and o["text"] != "Timer" else o["text"], "wann": o["wann"]})
                if o.get("wdh"):
                    o.update(wann=int(_naechste(wann, o["wdh"], jetzt).timestamp()), versuch=0)
                else:
                    d["offen"].remove(o)
                break
            d["gemeldet"] = [g for g in d["gemeldet"] if stempel - g["wann"] < ANZEIGE_S or g["text"] == e["text"]][-20:]
    return len(faellig)


def schleife() -> None:
    """Background thread of the Job API. A thread of its own, so a slow push service or any other
    fault cannot delay a timer. The file is only read when it changed or something is due."""
    stand, naechste = None, 0.0
    while True:
        try:
            neu = DATEI.stat().st_mtime_ns if DATEI.exists() else 0
            if neu != stand or time.time() >= naechste:
                faellige_melden()
                stand = DATEI.stat().st_mtime_ns if DATEI.exists() else 0
                naechste = min([max(e["wann"], e.get("versuch", 0) + WIEDERHOLEN_S) for e in offene()], default=9e12)
        except Exception as exc:  # noqa: BLE001 -- the next second tries again
            sys.stderr.write(f"[erinnerungen] {type(exc).__name__}\n")
        time.sleep(TAKT_S)


def fuer_terminal(jetzt: float | None = None) -> list[dict]:
    """Reported reminders of the last hours for the Mnemo-Terminal, with their text: they were
    mostly set there, and who holds the unlocked device can ask for them anyway."""
    zone = _jetzt().tzinfo
    ab = (jetzt or time.time()) - ANZEIGE_S
    return [{"id": g["id"], "art": "erinnerung", "zeit": g["wann"],
             "text": f"{datetime.fromtimestamp(g['wann'], zone):%H:%M} {g['text']}"[:120]}
            for g in _laden().get("gemeldet", []) if g["wann"] >= ab]


def uebersicht() -> list[dict]:
    """For the page and the iPhone app: open reminders with their spoken time and, for the app's
    own alarms, the exact one. "klingelt" marks timers and "Weck mich um 7"."""
    jetzt = _jetzt()
    return [{"id": e["id"], "text": e["text"], "zeit": e["wann"], "timer": bool(e.get("timer")), "klingelt": bool(e.get("klingelt")),
             "wdh": e.get("wdh", ""), "wann": f"Timer, noch {_dauer(e['wann'] - jetzt.timestamp())}" if e.get("timer")
             else _zeile(e, jetzt).rsplit(": " + e["text"], 1)[0]} for e in offene()]


if __name__ == "__main__":       # try a sentence without saving: zeit_erinnerungen.py "morgen um 9"
    print(zeit_lesen(" ".join(sys.argv[1:]), _jetzt()))
