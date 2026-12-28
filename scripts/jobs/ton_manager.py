"""Sound library (ADR-0225): cut sounds out of videos, podcasts, streams and files, keep them
with properties, description and source, find and play them -- also by voice.

Used by job_api.py (/v1/ton...), page /tonbibliothek.html. Home Assistant asks finden() for
"Spiel den Ruf eines Raben" (custom component, ton.py).

Two places, strictly apart:
  WORK     /var/lib/mnemo-ton/<id>/  what was opened, foreign content. Only ton_worker.py reads
           it, in a sandbox without access to anything else; deleted one day after last use.
  LIBRARY  <storage>/Tonbibliothek/  the owner's own clips as MP3 with readable names, plus the
           index .tonbibliothek.json. Source and description are in the MP3 tags as well.
Neither is part of the knowledge base, of Git or of the installation package.
"""
from __future__ import annotations

import hmac
import http.client
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import studio_manager
import wissen_manager
import wissen_worker
from sprache import t

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
WORKER = Path(__file__).with_name("ton_worker.py")
TEXT_WORKER = Path(__file__).with_name("ton_text.py")
ARBEIT = Path("/var/lib/mnemo-ton")
BENUTZER = "mnemo-transkript"      # unprivileged, already has the speech recognition model
# Models, fetched by scripts/ton-einrichten.sh. Without the large one (or a graphics card) the
# small one of the transcript service is used on the processor.
MODELLE = Path("/var/lib/mnemo-transkript")
MODELL_GPU = MODELLE / "modelle/whisper-turbo"
MODELL_STIMMEN = MODELLE / "modelle/stimmen.onnx"
GPU_IMAGE = "mnemo/whisper-gpu:local"     # the container of the voice assistant, used without a network
MAX_TEXT_GPU, MAX_TEXT_CPU = 4 * 3600, 75 * 60      # seconds of sound; longer recordings stay without text
ORDNER = "Tonbibliothek"
INDEX = ".tonbibliothek.json"
HALTBAR = 24 * 3600                # seconds after the last use until opened material is deleted
MAX_ARBEITEN = 8                   # opened at the same time; each may be some hundred MB
MAX_HOCHLADEN = 700 * 1024 * 1024
MIN_FREI = 5 * 10 ** 9
MAX_AUSSCHNITT = 15 * 60           # seconds; a library of sounds, not of whole programmes
MIN_AUSSCHNITT = 0.1
MAX_AUFNAHME = 60 * 60
# In the house and between services only: foreign addresses must not lead back here.
PRIVATE_NETZE = ("10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 169.254.0.0/16 127.0.0.0/8 "
                 "::1/128 fc00::/7 fe80::/10")
ARTEN = {"geraeusch": ("Geräusch", "Sound"), "tier": ("Tier", "Animal"), "sprache": ("Sprache", "Speech"),
         "musik": ("Musik", "Music"), "atmo": ("Atmosphäre", "Ambience")}
FEHLERTEXT = {
    "drm": ("Dieser Ton ist kopiergeschützt.", "This sound is copy-protected."),
    "nicht_ladbar": ("Davon ließ sich kein Ton laden: nicht erreichbar, zu lang oder zu groß.", "No sound could be loaded: not reachable, too long or too large."),
    "stream": ("Der Stream liefert keinen Ton.", "The stream delivers no sound."),
    "kein_ton": ("In dieser Datei ist kein lesbarer Ton.", "There is no readable sound in this file."),
    "zeit": ("Das hat zu lange gedauert.", "That took too long."),
    "unbekannt": ("Der Ton ließ sich nicht verarbeiten.", "The sound could not be processed."),
}
_ID = re.compile(r"^[0-9a-f]{16}$")

_lock = threading.RLock()


class TonFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- Opening: what kind of address is it? --------------------------------------------------
def pruefen(url: str) -> dict:
    """{"art": "medium" | "strom" | "folgen" | "drm", ...} for the page."""
    url = str(url or "").strip()
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise TonFehler(t("Bitte eine Adresse mit https:// angeben", "please give an address with https://"))
    if not wissen_worker._public(url):
        raise TonFehler(t("Diese Adresse ist nicht erreichbar oder liegt im Heimnetz", "this address is not reachable or inside the home network"))
    if direkt := _direkt(url):
        return direkt
    v = wissen_manager.preview(url)
    if v["type"] == "drm":
        return {"art": "drm", "vorschlag": v.get("vorschlag")}
    if v["type"] == "feed":
        return {"art": "folgen", "titel": v.get("title"), "von": v.get("author"),
                "folgen": [{"titel": f.get("title"), "adresse": f["url"], "datum": (f.get("published") or "")[:16]} for f in v["episodes"]]}
    if v["type"] == "media":
        return {"art": "medium" if v.get("duration_s") else "strom", "titel": v.get("title"), "von": v.get("uploader"), "dauer": v.get("duration_s")}
    raise TonFehler(t("Auf dieser Seite habe ich keinen Ton gefunden", "I found no sound on this page"))


def _direkt(url: str) -> dict | None:
    """An address that is the sound itself: a file, or a radio stream. A stream never ends, so
    it is recorded instead of downloaded; it gives itself away by an audio type without a
    length, or by its station name."""
    try:
        anfrage = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Mnemosyneum)", "Icy-MetaData": "1"})
        with wissen_worker._opener.open(anfrage, timeout=15) as r:
            art = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            name = r.headers.get("icy-name")
            if art in ("audio/x-mpegurl", "audio/mpegurl", "audio/x-scpls") and "#EXT-X" not in (liste := r.read(20_000).decode("utf-8", "replace")):
                ziel = re.search(r"https?://\S+", liste)      # a playlist file with the address of the station
                return pruefen(ziel.group(0)) if ziel and ziel.group(0) != url else None
            if name or (art.startswith(("audio/", "application/ogg")) and not r.headers.get("Content-Length")):
                return {"art": "strom", "titel": name or urllib.parse.urlsplit(url).hostname, "von": None, "dauer": None}
            if art.startswith(("audio/", "video/", "application/ogg")):
                name = Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).stem
                return {"art": "medium", "titel": name.replace("_", " "), "von": urllib.parse.urlsplit(url).hostname, "dauer": None}
    except http.client.BadStatusLine as e:                    # old stations answer "ICY 200 OK"
        if str(e).startswith("ICY"):
            return {"art": "strom", "titel": urllib.parse.urlsplit(url).hostname, "von": None, "dauer": None}
    except (OSError, ValueError, http.client.HTTPException):
        pass                                                  # the general recognition decides
    return None


# --- Work folders -------------------------------------------------------------------------------
def _ordner(kennung: str) -> Path:
    if not _ID.match(kennung or "") or not (ARBEIT / kennung).is_dir():
        raise TonFehler(t("Diese Aufnahme gibt es nicht mehr. Öffne sie noch einmal.", "this recording is gone, please open it again"), 404)
    return ARBEIT / kennung


def _lesen(pfad: Path, sonst):
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return sonst


def _neu(angaben: dict) -> tuple[str, Path]:
    aufraeumen()
    ARBEIT.mkdir(mode=0o711, parents=True, exist_ok=True)
    if len([p for p in ARBEIT.iterdir() if p.is_dir()]) >= MAX_ARBEITEN:
        raise TonFehler(t("Es ist schon zu viel geöffnet. Schließe zuerst etwas.", "too much is open already, please close something first"), 409)
    if shutil.disk_usage(ARBEIT).free < MIN_FREI:
        raise TonFehler(t("Zu wenig freier Speicher", "not enough free space"), 507)
    kennung = secrets.token_hex(8)
    ordner = ARBEIT / kennung
    ordner.mkdir(mode=0o700)
    (ordner / "quelle.json").write_text(json.dumps({**angaben, "geladen": time.strftime("%Y-%m-%d")}, ensure_ascii=False))
    (ordner / "stand.json").write_text('{"phase": "laden"}')
    return kennung, ordner


def laden(url: str, titel: str = "", von: str = "", sekunden: int = 0, nur_hoeren: bool = False) -> dict:
    """Open an address; sekunden > 0 records a stream for that long. nur_hoeren: nobody
    listens to it on the page (collecting words)."""
    url = str(url or "").strip()
    if urllib.parse.urlsplit(url).scheme not in ("http", "https") or not wissen_worker._public(url):
        raise TonFehler(t("Diese Adresse ist nicht erreichbar oder liegt im Heimnetz", "this address is not reachable or inside the home network"))
    sekunden = max(0, min(int(sekunden or 0), MAX_AUFNAHME))
    kennung, ordner = _neu({"adresse": url, "titel": str(titel or "")[:300], "von": str(von or "")[:200]})
    (ordner / "auftrag.json").write_text(json.dumps({"url": url, "sekunden": sekunden, "nur_hoeren": nur_hoeren}))
    _starten(ordner)
    return {"id": kennung}


def hochladen(name: str, lesen, groesse: int) -> dict:
    """A file from the device: sound or video."""
    if not 0 < groesse <= MAX_HOCHLADEN:
        raise TonFehler(t("Die Datei ist zu groß (höchstens 700 MB)", "the file is too large (700 MB at most)"), 413)
    kennung, ordner = _neu({"adresse": "", "titel": Path(str(name or "")).stem[:300], "von": ""})
    try:
        with (ordner / "original.datei").open("wb") as ziel:
            rest = groesse
            while rest:
                stueck = lesen(min(rest, 1024 * 1024))
                if not stueck:
                    raise TonFehler(t("Übertragung abgebrochen", "transfer broke off"))
                ziel.write(stueck)
                rest -= len(stueck)
    except BaseException:
        shutil.rmtree(ordner, ignore_errors=True)
        raise
    (ordner / "auftrag.json").write_text("{}")
    _starten(ordner)
    return {"id": kennung}


def _sandkasten(ordner: Path, modus: str, warten: bool, befehl: list | None = None) -> subprocess.CompletedProcess:
    """Foreign media is read by an unprivileged user who sees only this one folder. Opening
    needs the internet, but not the home network; everything else needs no network at all."""
    for pfad in (ordner, *ordner.iterdir()):
        shutil.chown(pfad, BENUTZER, BENUTZER)
    eigenschaften = [
        f"User={BENUTZER}", f"Group={BENUTZER}", f"WorkingDirectory={ordner}", "ProtectSystem=strict",
        # The other opened recordings vanish, only this folder is put back.
        f"TemporaryFileSystem={ARBEIT}:ro", f"BindPaths={ordner}", f"ReadWritePaths={ordner}",
        "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "NoNewPrivileges=yes", "ProtectKernelTunables=yes",
        "ProtectControlGroups=yes", "RestrictSUIDSGID=yes", "LockPersonality=yes", "CapabilityBoundingSet=",
        f"InaccessiblePaths=-/srv -/mnt -/media -{REPO}/config -{REPO}/knowledge -{REPO}/services -{REPO}/generated",
        "MemoryMax=6G", "TasksMax=256", "CPUQuota=600%", "Nice=10", f"RuntimeMaxSec={4 * 3600}", "LimitFSIZE=2G"]
    if modus == "oeffnen":
        eigenschaften += [f"IPAddressDeny={PRIVATE_NETZE}", f"IPAddressAllow={' '.join(_namensserver())}"]
    else:
        eigenschaften.append("PrivateNetwork=yes")
    return subprocess.run(["systemd-run", "--quiet", "--collect", f"--unit={_einheit(ordner, modus)}", *(["--wait"] if warten else []),
                           *(f"--property={e}" for e in eigenschaften), f"--setenv=HOME={ordner}", f"--setenv=TON_STIMMMODELL={MODELL_STIMMEN}",
                           "/usr/bin/python3", "-IB", *(befehl or [str(WORKER), modus, str(ordner)])],
                          capture_output=True, text=True, timeout=4 * 3600 + 60)


# --- What is said ---------------------------------------------------------------------------------
def _grafikkarte() -> str | None:
    """Number of the card with the most free memory, if the recognition container is there."""
    if not MODELL_GPU.is_dir() or subprocess.run(["docker", "image", "inspect", GPU_IMAGE], capture_output=True, timeout=20).returncode:
        return None
    r = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
    karten = [z.split(", ") for z in r.stdout.splitlines() if ", " in z]
    nummer, frei = max(karten, key=lambda k: int(k[1]), default=("", "0"))
    return nummer if int(frei) > 4000 else None


def text_erkennen(ordner: Path, warten: bool = False) -> None:
    """Start writing down what is said: on the graphics card in the container of the voice
    assistant (no network, read-only, nobody), else in the sandbox on the processor."""
    karte, dauer = _grafikkarte(), _lesen(ordner / "stand.json", {}).get("dauer") or 0
    if dauer > (MAX_TEXT_GPU if karte else MAX_TEXT_CPU):
        (ordner / "text_stand.json").write_text('{"stand": "zu_lang"}')
        return
    (ordner / "text_stand.json").write_text('{"stand": "laeuft", "bis": 0}')
    if not karte:
        klein = next(iter(sorted((MODELLE / ".cache/huggingface/hub").glob("models--Systran--faster-whisper-small/snapshots/*"))), None)
        if klein:
            _sandkasten(ordner, "text", warten, [str(TEXT_WORKER), str(ordner), str(klein), "cpu"])
        else:
            (ordner / "text_stand.json").write_text('{"stand": "fehlt"}')
        return
    for pfad in (ordner, *ordner.iterdir()):
        shutil.chown(pfad, BENUTZER, BENUTZER)
    wer = ordner.stat()
    befehl = ["docker", "run", "--rm", "--name", _einheit(ordner, "text"), "--network", "none", "--gpus", f"device={karte}", "--read-only",
              "--tmpfs", "/tmp", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "8g", "--pids-limit", "256",
              "--user", f"{wer.st_uid}:{wer.st_gid}", "-v", f"{ordner}:/arbeit", "-v", f"{MODELL_GPU}:/modell:ro", "-v", f"{TEXT_WORKER}:/ton_text.py:ro",
              "-w", "/usr/src", "--entrypoint", ".venv/bin/python3", GPU_IMAGE, "/ton_text.py", "/arbeit", "/modell", "cuda"]
    # As a unit of its own it survives a restart of the Job API.
    subprocess.run(["systemd-run", "--quiet", "--collect", f"--unit={_einheit(ordner, 'text')}", *(["--wait"] if warten else []),
                    f"--property=RuntimeMaxSec={2 * 3600}", *befehl], capture_output=True, timeout=2 * 3600 + 60)


def _einheit(ordner: Path, modus: str) -> str:
    return f"mnemo-ton-{ordner.name}-{modus}"


def _namensserver() -> list[str]:
    """Often a home network address, which the sandbox may otherwise not reach."""
    return re.findall(r"^nameserver\s+([0-9a-fA-F.:]+)", Path("/etc/resolv.conf").read_text(), re.M) or ["127.0.0.53"]


def _starten(ordner: Path) -> None:
    r = _sandkasten(ordner, "oeffnen", warten=False)
    if r.returncode:
        shutil.rmtree(ordner, ignore_errors=True)
        raise TonFehler(t("Der Ton-Dienst ist nicht eingerichtet", "the sound service is not set up"), 503)


def _laeuft(ordner: Path, modus: str = "oeffnen") -> bool:
    r = subprocess.run(["systemctl", "is-active", _einheit(ordner, modus)], capture_output=True, text=True, timeout=10)
    return r.stdout.strip() in ("active", "activating")


def _text_stand(ordner: Path) -> dict:
    """Starts the recognition the first time somebody looks at a recording that is ready."""
    with _lock:
        stand = _lesen(ordner / "text_stand.json", None)
        if stand is None:
            text_erkennen(ordner)
        elif stand["stand"] == "laeuft" and not _laeuft(ordner, "text"):
            stand = _lesen(ordner / "text_stand.json", stand)     # it may have ended in between
            if stand["stand"] == "laeuft":
                stand = {"stand": "fehlt"}
        return stand or {"stand": "laeuft", "bis": 0}


def _quelle(ordner: Path) -> dict:
    """What we know about the origin; what the page itself says about it fills the gaps."""
    quelle, gelesen = _lesen(ordner / "quelle.json", {}), _lesen(ordner / "angaben.json", {})
    datum = str(gelesen.get("datum") or "")
    return {"titel": quelle.get("titel") or gelesen.get("titel") or "", "von": quelle.get("von") or gelesen.get("von") or "",
            "adresse": quelle.get("adresse") or gelesen.get("seite") or "", "lizenz": gelesen.get("lizenz") or "",
            "datum": f"{datum[:4]}-{datum[4:6]}-{datum[6:8]}" if re.fullmatch(r"\d{8}", datum) else "", "geladen": quelle.get("geladen", "")}


def arbeit(kennung: str, mit_kurve: bool = False) -> dict:
    """State of one opened recording; mit_kurve adds waveform (large, does not change)."""
    ordner = _ordner(kennung)
    os.utime(ordner)                                          # still in use
    stand = _lesen(ordner / "stand.json", {})
    if stand.get("phase") not in ("bereit", "fehler") and not _laeuft(ordner):
        stand = _lesen(ordner / "stand.json", {})             # it may have ended in between
        if stand.get("phase") not in ("bereit", "fehler"):
            stand = {"phase": "fehler", "fehler": "unbekannt"}
    if stand["phase"] == "bereit":
        stand["text"] = _text_stand(ordner)
    if stand.get("fehler"):
        stand["fehler"] = t(*FEHLERTEXT.get(stand["fehler"], FEHLERTEXT["unbekannt"]))
    antwort = {"id": kennung, **stand, "quelle": _quelle(ordner), "zeilen": _lesen(ordner / "text.json", [])}
    if mit_kurve:
        antwort["kurve"] = _lesen(ordner / "form.json", None)
    return antwort


def stopp(kennung: str) -> dict:
    """End a recording early (what was recorded stays) or the speech recognition."""
    (_ordner(kennung) / "stopp").touch()
    return {"ok": True}


def schliessen(kennung: str) -> dict:
    ordner = _ordner(kennung)
    subprocess.run(["docker", "rm", "-f", _einheit(ordner, "text")], capture_output=True, timeout=60)
    subprocess.run(["systemctl", "stop", _einheit(ordner, "oeffnen"), _einheit(ordner, "text")], capture_output=True, timeout=60)
    shutil.rmtree(ordner, ignore_errors=True)
    return {"ok": True}


def aufraeumen() -> None:
    """Foreign material does not stay: a day after its last use it is gone."""
    if ARBEIT.is_dir():
        for ordner in ARBEIT.iterdir():
            if ordner.is_dir() and time.time() - ordner.stat().st_mtime > HALTBAR and not _laeuft(ordner):
                shutil.rmtree(ordner, ignore_errors=True)


def schleife() -> None:
    """Background thread of the Job API."""
    while True:
        try:
            aufraeumen()
        except Exception:  # noqa: BLE001 -- must never die
            pass
        time.sleep(3600)


def arbeiten() -> list[dict]:
    liste = [p for p in ARBEIT.iterdir() if p.is_dir() and _ID.match(p.name)] if ARBEIT.is_dir() else []
    return [{"id": p.name, "titel": _quelle(p)["titel"], "phase": _lesen(p / "stand.json", {}).get("phase")}
            for p in sorted(liste, key=lambda p: p.stat().st_mtime, reverse=True)]


# --- Library ----------------------------------------------------------------------------------------
def _bibliothek() -> Path:
    """Next to the other media if this installation has a storage disk, else on the server."""
    eingang = studio_manager.inbox()
    ordner = (eingang.parent if eingang else Path("/var/lib")) / (ORDNER if eingang else "mnemo-tonbibliothek")
    if not ordner.exists():
        ordner.mkdir(parents=True)
        eltern = ordner.parent.stat()
        os.chown(ordner, eltern.st_uid if eingang else 0, eltern.st_gid if eingang else 0)
        ordner.chmod(0o2770 if eingang else 0o700)
    return ordner


def _index() -> dict:
    return _lesen(_bibliothek() / INDEX, {"toene": {}})


def _index_speichern(index: dict) -> None:
    ziel = _bibliothek() / INDEX
    tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False))
    tmp.chmod(0o660)
    tmp.replace(ziel)


def _felder(daten: dict) -> dict:
    """The part of a sound a person edits."""
    titel = " ".join(str(daten.get("titel") or "").split())[:120]
    if not titel:
        raise TonFehler(t("Bitte einen Namen eingeben", "please enter a name"))
    merkmale = daten.get("merkmale") or []
    if isinstance(merkmale, str):
        merkmale = merkmale.split(",")
    merkmale = list(dict.fromkeys(" ".join(str(m).split())[:40] for m in merkmale if str(m).strip()))[:20]
    return {"titel": titel, "art": daten.get("art") if daten.get("art") in ARTEN else "geraeusch", "merkmale": merkmale,
            "beschreibung": str(daten.get("beschreibung") or "").strip()[:2000]}


def _quelle_felder(daten: dict) -> dict:
    return {k: str(daten[k] or "").strip()[:300] for k in ("titel", "von", "sprecher", "lizenz") if k in daten}


def _dateiname(titel: str, kennung: str) -> str:
    """Readable in the Finder; the end of the id keeps two "Rabe" apart."""
    name = re.sub(r"[^\w .,()+-]", "_", titel).strip(" ._")[:80] or "Ton"
    return f"{name} [{kennung[:6]}].mp3"


def _oeffentlich(kennung: str, ton: dict) -> dict:
    return {"id": kennung, **{k: v for k, v in ton.items() if k not in ("vektor", "datei")}}


def schneiden(kennung: str, daten: dict) -> dict:
    """Cut [von, bis] and put it into the library."""
    ordner = _ordner(kennung)
    felder = _felder(daten)
    stand = _lesen(ordner / "stand.json", {})
    if stand.get("phase") != "bereit":
        raise TonFehler(t("Der Ton ist noch nicht bereit", "the sound is not ready yet"), 409)
    von = max(0.0, float(daten.get("von") or 0))
    bis = min(float(stand["dauer"]), float(daten.get("bis") or 0))
    if not MIN_AUSSCHNITT <= bis - von <= MAX_AUSSCHNITT:
        raise TonFehler(t("Der Ausschnitt muss zwischen 0,1 Sekunden und 15 Minuten lang sein", "the clip must be between 0.1 seconds and 15 minutes long"))
    quelle = {**_quelle(ordner), "stelle": [round(von, 2), round(bis, 2)]}
    if isinstance(daten.get("quelle"), dict):                 # corrections from the page
        quelle.update(_quelle_felder(daten["quelle"]))
    with _lock:
        schnitt = ausschneiden(ordner, von, bis, bool(daten.get("laut", True)))
        return ablegen(schnitt, felder, quelle, str(daten.get("text") or ""), bis - von)


def ausschneiden(ordner: Path, von: float, bis: float, laut: bool = True) -> Path:
    """The clip as schnitt.mp3 in the work folder, without any tags yet."""
    (ordner / "schnitt.json").write_text(json.dumps({"von": von, "bis": bis, "laut": laut}))
    r = _sandkasten(ordner, "schneiden", warten=True)
    schnitt = ordner / "schnitt.mp3"
    if r.returncode or not schnitt.is_file() or schnitt.is_symlink():
        raise TonFehler(t("Der Ausschnitt ließ sich nicht schneiden", "the clip could not be cut"), 500)
    return schnitt


def ablegen(mp3: Path, felder: dict, quelle: dict, text: str, dauer: float) -> dict:
    """File a cut clip in the library: readable name, index entry, tags in the file itself."""
    with _lock:
        kennung, bibliothek = secrets.token_hex(8), _bibliothek()
        ton = {**felder, "text": text.strip()[:4000], "dauer": round(dauer, 2), "quelle": quelle,
               "datei": _dateiname(felder["titel"], kennung), "erstellt": time.time()}
        ziel = bibliothek / ton["datei"]
        _beschriften(mp3, ziel, ton)
        eltern = bibliothek.stat()
        os.chown(ziel, eltern.st_uid, eltern.st_gid)
        ziel.chmod(0o660)
        ton["vektor"] = _vektor(ton)
        index = _index()
        index["toene"][kennung] = ton
        _index_speichern(index)
    return _oeffentlich(kennung, ton)


def _beschriften(von: Path, nach: Path, ton: dict) -> None:
    """Name, speaker, source and description travel with the file, wherever it is copied.
    The input is our own cut MP3, no longer the foreign file."""
    quelle = ton["quelle"]
    angaben = {"title": ton["titel"], "artist": quelle.get("sprecher") or quelle.get("von"), "album": ORDNER, "genre": ARTEN[ton["art"]][0],
               "comment": " · ".join(x for x in (ton["beschreibung"], ", ".join(ton["merkmale"]), quelle.get("titel"), quelle.get("adresse")) if x)[:1500]}
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-f", "mp3", "-i", str(von), "-c", "copy", "-map_metadata", "-1",
                    *(x for k, v in angaben.items() if v for x in ("-metadata", f"{k}={v}")), "-f", "mp3", "-y", str(nach)],
                   capture_output=True, timeout=120, check=True)


def aendern(kennung: str, daten: dict) -> dict:
    with _lock:
        index = _index()
        ton = _ton(index, kennung)
        ton.update(_felder({**ton, **daten}))
        if "text" in daten:
            ton["text"] = str(daten["text"] or "").strip()[:4000]
        if isinstance(daten.get("quelle"), dict):
            ton["quelle"].update(_quelle_felder(daten["quelle"]))
        ton["vektor"] = _vektor(ton)
        alt, ton["datei"] = _bibliothek() / ton["datei"], _dateiname(ton["titel"], kennung)
        mit_angaben = alt.with_suffix(".neu")
        _beschriften(alt, mit_angaben, ton)
        shutil.copystat(alt, mit_angaben)
        os.chown(mit_angaben, alt.stat().st_uid, alt.stat().st_gid)
        alt.unlink()
        mit_angaben.rename(_bibliothek() / ton["datei"])
        _index_speichern(index)
    return _oeffentlich(kennung, ton)


def loeschen(kennung: str) -> dict:
    with _lock:
        index = _index()
        ton = _ton(index, kennung)
        (_bibliothek() / ton["datei"]).unlink(missing_ok=True)
        del index["toene"][kennung]
        _index_speichern(index)
    return {"ok": True}


def _ton(index: dict, kennung: str) -> dict:
    if kennung not in index["toene"]:
        raise TonFehler(t("Diesen Ton gibt es nicht", "there is no such sound"), 404)
    return index["toene"][kennung]


def datei(kennung: str) -> Path:
    """The MP3 of a library sound."""
    return _bibliothek() / _ton(_index(), kennung)["datei"]


def arbeitsdatei(kennung: str) -> Path:
    """The opened recording for the player on the page."""
    pfad = _ordner(kennung) / "ton.m4a"
    if not pfad.is_file() or pfad.is_symlink():
        raise TonFehler(t("Der Ton ist noch nicht bereit", "the sound is not ready yet"), 409)
    return pfad


def uebersicht() -> dict:
    toene = _index()["toene"]
    return {"toene": [_oeffentlich(k, v) for k, v in sorted(toene.items(), key=lambda x: -x[1]["erstellt"])],
            "arten": {k: t(*v) for k, v in ARTEN.items()}, "arbeiten": arbeiten(), "lautsprecher": lautsprecher()}


# --- Finding by voice ("den Ruf eines Raben") ----------------------------------------------------------
# Words that say "a sound is meant" but not which one.
_KLANG = re.compile(r"^(?:ruf|rufe|schrei|laut|laute|geräusch|klang|ton|töne|sound|stimme|effekt|soundeffekt|toneffekt|jingle|spruch|zitat|clip|"
                    r"tonclip|schnipsel|tonschnipsel|aufnahme|tonbibliothek|bibliothek|wort)(?:e|es|s|en)?$", re.I)
_FUELL = set("der die das den dem des ein eine einen einem einer eines von vom aus im in mit und auf zu zum zur mal bitte so wie mein meine meinen "
             "unser unsere ab etwas nochmal".split())
_AEHNLICH = 0.55                   # measured with bge-m3: right hits from 0.59 on, wrong ones up to 0.47


def _stamm(wort: str) -> str:
    """Rough German stem, enough to match "Raben" with "Kolkrabe"."""
    wort = wort.lower()
    for endung in ("ern", "en", "er", "es", "em", "e", "n", "s"):
        if len(wort) - len(endung) >= 3 and wort.endswith(endung):
            return wort[:-len(endung)]
    return wort


def _passt(wort: str, text: str) -> bool:
    stamm = _stamm(wort)

    def gleich(w: str) -> bool:
        s = _stamm(w)
        # "quietschenden" is longer than the "quietschen" it means, "Kolkrabe" than the "Rabe".
        return w == wort.lower() or (len(stamm) >= 3 and (s.startswith(stamm) or s.endswith(stamm))) or (len(s) >= 5 and stamm.startswith(s))
    return any(map(gleich, re.findall(r"\w+", text.lower())))


def finden(anfrage: str) -> dict | None:
    """The sound that is meant, or None -- then it is a wish for music. Without a word like
    "Ruf" or "Geräusch" only the name counts, or "Spiel Queen" would play a clip about bees."""
    toene = _index()["toene"]
    worte = re.findall(r"\w+", str(anfrage or ""))
    klang = any(_KLANG.match(w) for w in worte)
    gesucht = [w for w in worte if w.lower() not in _FUELL and not _KLANG.match(w)]
    if not toene or not gesucht:
        return None
    if not klang:
        # "Spion" also means "Spion – Julia Beispiel", a collected word with its speaker.
        treffer = [k for k, v in toene.items() if all(_passt(w, v["titel"]) for w in gesucht)
                   and (len(re.findall(r"\w+", v["titel"])) <= len(worte) + 1 or v["titel"].lower().startswith(" ".join(worte).lower() + " – "))]
    else:
        def felder(v):
            return " ".join([v["titel"], v["beschreibung"], *v["merkmale"], v["quelle"].get("sprecher") or "", t(*ARTEN[v["art"]])])
        treffer = [k for k, v in toene.items() if all(_passt(w, felder(v)) for w in gesucht)]
        treffer = [k for k in treffer if all(_passt(w, toene[k]["titel"]) for w in gesucht)] or treffer
        if not treffer and (vektor := _vektor({"titel": " ".join(gesucht)})):
            wertung = sorted(((sum(a * b for a, b in zip(vektor, v["vektor"])), k) for k, v in toene.items() if v.get("vektor")), reverse=True)
            treffer = [wertung[0][1]] if wertung and wertung[0][0] >= _AEHNLICH else []
    if not treffer:
        return None
    kennung = random.choice(treffer)                          # several ravens: not always the same one
    return {"id": kennung, "titel": toene[kennung]["titel"], "dauer": toene[kennung]["dauer"]}


def _vektor(ton: dict) -> list[float] | None:
    """Meaning of name, properties and description, of length 1. Without the embedding model the
    library still works, only by words."""
    text = ". ".join(x for x in (ton["titel"], ", ".join(ton.get("merkmale") or []), ton.get("beschreibung", "")) if x)
    try:
        from rag import core
        v = core.embed([text])[0]
    except Exception:  # noqa: BLE001 -- optional
        return None
    laenge = sum(x * x for x in v) ** 0.5 or 1.0
    return [round(x / laenge, 4) for x in v]


# --- Help with describing -----------------------------------------------------------------------------
def vorschlag(kennung: str, text: str) -> dict:
    """Name, kind and properties proposed by the local model from the source and the words said."""
    import llm_import
    quelle = _quelle(_ordner(kennung))
    antwort = llm_import._ollama_json(
        "Ein kurzer Tonausschnitt kommt in eine private Tonbibliothek. Schlage auf Deutsch einen kurzen Namen (höchstens 6 Wörter), die Art "
        "und 3 bis 6 Merkmale (einzelne Wörter, nach denen man suchen würde) vor. Nutze nur die Angaben, erfinde nichts.\n"
        f"Quelle: {quelle['titel'][:200]} von {quelle['von'][:100]}\nGesprochen im Ausschnitt: {str(text or '')[:1500] or 'nichts'}",
        {"type": "object", "properties": {"titel": {"type": "string"}, "art": {"type": "string", "enum": list(ARTEN)},
                                          "merkmale": {"type": "array", "items": {"type": "string"}}}, "required": ["titel", "art", "merkmale"]}, timeout=40)
    if not antwort:
        raise TonFehler(t("Gerade kein Vorschlag möglich", "no suggestion possible right now"), 503)
    return _felder({**antwort, "beschreibung": ""})


# --- Playing on a speaker in the house -----------------------------------------------------------------
def _ha(pfad: str, daten: dict | None = None):
    token = (REPO / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret").read_text().strip()
    r = urllib.request.Request("http://127.0.0.1:8123/api" + pfad, data=None if daten is None else json.dumps(daten).encode(),
                               headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=15) as antwort:
        return json.loads(antwort.read() or b"null")


# --- Tickets: an <audio> element cannot send the key --------------------------------------------------
_TICKET_GEHEIM = secrets.token_bytes(32)                      # new with every start of the Job API
_TICKET_DAUER = 12 * 3600


def ticket() -> str:
    ende = str(int(time.time()) + _TICKET_DAUER)
    return f"{ende}.{hmac.new(_TICKET_GEHEIM, ende.encode(), 'sha256').hexdigest()[:32]}"


def ticket_gueltig(wert: str) -> bool:
    ende, _, siegel = str(wert or "").partition(".")
    if not ende.isdigit() or int(ende) < time.time():
        return False
    return hmac.compare_digest(siegel, hmac.new(_TICKET_GEHEIM, ende.encode(), "sha256").hexdigest()[:32])


def lautsprecher() -> list[dict]:
    """Speakers known to Music Assistant that are switched on."""
    try:
        return sorted(({"id": s["entity_id"], "name": s["attributes"].get("friendly_name") or s["entity_id"]} for s in _ha("/states")
                       if s["entity_id"].startswith("media_player.") and s["attributes"].get("app_id") == "music_assistant"
                       and s["state"] != "unavailable"), key=lambda s: s["name"].lower())
    except Exception:  # noqa: BLE001 -- no Home Assistant, no speakers
        return []


def abspielen(kennung: str, ziel: str) -> dict:
    datei(kennung)                                            # does it exist?
    if ziel not in [s["id"] for s in lautsprecher()]:
        raise TonFehler(t("Dieser Lautsprecher ist gerade nicht da", "this speaker is not available"), 409)
    _ha("/services/music_assistant/play_announcement", {"entity_id": ziel, "url": adresse_intern(kennung), "use_pre_announce": False})
    return {"ok": True}


def adresse_intern(kennung: str) -> str:
    """For Music Assistant on this server; job_api answers it without a key only from here."""
    return f"http://127.0.0.1:5070/v1/ton/{kennung}/ton.mp3"
