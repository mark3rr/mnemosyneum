"""Bring music bought in the iTunes Store into the own collection, piece by piece (ADR-0224).

Why: the archive holds hundreds of songs bought years ago as copy-protected .m4p files, which
Navidrome cannot read. Apple hands purchases out again, a part of them without protection, but
only to a Mac signed in with the buyer's account. So the Mac app fetches the songs and this module does
the rest: it keeps the list, skips what is already there, checks every file and files it.

Called by: mac_agent.py (when is the next package due), job_api.py (routes /v1/mac/musik...).
  liste()  the app reports the purchases in the Music app -> which ones to fetch now
  datei()  one downloaded song -> check, file, link for Navidrome
  fehler() a song the Mac could not get
The contract with the app is in docs/architecture/MAC-AGENT.md.

Copy protection is respected: a protected file is refused, never converted. Music from a
subscription is not a purchase and stays out (the app reports purchases only).

State: config/mnemo/mac-agent/musik.json (not in Git, not in the package). Titles are the
owner's data: they appear in the project workshop for administrators and in no log.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from sprache import t

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
ZUSTAND = REPO / "config" / "mnemo" / "mac-agent" / "musik.json"
NAVIDROME = "navidrome"            # its mounts say where the music lies on this installation
IMPORT_ORDNER = "Mnemosyneum-Import"
PAKET = 20                         # songs per job: a closed lid loses little, the Mac stays usable
PAUSE = 5 * 60                     # seconds between two packages
PAUSE_NACH_FEHLER = 6 * 3600       # a failed job needs a person or time, not a repetition
NEUE_KAEUFE = 7 * 86400            # with nothing left to do: look for new purchases this often
HAENGT = 45 * 60                   # a job without any sign of life for this long is given up
MAX_LIEDER = 20_000
MAX_DATEI = 400 * 1024 * 1024      # a long mix without compression loss; anything above is no song
MIN_FREI = 5 * 10 ** 9             # bytes that must stay free on the music disk
MAX_VERSUCHE = 3
DAUER_TOLERANZ = 3                 # seconds; a remix with the same title differs by more

OFFEN, IMPORTIERT, VORHANDEN = "offen", "importiert", "vorhanden"
GESCHUETZT, NICHT_ERHAELTLICH, FEHLER = "geschuetzt", "nicht_erhaeltlich", "fehler"
# Reasons of the app that end it. Apple hands out many purchases of the years before 2009 with
# their copy protection again (17 of the first 20, 2026-12-28); asking again changes nothing.
ENDGUELTIG = {"nicht_erhaeltlich": NICHT_ERHAELTLICH, "lokal_geschuetzt": GESCHUETZT}
_ENDUNGEN = {"aac": ".m4a", "alac": ".m4a", "mp3": ".mp3"}
_ID = re.compile(r"^[0-9A-Fa-f]{8,32}$")

_lock = threading.RLock()


class MusikFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- State file --------------------------------------------------------------
def _laden() -> dict:
    try:
        return json.loads(ZUSTAND.read_text())
    except (OSError, ValueError):
        return {"aktiv": False, "lieder": {}}


def _speichern(daten: dict) -> None:
    ZUSTAND.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = ZUSTAND.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1))
    tmp.chmod(0o600)
    tmp.replace(ZUSTAND)


# --- Where the music lies --------------------------------------------------------
def _orte() -> dict:
    """Folders on this server behind Navidrome's mounts: {"/music": ..., "/music-source": ..., "/data": ...}."""
    r = subprocess.run(["docker", "inspect", NAVIDROME, "--format",
                        "{{range .Mounts}}{{.Destination}}\t{{.Source}}\n{{end}}"], capture_output=True, text=True, timeout=10)
    orte = dict(z.split("\t", 1) for z in r.stdout.splitlines() if "\t" in z)
    if "/music" not in orte:
        raise MusikFehler(t("Navidrome ist nicht eingerichtet", "Navidrome is not set up"), 503)
    return orte


# --- Duplicates ---------------------------------------------------------------------
def _glatt(text: str) -> str:
    """For comparing: without case, punctuation and guests. "(Remix)" stays, it is another song."""
    text = re.sub(r"[(\[]\s*(?:feat|ft|with|mit)\b[^)\]]*[)\]]|\s(?:feat|ft)\.?\s.*$", "", str(text).lower())
    return re.sub(r"[\W_]+", "", text)


def _gleicher_kuenstler(a: str, b: str) -> bool:
    a, b = _glatt(a), _glatt(b)
    return a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))      # "Queen" / "Queen & David Bowie"


def _bestand(orte: dict) -> dict[str, list]:
    """{title: [(artist, seconds)]} of what Navidrome already plays."""
    bestand: dict[str, list] = {}
    datei = Path(orte.get("/data", "")) / "navidrome.db"
    if datei.is_file():
        with sqlite3.connect(f"file:{datei}?mode=ro", uri=True, timeout=10) as db:
            for titel, kuenstler, dauer in db.execute("SELECT title, artist, duration FROM media_file WHERE missing = 0"):
                bestand.setdefault(_glatt(titel), []).append((kuenstler or "", dauer or 0))
    return bestand


def _ist_da(lied: dict, bestand: dict) -> bool:
    return any(_gleicher_kuenstler(lied["kuenstler"], k) and (not lied["dauer"] or not d or abs(lied["dauer"] - d) <= DAUER_TOLERANZ)
               for k, d in bestand.get(_glatt(lied["titel"]), []))


def _bestand_mit_importen(daten: dict, orte: dict) -> dict:
    """Navidrome reads new files once an hour; what was filed since then counts as well."""
    bestand = _bestand(orte)
    for lied in daten["lieder"].values():
        if lied["status"] == IMPORTIERT:
            bestand.setdefault(_glatt(lied["titel"]), []).append((lied["kuenstler"], lied["dauer"]))
    return bestand


# --- For the Mac app -----------------------------------------------------------------
def liste(lieder: list) -> dict:
    """All purchases known to the Music app -> the ids of the next package.
    A purchase that is gone from the list keeps its result; nothing is ever deleted."""
    if not isinstance(lieder, list) or len(lieder) > MAX_LIEDER:
        raise MusikFehler(t("Ungültige Liste", "invalid list"))
    orte = _orte()
    with _lock:
        daten = _laden()
        if not daten["aktiv"]:
            raise MusikFehler(t("Gekaufte Musik laden ist ausgeschaltet", "fetching purchased music is switched off"), 409)
        for l in lieder:
            kennung = str((l or {}).get("id", ""))
            if not _ID.match(kennung) or not str(l.get("titel", "")).strip():
                continue
            neu = {"titel": str(l["titel"])[:300], "kuenstler": str(l.get("kuenstler") or "")[:300], "album": str(l.get("album") or "")[:300],
                   "dauer": round(float(l.get("dauer") or 0)), "nr": int(l.get("nr") or 0), "cd": int(l.get("cd") or 0)}
            daten["lieder"].setdefault(kennung, {"status": OFFEN, "versuche": 0}).update(neu)
        bestand = _bestand_mit_importen(daten, orte)
        paket = []
        for kennung, lied in daten["lieder"].items():
            if lied["status"] != OFFEN:
                continue
            if _ist_da(lied, bestand):
                lied.update(status=VORHANDEN, zeit=time.time())
            elif len(paket) < PAKET:
                paket.append(kennung)
        daten.update(gelistet=time.time(), aktivitaet=time.time())
        if paket:                                    # a new round deserves a new message at its end
            daten["fertig_gemeldet"] = False
        _speichern(daten)
    return {"laden": paket}


def fehler(kennung: str, grund: str) -> dict:
    """The Mac could not get this song. Still protected and no longer available are final, anything
    else is tried again."""
    with _lock:
        daten = _laden()
        lied = _lied(daten, kennung)
        lied["versuche"] += 1
        if grund in ENDGUELTIG:
            lied["status"] = ENDGUELTIG[grund]
        elif lied["versuche"] >= MAX_VERSUCHE:
            lied["status"] = FEHLER
        lied["zeit"] = daten["aktivitaet"] = time.time()
        _speichern(daten)
        return {"status": lied["status"]}


def _lied(daten: dict, kennung: str) -> dict:
    lied = daten["lieder"].get(kennung)
    if not lied:
        raise MusikFehler(t("Unbekanntes Lied", "unknown song"), 404)
    return lied


def datei(kennung: str, lesen, groesse: int) -> dict:
    """Take one song (lesen(n) returns up to n bytes), check it and file it."""
    with _lock:
        daten = _laden()
        if not daten["aktiv"]:
            raise MusikFehler(t("Gekaufte Musik laden ist ausgeschaltet", "fetching purchased music is switched off"), 409)
        lied = _lied(daten, kennung)
        if lied["status"] != OFFEN:                  # sent twice after a broken connection
            return {"status": lied["status"]}
    if not 0 < groesse <= MAX_DATEI:
        raise MusikFehler(t("Datei zu groß", "file too large"), 413)
    orte = _orte()
    quelle = Path(orte.get("/music-source") or orte["/music"])
    if shutil.disk_usage(quelle).free < MIN_FREI + groesse:
        raise MusikFehler(t("Zu wenig Platz auf der Musik-Festplatte", "not enough space on the music disk"), 507)
    # Same disk as the target, so filing is a rename: no half a song ever appears in the collection.
    with tempfile.TemporaryDirectory(prefix=".mnemo-import-", dir=quelle) as ordner:
        eingang = Path(ordner) / "lied"
        with eingang.open("wb") as ziel:
            rest = groesse
            while rest:
                stueck = lesen(min(rest, 1024 * 1024))
                if not stueck:
                    raise MusikFehler(t("Übertragung abgebrochen", "transfer broke off"))
                ziel.write(stueck)
                rest -= len(stueck)
        status, endung, dauer = _pruefen(eingang)
        with _lock:
            daten = _laden()
            lied = _lied(daten, kennung)
            if status == IMPORTIERT:
                lied["dauer"] = dauer or lied["dauer"]
                if _ist_da(lied, _bestand_mit_importen(daten, orte)):
                    status = VORHANDEN
                else:
                    lied["datei"] = _einsortieren(eingang, lied, endung, orte)
            if status == FEHLER:                     # maybe broken on the way: try again later
                lied["versuche"] += 1
                status = FEHLER if lied["versuche"] >= MAX_VERSUCHE else OFFEN
            lied["status"] = status
            lied["zeit"] = daten["aktivitaet"] = time.time()
            _speichern(daten)
    return {"status": status}


# --- Checking and filing ------------------------------------------------------------------
def _pruefen(pfad: Path) -> tuple[str, str, int]:
    """(status, file ending, seconds). Unprotected and really playable, or not taken."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=codec_name,codec_tag_string:format=duration", "-of", "json", str(pfad)],
                       capture_output=True, text=True, timeout=60)
    try:
        angaben = json.loads(r.stdout)
        spur = angaben["streams"][0]
        dauer = round(float(angaben["format"].get("duration") or 0))
    except (ValueError, KeyError, IndexError):
        return FEHLER, "", 0
    if spur.get("codec_tag_string") in ("drms", "enca"):
        return GESCHUETZT, "", dauer
    endung = _ENDUNGEN.get(spur.get("codec_name", ""))
    if not endung or dauer < 1:
        return FEHLER, "", dauer
    probe = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(pfad), "-map", "0:a:0", "-f", "null", "-"],
                           capture_output=True, timeout=300)
    return (IMPORTIERT if probe.returncode == 0 else FEHLER), endung, dauer


def _name(text: str, sonst: str) -> str:
    """A file name that also works over the network share (Mac, Windows): no path, no dots in front."""
    text = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", text).strip(" .")[:120].strip(" .")
    return text or sonst


def _einsortieren(eingang: Path, lied: dict, endung: str, orte: dict) -> str:
    """Move into <music>/Mnemosyneum-Import/<artist>/<album>/ and make it visible for Navidrome.
    Returns the path below the import folder."""
    nummer = (f"{lied['cd']}-" if lied["cd"] > 1 else "") + (f"{lied['nr']:02d} " if lied["nr"] else "")
    ordner = Path(_name(lied["kuenstler"], "Unbekannt")) / _name(lied["album"], "Einzelne Lieder")
    stamm = nummer + _name(lied["titel"], "Lied")
    getrennt = "/music-source" in orte               # Navidrome sees links in /music to files in /music-source
    quelle = Path(orte["/music-source"] if getrennt else orte["/music"])
    basis = quelle / IMPORT_ORDNER
    besitzer = quelle.stat()
    _ordner_anlegen(basis, ordner, besitzer)
    ziel, n = basis / ordner / f"{stamm}{endung}", 2
    while ziel.exists():
        ziel, n = basis / ordner / f"{stamm} ({n}){endung}", n + 1
    os.chown(eingang, besitzer.st_uid, besitzer.st_gid)
    eingang.chmod(0o664)
    eingang.rename(ziel)
    relativ = ziel.relative_to(basis)
    if getrennt:
        link = Path(orte["/music"]) / relativ
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists() and not link.is_symlink():
            link.symlink_to(Path("/music-source") / IMPORT_ORDNER / relativ)
    return str(relativ)


def _ordner_anlegen(basis: Path, ordner: Path, besitzer: os.stat_result) -> None:
    """Like the music folder itself, so the owner can tidy up over the network share."""
    for pfad in (basis, basis / ordner.parts[0], basis / ordner):
        if not pfad.exists():
            pfad.mkdir()
            os.chown(pfad, besitzer.st_uid, besitzer.st_gid)
            pfad.chmod(0o2775)


# --- When is the next package due (mac_agent) ------------------------------------------------
def faellig(letzter: dict | None) -> bool:
    """letzter: the latest job of this tool, or None. True when another one should be queued."""
    daten = _laden()
    if not daten["aktiv"]:
        return False
    if not letzter:
        return True
    pause = PAUSE if letzter["status"] == "fertig" else PAUSE_NACH_FEHLER
    if time.time() - (letzter.get("fertig") or letzter["angelegt"]) < pause:
        return False
    offen = any(l["status"] == OFFEN for l in daten["lieder"].values())
    return offen or time.time() - daten.get("gelistet", 0) > NEUE_KAEUFE


def haengt(auftrag: dict) -> bool:
    """A running job without a sign of life (lid closed, app quit in the middle)."""
    return time.time() - max(auftrag.get("abgeholt") or 0, _laden().get("aktivitaet", 0)) > HAENGT


def fertig_text() -> tuple[str, str] | None:
    """Title and text of the message when the last open song is done; once per round."""
    with _lock:
        daten = _laden()
        zahlen = _zaehlen(daten)
        if zahlen[OFFEN]:
            daten["fertig_gemeldet"] = False
        elif zahlen[IMPORTIERT] and not daten.get("fertig_gemeldet"):
            daten["fertig_gemeldet"] = True
            _speichern(daten)
            return (t("Deine gekaufte Musik ist da", "Your purchased music is here"),
                    t(f"{zahlen[IMPORTIERT]} neu, {zahlen[VORHANDEN]} waren schon da.", f"{zahlen[IMPORTIERT]} new, {zahlen[VORHANDEN]} were already there.")
                    + (t(f" {zahlen[GESCHUETZT]} gibt Apple nur mit Kopierschutz heraus.", f" Apple only hands out {zahlen[GESCHUETZT]} with copy protection.") if zahlen[GESCHUETZT] else ""))
        _speichern(daten)
        return None


# --- For the project workshop ------------------------------------------------------------------------
def _zaehlen(daten: dict) -> dict:
    zahlen = dict.fromkeys((OFFEN, IMPORTIERT, VORHANDEN, GESCHUETZT, NICHT_ERHAELTLICH, FEHLER), 0)
    for lied in daten["lieder"].values():
        zahlen[lied["status"]] += 1
    return zahlen


def uebersicht() -> dict:
    daten = _laden()
    problem = [{"titel": l["titel"], "kuenstler": l["kuenstler"], "status": l["status"]}
               for l in daten["lieder"].values() if l["status"] in (GESCHUETZT, NICHT_ERHAELTLICH, FEHLER)]
    return {"aktiv": daten["aktiv"], "gesamt": len(daten["lieder"]), "zahlen": _zaehlen(daten),
            "gelistet": daten.get("gelistet"), "probleme": sorted(problem, key=lambda l: (l["kuenstler"].lower(), l["titel"].lower()))[:500]}


def einstellen(aktiv: bool, nochmal: bool = False) -> dict:
    """Switch on or off; nochmal: try the failed and unavailable ones again."""
    with _lock:
        daten = _laden()
        daten["aktiv"] = bool(aktiv)
        if nochmal:
            for lied in daten["lieder"].values():
                if lied["status"] in (GESCHUETZT, NICHT_ERHAELTLICH, FEHLER):
                    lied.update(status=OFFEN, versuche=0)
        _speichern(daten)
    return uebersicht()
