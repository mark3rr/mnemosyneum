# =============================================================================
# gedaechtnis.py -- the Mnemo-Terminal remembers earlier conversations (ADR-0219)
# -----------------------------------------------------------------------------
# "Was habe ich dich gestern gefragt?", "Weißt du noch, welches Buch du mir empfohlen
# hast?" and "Merk dir, dass …". Every question with its answer is kept; a question
# about the past finds the fitting ones by time and meaning, and the local language
# model answers from them -- and only from them.
#
# Privacy: this is the most personal data the terminal produces.
#   - only on this server: local embedding, local model, never the optional external one
#   - own database, 0600, gitignored; not in the knowledge base, not in any log
#   - "Vergiss das", "Vergiss alles über …", a switch and "delete all" on the page
#   - older than a year (or less, see tage) is deleted automatically
# Only a client with scope "terminal" gets here: a locked terminal remembers nothing.
#
# Storage: config/mnemo/gespraeche/ (gespraeche.db, einstellung.json)
# Used by: job_api.py (_ask_kurz, /v1/gedaechtnis for the page /erinnerungen.html)
# =============================================================================
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "gespraeche"
DB = ORDNER / "gespraeche.db"
EINSTELLUNG = ORDNER / "einstellung.json"

TAGE = 365                     # kept this long, unless changed on the page "Datenschutz"
MAX_ANTWORT = 1500             # of an answer; a read-out recipe needs no copy here
TREFFER = 8                    # turns the model sees for a question by meaning
TREFFER_ZEITRAUM = 25          # ... and for "worüber haben wir gestern gesprochen"
MIN_AEHNLICH = 0.45            # below, a turn has nothing to do with the question (bge-m3)
MIN_MERKSATZ = 0.50            # a noted fact is tried for ordinary questions from here on
NICHTS = "Daran erinnere ich mich nicht."

_lock = threading.Lock()


# --- Storage -----------------------------------------------------------------
def _db() -> sqlite3.Connection:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not DB.exists():
        os.close(os.open(DB, os.O_CREAT | os.O_WRONLY, 0o600))
    c = sqlite3.connect(DB, timeout=10)
    c.execute("PRAGMA secure_delete = ON")      # deleted means overwritten
    c.execute("CREATE TABLE IF NOT EXISTS zug (id INTEGER PRIMARY KEY, zeit REAL, art TEXT, frage TEXT, antwort TEXT, vektor BLOB)")
    return c


def _einstellung() -> dict:
    try:
        return json.loads(EINSTELLUNG.read_text())
    except (OSError, ValueError):
        return {}


def _einstellen(**neu) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    EINSTELLUNG.write_text(json.dumps({**_einstellung(), **neu}))


def aktiv() -> bool:
    return bool(_einstellung().get("aktiv", True))


def aktiv_setzen(an: bool) -> None:
    _einstellen(aktiv=bool(an))


def tage() -> int:
    return int(_einstellung().get("tage") or TAGE)


def _alte_loeschen(c: sqlite3.Connection) -> None:
    """What was noted with "Merk dir" stays until it is deleted."""
    c.execute("DELETE FROM zug WHERE zeit < ? AND art != 'gemerkt'", (time.time() - tage() * 86400,))


def tage_setzen(n: int) -> None:
    """Applies at once, not only with the next question."""
    _einstellen(tage=int(n))
    with _lock, closing(_db()) as c, c:
        _alte_loeschen(c)


def uebersicht() -> dict:
    with _lock, closing(_db()) as c:
        anzahl, seit = c.execute("SELECT count(*), min(zeit) FROM zug").fetchone()
        notizen = c.execute("SELECT id, frage FROM zug WHERE art = 'gemerkt' ORDER BY zeit DESC").fetchall()
    return {"aktiv": aktiv(), "anzahl": anzahl, "seit": seit, "tage": tage(), "gemerkt": [{"id": i, "text": f} for i, f in notizen]}


def loeschen(zug_id: int | None = None) -> int:
    """One entry, or everything."""
    with _lock, closing(_db()) as c, c:
        return c.execute("DELETE FROM zug" + (" WHERE id = ?" if zug_id is not None else ""), (zug_id,) if zug_id is not None else ()).rowcount


# --- Meaning ------------------------------------------------------------------
def _core():
    if str(REPO / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO / "scripts"))
    from rag import core
    return core


def _vektor(text: str):
    """Normalised embedding from the local model that also serves the knowledge search."""
    import numpy as np
    v = np.asarray(_core().embed([text])[0], dtype=np.float32)
    return v / (np.linalg.norm(v) or 1.0)


def merken(frage: str, antwort: str, art: str = "frage", warten: bool = False) -> None:
    """Keep one turn. The embedding runs in the background: nobody waits for it."""
    if not aktiv() or not frage.strip():
        return
    zeit = time.time()

    def speichern():
        try:
            vektor = _vektor(f"{frage}\n{antwort[:400]}").tobytes()
        except Exception:  # noqa: BLE001 -- still found by time
            vektor = None
        with _lock, closing(_db()) as c, c:
            c.execute("INSERT INTO zug (zeit, art, frage, antwort, vektor) VALUES (?, ?, ?, ?, ?)", (zeit, art, frage[:1000], antwort[:MAX_ANTWORT], vektor))
            _alte_loeschen(c)
    if warten:
        speichern()
    else:
        threading.Thread(target=speichern, daemon=True).start()


def _suchen(frage: str, von: float = 0, bis: float = 9e12, arten: tuple = ("frage", "gemerkt")) -> list[tuple[float, float, str, str]]:
    """(similarity, time, question, answer), best first."""
    import numpy as np
    with _lock, closing(_db()) as c:
        zeilen = c.execute(f"SELECT zeit, frage, antwort, vektor FROM zug WHERE zeit BETWEEN ? AND ? AND art IN ({','.join('?' * len(arten))})",
                           (von, bis, *arten)).fetchall()
    if not zeilen:
        return []
    ziel = _vektor(frage)
    return sorted(((float(np.frombuffer(v, dtype=np.float32) @ ziel) if v else 0.0, z, f, a) for z, f, a, v in zeilen), reverse=True)


# --- Which sentences are about the past -------------------------------------------
_MERKE = re.compile(r"^(?:\W|bitte|kannst du|nemo|mnemo)*(?:merk(?:e|en)? dir|behalte?|notiere? dir)\b(?:\s+bitte)?\s*[:,]?\s*(?:dass\s+)?(.{4,})$", re.I | re.S)
_VERGISS = re.compile(r"^(?:\W|bitte)*(?:vergiss|lösche?)\s+(?:(das|es|die letzte (?:frage|antwort)|das letzte)(?:\s+(?:bitte|wieder|gerade))*\W*$"
                      r"|(?:alles|das|was)\s+(?:über|zu|zum|zur|mit|von)\s+(.+?)\W*$|(alle|unsere)\s+(?:\w+\s+)?gespräche\W*$)", re.I)
_REDEN = r"(?:gesprochen|geredet|gefragt|gesagt|erzählt|besprochen|unterhalten|empfohlen|vorgeschlagen|geantwortet|erklärt|diskutiert|wissen woll\w+)"
_VERGANGEN = re.compile(rf"\berinnerst\s+du\s+dich\b|\bweißt\s+du\s+noch\b|\b(?:haben|hatten)\s+wir\b.*\b{_REDEN}\b|\b(?:habe?|hatte)\s+ich\s+(?:dich|dir)\b.*\b{_REDEN}\b"
                        rf"|\b(?:hast|hattest)\s+du\b.*\b(?:{_REDEN}|gemeint)\b|\b(?:wir|ich|du)\b.*\bletztes\s+mal\b|\b(?:unser\w*|letzte\w*|frühere\w*)\s+gespräche?\w*\b"
                        rf"|\bwas\s+(?:habe?|hatte)\s+ich\b.*\bgefragt\b|\bwas\s+(?:sollst|solltest)\s+du\s+dir\s+merken\b|\bdu\s+dir\b.*\bgemerkt\b", re.I)
_TAGE_NAMEN = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]


def zeitraum(satz: str, jetzt: datetime) -> tuple[float, float] | None:
    """ "gestern", "letzte Woche", "am Montag", "vor drei Tagen" as (from, to)."""
    s, heute = satz.lower(), jetzt.replace(hour=0, minute=0, second=0, microsecond=0)

    def tage(ab: int, anzahl: int = 1):
        von = heute - timedelta(days=ab)
        return von.timestamp(), (von + timedelta(days=anzahl)).timestamp()
    if re.search(r"\bvorgestern\b", s):
        return tage(2)
    if re.search(r"\bgestern\b", s):
        return tage(1)
    if re.search(r"\bvorhin\b|\bgerade eben\b", s):
        return (jetzt - timedelta(hours=12)).timestamp(), jetzt.timestamp()
    if re.search(r"\bheute\b", s):
        return tage(0)
    if re.search(r"\b(?:letzte|vergangene|vorige)\w*\s+woche\b", s):
        return tage(heute.weekday() + 7, 7)
    if re.search(r"\bdiese\w*\s+woche\b", s):
        return tage(heute.weekday(), 7)
    if re.search(r"\b(?:letzte|vergangene|vorige)\w*\s+monat\b", s):
        erster = heute.replace(day=1)
        return (erster - timedelta(days=1)).replace(day=1).timestamp(), erster.timestamp()
    m = re.search(r"\bvor\s+(\w+)\s+(tag|woche)", s)
    if m:
        zahlen = {"einem": 1, "einer": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7}
        n = int(m.group(1)) if m.group(1).isdigit() else zahlen.get(m.group(1))
        if n:
            return tage(n) if m.group(2) == "tag" else tage(n * 7 + 3, 7)
    m = re.search(r"\b(?:am|letzten)\s+(" + "|".join(_TAGE_NAMEN) + r")\b", s)
    if m:
        return tage((heute.weekday() - _TAGE_NAMEN.index(m.group(1))) % 7 or 7)
    return None


# --- Answering ---------------------------------------------------------------------
def _modell(regeln: str, notizen: str, frage: str) -> str:
    """The local chat model, never the external one, with the settings it is loaded with."""
    import requests
    core = _core()
    r = requests.post(f"{core.OLLAMA_URL}/api/chat", timeout=60, json={
        "model": core.ANSWER_MODEL, "think": False, "stream": False,
        "messages": [{"role": "system", "content": f"{regeln}\n\n{notizen}"}, {"role": "user", "content": frage}],
        "options": {"num_ctx": core.ANSWER_NUM_CTX, "num_predict": 300, "temperature": 0.1}})
    r.raise_for_status()
    return re.sub(r"[*_`#]", "", r.json()["message"]["content"] or "").strip()


def _notizzettel(zuege: list, jetzt: datetime) -> str:
    """The found turns in order of time, in words the model cannot mix up."""
    aus = []
    for _, zeit, frage, antwort in sorted(zuege, key=lambda z: z[1]):
        wann = datetime.fromtimestamp(zeit, jetzt.tzinfo)
        kopf = f"[{_TAGE_NAMEN[wann.weekday()].capitalize()}, {wann:%d.%m.%Y, %H:%M} Uhr]"
        aus.append(f"{kopf}\nDer Nutzer sagte: {frage}\n" + (f"Du hast geantwortet: {antwort[:700]}" if antwort else "Das solltest du dir merken."))
    return "\n\n".join(aus)[-12000:]


def _rueckblick(frage: str, jetzt: datetime) -> str:
    spanne = zeitraum(frage, jetzt)
    treffer = _suchen(frage, *(spanne or ()))
    if spanne:
        # "Worüber haben wir gestern gesprochen?" wants the day, not a similar sentence.
        nah = [z for z in treffer if z[0] >= MIN_AEHNLICH + 0.1]
        treffer = nah[:TREFFER] if nah and len(treffer) > TREFFER_ZEITRAUM else sorted(treffer, key=lambda z: z[1])[-TREFFER_ZEITRAUM:]
    else:
        ueberblick = re.search(r"\bletztes\s+mal\b|\bletzte\w*\s+gespräch", frage, re.I)
        treffer = sorted(treffer, key=lambda z: z[1])[-TREFFER:] if ueberblick else [z for z in treffer if z[0] >= MIN_AEHNLICH][:TREFFER]
    if not treffer:
        return "Aus dieser Zeit habe ich kein Gespräch gespeichert." if spanne else NICHTS
    regeln = (f"Du bist Mnemo und beantwortest eine Frage zu früheren Gesprächen mit dem Nutzer. Jetzt ist {_TAGE_NAMEN[jetzt.weekday()].capitalize()}, "
              f"{jetzt:%d.%m.%Y, %H:%M} Uhr. Nutze ausschließlich die Mitschrift unten und erfinde nichts. Unterscheide, was der Nutzer sagte und was du "
              f"geantwortet hast. Sprich den Nutzer mit du an, höchstens fünf kurze Sätze, ohne Aufzählungszeichen. Fragt er allgemein, worum es ging, nenne kurz jedes Thema. Steht die Antwort nicht in der "
              f"Mitschrift, sage genau: {NICHTS}\n\nMitschrift:")
    return _modell(regeln, _notizzettel(treffer, jetzt), frage) or NICHTS


def antwort(text: str, jetzt: datetime | None = None) -> str | None:
    """The answer if the sentence is about earlier conversations or something to keep in mind."""
    satz = str(text or "").strip()[:1000]
    jetzt = jetzt or datetime.now().astimezone()
    m = _MERKE.match(satz)
    if m:
        if not aktiv():
            return "Mein Gedächtnis ist gerade ausgeschaltet. Einschalten kannst du es im Dashboard unter Erinnerungen."
        inhalt = m.group(1).strip().rstrip(".")
        merken(inhalt, "", art="gemerkt", warten=True)
        return "Das habe ich mir gemerkt."
    m = _VERGISS.match(satz)
    if m:
        return _vergessen(m)
    if not _VERGANGEN.search(satz):
        return None
    try:
        return _rueckblick(satz, jetzt)
    except Exception as exc:  # noqa: BLE001 -- the device should never see a stack trace
        sys.stderr.write(f"[gedaechtnis] {type(exc).__name__}\n")
        return "Ich komme gerade nicht an mein Gedächtnis."


def letzten_verwerfen() -> None:
    """The question before was misheard ("Nein, ich meinte …"): do not keep it."""
    with _lock, closing(_db()) as c, c:
        c.execute("DELETE FROM zug WHERE id = (SELECT id FROM zug WHERE zeit > ? ORDER BY zeit DESC LIMIT 1) AND art = 'frage'", (time.time() - 600,))


def _vergessen(m: re.Match) -> str:
    if m.group(3):
        return "Alles löschen kannst du im Dashboard unter Erinnerungen."
    with _lock, closing(_db()) as c, c:
        if m.group(1):
            weg = c.execute("DELETE FROM zug WHERE id = (SELECT id FROM zug ORDER BY zeit DESC LIMIT 1)").rowcount
            return "Vergessen." if weg else "Da ist nichts, was ich vergessen könnte."
        wort = re.sub(r"^(?:den|die|das|dem|der|mein\w*)\s+", "", m.group(2).strip(), flags=re.I)
        muster = "%" + re.sub(r"([%_\\])", r"\\\1", wort) + "%"
        weg = c.execute("DELETE FROM zug WHERE frage LIKE ? ESCAPE '\\' OR antwort LIKE ? ESCAPE '\\'", (muster, muster)).rowcount
    return f"Vergessen, {weg} {'Eintrag' if weg == 1 else 'Einträge'} zu {wort}." if weg else f"Zu {wort} habe ich nichts gespeichert."


def aus_merksaetzen(frage: str) -> str | None:
    """An ordinary question that a noted fact answers ("Wo steht mein Auto?"). None if not."""
    try:
        treffer = [z for z in _suchen(frage, arten=("gemerkt",)) if z[0] >= MIN_MERKSATZ][:5]
        if not treffer:
            return None
        jetzt = datetime.now().astimezone()
        a = _modell("Der Nutzer hat dich früher gebeten, dir die Notizen unten zu merken. Beantworten sie seine Frage eindeutig, antworte in einem kurzen "
                    "Satz und sprich ihn mit du an. Sonst antworte nur mit dem Wort UNBEKANNT.\n\nNotizen:", _notizzettel(treffer, jetzt), frage)
        return None if not a or "UNBEKANNT" in a.upper() else a
    except Exception as exc:  # noqa: BLE001 -- then it is answered like any other question
        sys.stderr.write(f"[gedaechtnis] {type(exc).__name__}\n")
        return None
