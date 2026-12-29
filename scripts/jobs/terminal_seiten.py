# =============================================================================
# terminal_seiten.py -- calendar, notes and reminder lists for the Mnemo-Terminal (ADR-0229)
# -----------------------------------------------------------------------------
# Calendar: read only, the next days from Home Assistant, cut to what fits the small
# screen. Notes: never written directly. They become a proposal like every change that
# comes from the terminal (ADR-0191/0213); the owner confirms it in the iPhone app and
# the Mac then creates the note in Apple Notes.
# Lists: those the iPhone app shares with the server (ADR-0173); adding and ticking off
# are proposals as well.
#
# Used by: job_api.py (/v1/terminal/termine, /notiz, /listen, /liste)
# Config:  config/mnemo/terminal-kalender.json, optional:
#          {"kalender": ["calendar.familie"], "tage": 14}
#          config/mnemo/terminal-listen.json, optional:
#          {"abhaken_ohne_ja": ["Einkaufen"]} -- lists the Mac changes by itself in which
#          the terminal may tick entries off all the same. The owner decides; default: none.
# State:   generated/terminal/notizen.json, listen.json (ids that already arrived, no content)
# =============================================================================
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CFG = REPO / "config" / "mnemo" / "terminal-kalender.json"
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"
CFG_LISTEN = REPO / "config" / "mnemo" / "terminal-listen.json"
BEKANNT = REPO / "generated" / "terminal" / "notizen.json"
BEKANNT_LISTEN = REPO / "generated" / "terminal" / "listen.json"
MAX_TERMINE = 60
MAX_NOTIZ = 2000
_KALENDER = re.compile(r"^calendar\.[a-z0-9_]{1,80}$")
_ID = re.compile(r"^[0-9A-Za-z-]{6,40}$")
_lock = threading.Lock()


class SeitenFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- calendar ----------------------------------------------------------------
def _konfig() -> tuple[list[str], int]:
    try:
        d = json.loads(CFG.read_text())
    except (OSError, ValueError):
        d = {}
    namen = [k for k in d.get("kalender") or ["calendar.familie"] if _KALENDER.match(str(k))]
    try:
        tage = min(31, max(1, int(d.get("tage", 14))))
    except (TypeError, ValueError):
        tage = 14
    return namen, tage


def _ha(pfad: str):
    req = urllib.request.Request(HA_URL + pfad, headers={"Authorization": f"Bearer {HA_TOKEN_DATEI.read_text().strip()}"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)


def _zeilen(ereignis: dict, von: dt.date, bis: dt.date) -> list[dict]:
    """One entry per day the event touches, so a holiday of a week shows on each day."""
    s, e = ereignis.get("start") or {}, ereignis.get("end") or {}
    kopf = {"titel": str(ereignis.get("summary") or "").strip()[:80], "ort": str(ereignis.get("location") or "").strip().replace("\n", ", ")[:60]}
    if "date" in s:                                       # all day; the end is the day after the last one
        tag = dt.date.fromisoformat(s["date"])
        letzter = dt.date.fromisoformat(e["date"]) - dt.timedelta(days=1) if "date" in e else tag
        uhr = lambda t: ("", "")
    else:
        a, b = dt.datetime.fromisoformat(s["dateTime"]).astimezone(), dt.datetime.fromisoformat(e.get("dateTime", s["dateTime"])).astimezone()
        tag = a.date()
        letzter = (b - dt.timedelta(seconds=1)).date() if b > a else tag
        uhr = lambda t: (a.strftime("%H:%M") if t == a.date() else "", b.strftime("%H:%M") if t == b.date() and b > a else "")
    aus = []
    t = max(tag, von)
    while t <= min(letzter, bis):
        v, z = uhr(t)
        aus.append({"tag": t.isoformat(), "von": v, "bis": z, **kopf})
        t += dt.timedelta(days=1)
    return aus


def termine(jetzt: dt.datetime | None = None, holen=None) -> dict:
    """{"stand": seconds, "termine": [{tag, von, bis, titel, ort}]}, sorted, today first."""
    jetzt = jetzt or dt.datetime.now().astimezone()
    namen, tage = _konfig()
    start = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
    q = urllib.parse.urlencode({"start": start.isoformat(), "end": (start + dt.timedelta(days=tage)).isoformat()})
    letzter = start.date() + dt.timedelta(days=tage - 1)
    aus = []
    for name in namen:
        try:
            alle = (holen or _ha)(f"/api/calendars/{name}?{q}")
        except (OSError, ValueError) as exc:              # HA down, no token, unknown calendar
            raise SeitenFehler("Kalender nicht erreichbar", 503) from exc
        for ereignis in alle:
            try:
                aus += _zeilen(ereignis, start.date(), letzter)
            except (KeyError, TypeError, ValueError):     # one odd event must not hide the others
                continue
    # The same event is often in more than one calendar.
    einmal = {(z["tag"], z["von"], z["titel"]): z for z in reversed(aus)}
    return {"stand": int(jetzt.timestamp()),
            "termine": sorted(einmal.values(), key=lambda z: (z["tag"], z["von"], z["titel"]))[:MAX_TERMINE]}


# --- notes -------------------------------------------------------------------
def _bekannt(datei: Path) -> list[str]:
    try:
        d = json.loads(datei.read_text())
        return [str(i) for i in d] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _einmal(datei: Path, kennung: str, tun) -> None:
    """Run `tun` unless this id already arrived. Only a success is remembered."""
    with _lock:
        ids = _bekannt(datei)
        if kennung in ids:
            return
        tun()
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_suffix(".tmp")
        tmp.write_text(json.dumps((ids + [kennung])[-300:]))
        os.replace(tmp, datei)


def notiz(body: dict, vorschlagen=None) -> str:
    """Queue the note as a proposal and return its id. The terminal repeats a note until it hears
    back, so an id that already arrived is only confirmed."""
    kennung, text = str(body.get("id") or ""), str(body.get("text") or "").strip()
    if not _ID.match(kennung):
        raise SeitenFehler("Kennung fehlt")
    if not text:
        raise SeitenFehler("Notiz ohne Inhalt")
    if len(text) > MAX_NOTIZ:
        raise SeitenFehler("Notiz ist zu lang", 413)
    if vorschlagen is None:
        import werkzeuge
        vorschlagen = lambda p: werkzeuge.ausfuehren("notiz_anlegen", p, "terminal")
    erste = text.splitlines()[0]
    titel = erste if len(erste) <= 60 else erste[:57].rsplit(" ", 1)[0] + " …"
    _einmal(BEKANNT, kennung, lambda: vorschlagen({"titel": titel, "text": text}))
    return kennung


# --- reminder lists ----------------------------------------------------------
MAX_LISTEN, MAX_JE_LISTE, MAX_TITEL = 12, 40, 100


def _sichtbar(quelle) -> dict:
    """Shopping has its own page on the terminal."""
    return {n: d for n, d in (quelle.listen() or {}).items() if str(n).strip().lower() != "einkaufen"}


def _nur_lesen(name: str, quelle) -> bool:
    """Lists the Mac changes without a "Ja" (ADR-0178): a lost terminal must not be able to change
    anything on its own."""
    return name in (quelle.mac_konfig().get("listen") or [])


def _abhaken_erlaubt(name: str) -> bool:
    """The owner allowed ticking off in this list although nobody is asked again."""
    try:
        d = json.loads(CFG_LISTEN.read_text())
        return isinstance(d, dict) and name in (d.get("abhaken_ohne_ja") or [])
    except (OSError, ValueError, TypeError):
        return False


def listen(quelle=None) -> dict:
    """{"listen": [{name, nur_lesen, hinzufuegen, eintraege: [title], wartet: [{titel, aktion}]}]}, open entries."""
    if quelle is None:
        import erinnerungen as quelle
    wartet = quelle.offene_aenderungen("alle")
    aus = []
    for name, daten in sorted(_sichtbar(quelle).items(), key=lambda p: str(p[0]).lower())[:MAX_LISTEN]:
        aus.append({"name": str(name)[:80], "nur_lesen": _nur_lesen(name, quelle) and not _abhaken_erlaubt(name), "hinzufuegen": not _nur_lesen(name, quelle),
                    "eintraege": [str(r.get("titel") or "").strip()[:MAX_TITEL] for r in daten.get("eintraege") or [] if not r.get("erledigt")][:MAX_JE_LISTE],
                    "wartet": [{"titel": str(w.get("titel") or "")[:MAX_TITEL], "aktion": w.get("aktion")} for w in wartet if w.get("liste") == name][:20]})
    return {"listen": aus}


def einkauf_wartet(name: str, quelle=None) -> list[dict]:
    """Proposals for the shopping list that still wait for the "Ja", for the shopping page."""
    if quelle is None:
        import erinnerungen as quelle
    return [{"titel": str(w.get("titel") or "")[:MAX_TITEL], "aktion": w.get("aktion")} for w in quelle.offene_aenderungen("alle") if w.get("liste") == name][:20]


def liste_aendern(body: dict, quelle=None) -> str:
    """Propose an entry or that one is done; the owner confirms it in the iPhone app."""
    if quelle is None:
        import erinnerungen as quelle
    kennung, name = str(body.get("id") or ""), str(body.get("liste") or "")
    titel, aktion = str(body.get("titel") or "").strip(), str(body.get("aktion") or "")
    if not _ID.match(kennung):
        raise SeitenFehler("Kennung fehlt")
    daten = (quelle.listen() or {}).get(name)             # the shopping list, too
    if daten is None:
        raise SeitenFehler("Diese Liste gibt es nicht", 404)
    if _nur_lesen(name, quelle) and not (aktion == "abhaken" and _abhaken_erlaubt(name)):
        raise SeitenFehler("Hier kannst du am Terminal nur abhaken" if _abhaken_erlaubt(name) else "Diese Liste ist am Terminal nur zum Lesen", 403)
    if not titel or len(titel) > 200 or aktion not in ("hinzufuegen", "abhaken"):
        raise SeitenFehler("Ungültige Änderung")
    if aktion == "abhaken":                               # the terminal may have got a shortened title
        alle = [str(r.get("titel") or "").strip() for r in daten.get("eintraege") or []]
        if titel not in alle and len(titel) >= 30:
            passend = {voll for voll in alle if voll.startswith(titel)}
            if len(passend) > 1:                          # never guess which one was meant
                raise SeitenFehler("Mehrere Einträge beginnen so, bitte in Apple Erinnerungen abhaken", 409)
            titel = next(iter(passend), titel)
    _einmal(BEKANNT_LISTEN, kennung, lambda: quelle.vorschlagen(name, titel, aktion))
    return kennung
