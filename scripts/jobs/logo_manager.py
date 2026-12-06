# =============================================================================
# Mnemosyneum -- Logo & SVG: describe, draw, vectorize with sliders (ADR-0153)
# -----------------------------------------------------------------------------
# File     : scripts/jobs/logo_manager.py
# Called by: scripts/jobs/job_api.py (endpoints /v1/logo..., page /logo,
#            tile "Logo & SVG" in the dashboard)
# Uses     : the image bridge (scripts/rag/image_server.py, POST /v1/svg/generations
#            with nur_vorlage) for the picture, and scripts/rag/vektorisieren.py
#            (venv /opt/mnemo-vektor) for the SVG.
#
# Flow: a description becomes a flat picture (Qwen-Image, ~1 minute, in the
# background) -- or a sketch plus a description of what to keep or change
# (ADR-0154: the vision model reads the sketch, the picture starts from it) --
# or the owner uploads a finished picture of their own. When a picture is
# done, a push message goes to the Mnemosyneum app (generic text, no
# description: the push goes through Apple's/Google's push service). The page shows
# the picture, then the SVG; the sliders "Farben" and "Detail" and the switch
# "Hintergrund transparent" vectorize again (8-15 s). Every variant is cached,
# moving a slider back costs nothing.
#
#   /var/lib/mnemo-logo/<id>/
#       logo.json          description, kind, status, source, timestamps,
#                          "versionen" [{nr, text, art, zeit}] and "aktuell" (ADR-0158)
#       versionen/<nr>.png every state of the picture: drawn, redrawn, changed by
#                          text, uploaded -- the owner can go back to any of them
#       skizze.png         the sketch (upright, on white) -- or, for changes by text
#                          (ADR-0155), the picture the change starts from
#       vorlage.png        copy of the CURRENT version (what the SVG is made from)
#       svg/v<nr>-<f>-<d>-<t>.svg  cached variants per version (colours, detail, transparent)
#
# Third-party data rule (AGENTS.md): an uploaded picture can be a customer's
# logo. So: own folder outside the repo and all backup jobs (0700, root only),
# never in the knowledge base or logs with content, deleted after FRIST_TAGE.
# The vectorizer -- the only code that parses uploaded files -- runs per call
# in a throwaway systemd sandbox: own dynamic user, no network, read-only
# system, memory and time limits.
# =============================================================================
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import push_notify  # ADR-0105: Web Push to the Mnemosyneum app (iPhone, watch via the phone)
from sprache import gespeichert_felder, t  # ADR-0149: messages German/English

# --- Configuration -----------------------------------------------------------
BASIS = Path(os.environ.get("MNEMO_LOGO_DIR", "/var/lib/mnemo-logo"))
BRIDGE = "http://127.0.0.1:5051/v1/svg/generations"
BRIDGE_TIMEOUT = 420                      # seconds: model loading + picture + translation
REPO = Path(__file__).resolve().parents[2]
VEKTOR_PYTHON = "/opt/mnemo-vektor/bin/python"   # scripts/bilder-einrichten.sh
VEKTOR_SCRIPT = REPO / "scripts" / "rag" / "vektorisieren.py"
VEKTOR_TIMEOUT = 240                      # seconds; a 1328x1328 picture takes 8-15 s
# Sandbox of the vectorizer (see header): one transient unit per call.
SANDBOX = ["systemd-run", "--quiet", "--pipe", "--wait", "--collect",
           "-p", "DynamicUser=yes", "-p", "PrivateNetwork=yes", "-p", "ProtectSystem=strict",
           "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes", "-p", "NoNewPrivileges=yes",
           "-p", "MemoryMax=4G", "-p", f"RuntimeMaxSec={VEKTOR_TIMEOUT}", "-p", "CPUQuota=400%"]
FRIST_TAGE = 30                           # projects (and uploads) are deleted after this
MAX_PROJEKTE = 40                         # oldest go first beyond this
MAX_UPLOAD_BYTES = 15 * 1024 ** 2
MAX_BESCHREIBUNG = 600
ARTEN = ("logo", "illustration")
NAEHE_STUFEN = range(1, 6)                # "Nähe zur Skizze": 1 = only the idea ... 5 = close to the lines
MAX_VERSIONEN = 20                        # per project; beyond that the oldest go (version 1 stays)
_KENNUNGEN = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")   # PNG, JPEG ("magic bytes")
_ID = re.compile(r"^[0-9a-f]{12}$")

_LOCK = threading.Lock()                  # one vectorization at a time (CPU-heavy)


class LogoFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- Files -------------------------------------------------------------------
def _ordner(pid: str) -> Path:
    if not _ID.match(pid or "") or not (BASIS / pid / "logo.json").exists():
        raise LogoFehler(t("unbekanntes Logo-Projekt", "unknown logo project"), 404)
    return BASIS / pid


def _meta(pid: str) -> dict:
    return json.loads((_ordner(pid) / "logo.json").read_text())


def _schreiben(pid: str, **felder) -> dict:
    datei = BASIS / pid / "logo.json"
    meta = {**json.loads(datei.read_text()), **felder} if datei.exists() else felder
    tmp = datei.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    tmp.replace(datei)
    return meta


def _jetzt() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def aufraeumen() -> None:
    """Delete projects older than FRIST_TAGE and the oldest beyond MAX_PROJEKTE."""
    if not BASIS.exists():
        return
    projekte = sorted((p for p in BASIS.iterdir() if (p / "logo.json").exists()),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    grenze = time.time() - FRIST_TAGE * 86400
    for i, p in enumerate(projekte):
        if i >= MAX_PROJEKTE or p.stat().st_mtime < grenze:
            shutil.rmtree(p, ignore_errors=True)


def _neu(beschreibung: str, art: str, quelle: str) -> str:
    aufraeumen()
    BASIS.mkdir(mode=0o700, parents=True, exist_ok=True)
    pid = secrets.token_hex(6)
    (BASIS / pid).mkdir(mode=0o700)            # explicit: parents=True would use the umask
    (BASIS / pid / "svg").mkdir(mode=0o700)
    _schreiben(pid, id=pid, beschreibung=beschreibung, art=art, quelle=quelle, status="wartet",
               fehler="", angelegt=_jetzt())
    return pid


# --- Versions (ADR-0158) --------------------------------------------------------
# Every finished picture becomes a version; redrawing or changing by text never
# overwrites. "aktuell" is the version shown, vectorized and changed further.
# Project source (logo.json "quelle") -> version kind, for projects migrated from before ADR-0158.
_ART_ZU_QUELLE = {"beschreibung": "gezeichnet", "skizze": "skizze", "upload": "hochgeladen", "aenderung": "geaendert"}


def _versionen(pid: str) -> dict:
    """Meta with version list; projects from before ADR-0158 get their picture as version 1."""
    meta = _meta(pid)
    if "versionen" not in meta:
        d = BASIS / pid
        (d / "versionen").mkdir(mode=0o700, exist_ok=True)
        liste = []
        if (d / "vorlage.png").exists():
            shutil.copyfile(d / "vorlage.png", d / "versionen" / "1.png")
            liste = [{"nr": 1, "text": meta.get("beschreibung", ""), "art": _ART_ZU_QUELLE.get(meta.get("quelle"), "gezeichnet"),
                      "zeit": meta.get("angelegt", _jetzt())}]
        for alt in (d / "svg").glob("*.svg"):    # old cache names had no version prefix
            if not alt.name.startswith("v"):
                alt.unlink()
        meta = _schreiben(pid, versionen=liste, aktuell=1 if liste else 0)
    return meta


def _version_anlegen(pid: str, bild: bytes, text: str, art: str) -> int:
    """Store a new version and make it the current one; returns its number."""
    meta = _versionen(pid)
    d = BASIS / pid
    (d / "versionen").mkdir(mode=0o700, exist_ok=True)
    liste = meta["versionen"]
    nr = max((v["nr"] for v in liste), default=0) + 1
    (d / "versionen" / f"{nr}.png").write_bytes(bild)
    (d / "vorlage.png").write_bytes(bild)
    liste.append({"nr": nr, "text": text, "art": art, "zeit": _jetzt()})
    while len(liste) > MAX_VERSIONEN:          # drop the oldest, but keep the very first state
        weg = liste.pop(1)
        (d / "versionen" / f"{weg['nr']}.png").unlink(missing_ok=True)
        for f in (d / "svg").glob(f"v{weg['nr']}-*.svg"):
            f.unlink()
    _schreiben(pid, versionen=liste, aktuell=nr, bild_stand=int(time.time()))
    return nr


def version_setzen(pid: str, nr: int) -> dict:
    """Go back (or forward) to version `nr`: it becomes the current picture.
    Nothing is deleted -- later versions stay in the list."""
    meta = _versionen(pid)
    if meta.get("status") in ("zeichnet", "wartet"):
        raise LogoFehler(t("Das Bild wird gerade gezeichnet.", "The picture is being drawn."), 409)
    version = next((v for v in meta["versionen"] if v["nr"] == nr), None)
    if not version:
        raise LogoFehler(t("Diese Version gibt es nicht.", "No such version."), 404)
    d = BASIS / pid
    shutil.copyfile(d / "versionen" / f"{nr}.png", d / "vorlage.png")
    felder = {"aktuell": nr, "bild_stand": int(time.time()), "status": "fertig", "fehler": ""}
    if version["art"] in ("gezeichnet", "skizze"):
        felder["beschreibung"] = version["text"]   # "Neu zeichnen" continues from this description
    _schreiben(pid, **felder)
    return status(pid)


def version_bild(pid: str, nr: int) -> bytes:
    datei = _ordner(pid) / "versionen" / f"{int(nr)}.png"
    if not datei.exists():
        raise LogoFehler(t("Diese Version gibt es nicht.", "No such version."), 404)
    return datei.read_bytes()


# --- Picture -----------------------------------------------------------------
def anlegen(beschreibung: str, art: str) -> dict:
    """New project from a description; the picture is drawn in the background."""
    beschreibung = " ".join(str(beschreibung or "").split())[:MAX_BESCHREIBUNG]
    if len(beschreibung) < 3:
        raise LogoFehler(t("Bitte beschreiben, was zu sehen sein soll.", "Please describe what should be shown."))
    art = art if art in ARTEN else "logo"
    pid = _neu(beschreibung, art, "beschreibung")
    _starten(pid, {"modus": "beschreibung", "text": beschreibung})
    return status(pid)


def aus_skizze(lesen, laenge: int, beschreibung: str, art: str, naehe: int) -> dict:
    """New project from a sketch (PNG/JPEG raw body) plus what to keep or change."""
    beschreibung = " ".join(str(beschreibung or "").split())[:MAX_BESCHREIBUNG]
    if len(beschreibung) < 3:
        raise LogoFehler(t("Bitte beschreiben, was aus der Skizze übernommen oder geändert werden soll.",
                           "Please describe what to keep from the sketch or change."))
    daten = _bild_lesen(lesen, laenge)
    skizze = _sandbox(["--skizze"], daten)   # upright, on white, max. 1600 px (parsing only in the sandbox)
    pid = _neu(beschreibung, art if art in ARTEN else "logo", "skizze")
    (BASIS / pid / "skizze.png").write_bytes(skizze)
    naehe = naehe if naehe in NAEHE_STUFEN else 3
    _schreiben(pid, naehe=naehe)
    _starten(pid, {"modus": "skizze", "text": beschreibung, "naehe": naehe, "eingabe": skizze})
    return status(pid)


def aendern(pid: str, anweisung: str, naehe: int = 4) -> dict:
    """Change the CURRENT picture by text (ADR-0155): the result becomes a new
    version of the same project (ADR-0158) -- earlier states stay in the history."""
    anweisung = " ".join(str(anweisung or "").split())[:MAX_BESCHREIBUNG]
    if len(anweisung) < 3:
        raise LogoFehler(t("Bitte beschreiben, was am Bild geändert werden soll.", "Please describe what to change."))
    meta = _versionen(pid)
    if meta["status"] in ("zeichnet", "wartet"):
        raise LogoFehler(t("Das Bild wird gerade gezeichnet.", "The picture is being drawn."), 409)
    ausgang = _sandbox(["--skizze"], vorlage(pid))   # upright PNG, at most 1600 px (uploads may be JPEG)
    _starten(pid, {"modus": "aendern", "text": anweisung, "naehe": naehe if naehe in NAEHE_STUFEN else 4,
                   "eingabe": ausgang})
    return status(pid)


def neu_zeichnen(pid: str, beschreibung: str = "", naehe: int = 0) -> dict:
    """Another picture (the image model varies per seed), optionally with a changed
    description or -- for sketches -- a changed closeness to the sketch."""
    meta = _meta(pid)
    if meta["quelle"] == "upload":
        raise LogoFehler(t("Hochgeladene Bilder lassen sich nicht neu zeichnen.", "Uploaded pictures cannot be redrawn."))
    if meta["status"] in ("zeichnet", "wartet"):
        raise LogoFehler(t("Das Bild wird gerade gezeichnet.", "The picture is being drawn."), 409)
    beschreibung = " ".join(str(beschreibung or "").split())[:MAX_BESCHREIBUNG]
    if len(beschreibung) >= 3:
        meta = _schreiben(pid, beschreibung=beschreibung)
    if naehe in NAEHE_STUFEN:
        meta = _schreiben(pid, naehe=naehe)
    skizze = BASIS / pid / "skizze.png"
    if meta["quelle"] == "aenderung" and skizze.exists():      # projects from before ADR-0158
        auftrag = {"modus": "aendern", "text": meta["beschreibung"], "eingabe": skizze.read_bytes()}
    elif skizze.exists():
        auftrag = {"modus": "skizze", "text": meta["beschreibung"], "naehe": meta.get("naehe", 3),
                   "eingabe": skizze.read_bytes()}
    else:
        auftrag = {"modus": "beschreibung", "text": meta["beschreibung"]}
    _starten(pid, auftrag)
    return status(pid)


_ART_DER_VERSION = {"beschreibung": "gezeichnet", "skizze": "skizze", "aendern": "geaendert"}


def _starten(pid: str, auftrag: dict) -> None:
    _schreiben(pid, status="wartet", fehler="")
    threading.Thread(target=_zeichnen, args=(pid, auftrag), daemon=True).start()


def _zeichnen(pid: str, auftrag: dict) -> None:
    """One job for the image bridge. auftrag: {modus: beschreibung|skizze|aendern,
    text, naehe?, eingabe? (PNG bytes: sketch or the picture to change)}."""
    meta = _schreiben(pid, status="zeichnet", fehler="")
    anfrage = {"prompt": auftrag["text"], "art": meta["art"], "size": "1328x1328", "nur_vorlage": True}
    if auftrag.get("eingabe"):
        anfrage.update(skizze_b64=base64.b64encode(auftrag["eingabe"]).decode(), naehe=auftrag.get("naehe", 3),
                       modus="aendern" if auftrag["modus"] == "aendern" else "skizze")
    body = json.dumps(anfrage).encode()
    req = urllib.request.Request(BRIDGE, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=BRIDGE_TIMEOUT) as r:
            png = base64.b64decode(json.loads(r.read())["png_b64"])
        _version_anlegen(pid, png, auftrag["text"], _ART_DER_VERSION[auftrag["modus"]])
        _schreiben(pid, status="fertig")
        _melden(pid, True)
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as exc:
        # The current version stays as it was; only the error is shown.
        _schreiben(pid, status="fehler" if not _meta(pid).get("versionen") else "fertig",
                   fehler=t(f"Bild-Bridge: {exc}", f"image bridge: {exc}"))
        _melden(pid, False)


def _melden(pid: str, ok: bool) -> None:
    """Push to the app: the picture takes a minute, nobody wants to watch the page.
    Generic text only -- the description could name a customer, and the push
    leaves the house through Apple's/Google's push service (encrypted, but still)."""
    try:
        if ok:
            push_notify.send_all(t("Logo fertig", "Logo ready"),
                                 t("Dein Bild ist gezeichnet – antippen, um das SVG mit Farben und Detail feinzujustieren.",
                                   "Your picture is ready – tap to fine-tune the SVG (colours, detail)."),
                                 url=f"/logo#{pid}", tag=f"logo-{pid}")
        else:
            push_notify.send_all(t("Logo fehlgeschlagen", "Logo failed"),
                                 t("Das Bild konnte nicht gezeichnet werden (meist ist die Bilderzeugung gerade belegt). Antippen, um es erneut zu versuchen.",
                                   "The picture could not be drawn (usually the image generator is busy). Tap to try again."),
                                 url=f"/logo#{pid}", tag=f"logo-{pid}")
    except Exception:  # noqa: BLE001 -- no push subscription / service down: the page still shows it
        pass


def _bild_lesen(lesen, laenge: int) -> bytes:
    """Raw request body: size and format checked before anything parses it."""
    if not 0 < laenge <= MAX_UPLOAD_BYTES:
        raise LogoFehler(t(f"Bild fehlt oder ist größer als {MAX_UPLOAD_BYTES // 1024 ** 2} MB.",
                             f"Picture missing or larger than {MAX_UPLOAD_BYTES // 1024 ** 2} MB."), 413)
    daten = lesen(laenge)
    if not daten.startswith(_KENNUNGEN):
        raise LogoFehler(t("Nur PNG- oder JPEG-Bilder.", "PNG or JPEG pictures only."), 415)
    return daten


def hochladen(lesen, laenge: int) -> dict:
    """New project from an own picture (PNG/JPEG as raw request body)."""
    daten = _bild_lesen(lesen, laenge)
    pid = _neu(t("Eigenes Bild", "Own picture"), "illustration", "upload")
    # Stored as version 1 (the vectorizer and the edit step read JPEG as well).
    _version_anlegen(pid, daten, t("Eigenes Bild", "Own picture"), "hochgeladen")
    _schreiben(pid, status="fertig")
    return status(pid)


# --- SVG ---------------------------------------------------------------------
def svg(pid: str, farben: int, detail: int, transparent: bool) -> bytes:
    """SVG variant from the cache, or vectorized now (sandboxed)."""
    d = _ordner(pid)
    if not (d / "vorlage.png").exists():
        raise LogoFehler(t("Noch kein Bild vorhanden.", "No picture yet."), 409)
    farben, detail = max(2, min(int(farben), 32)), max(1, min(int(detail), 5))
    version = _versionen(pid).get("aktuell", 0)
    ziel = d / "svg" / f"v{version}-{farben}-{detail}-{int(bool(transparent))}.svg"
    if ziel.exists():
        return ziel.read_bytes()
    args = ["--farben", str(farben), "--detail", str(detail)] + (["--transparent"] if transparent else [])
    ergebnis = _sandbox(args, (d / "vorlage.png").read_bytes())
    if b"<svg" not in ergebnis:
        raise LogoFehler(t("Vektorisieren lieferte kein SVG.", "Vectorizing returned no SVG."), 500)
    ziel.write_bytes(ergebnis)
    _schreiben(pid, zuletzt={"farben": farben, "detail": detail, "transparent": bool(transparent)})
    return ergebnis


def _sandbox(args: list[str], eingabe: bytes) -> bytes:
    """vektorisieren.py in a throwaway sandbox (see header); stdout as bytes."""
    with _LOCK:
        r = subprocess.run(SANDBOX + [VEKTOR_PYTHON, "-I", str(VEKTOR_SCRIPT), *args], input=eingabe,
                           capture_output=True, timeout=VEKTOR_TIMEOUT + 30)
    if r.returncode != 0:
        # Only the end of stderr, never picture data (third-party rule: no content in logs).
        raise LogoFehler(t("Bild konnte nicht verarbeitet werden: ", "The picture could not be processed: ")
                         + r.stderr.decode(errors="replace")[-300:], 500)
    return r.stdout


def skizze(pid: str) -> bytes:
    datei = _ordner(pid) / "skizze.png"
    if not datei.exists():
        raise LogoFehler(t("Keine Skizze in diesem Projekt.", "No sketch in this project."), 404)
    return datei.read_bytes()


def vorlage(pid: str) -> bytes:
    datei = _ordner(pid) / "vorlage.png"
    if not datei.exists():
        raise LogoFehler(t("Noch kein Bild vorhanden.", "No picture yet."), 409)
    return datei.read_bytes()


def vorlage_typ(daten: bytes) -> str:
    return "image/png" if daten.startswith(_KENNUNGEN[0]) else "image/jpeg"


# --- Pairing of the iPhone / Apple Watch app --------------------------------------
# Typing a 43-character API key on a watch is not realistic. The logo page
# shows a 6-digit code (admins only); the app exchanges it once for its own
# key that may ONLY use /v1/logo (scope "logo"). Codes live in memory only,
# expire after KOPPEL_MINUTEN and die after KOPPEL_VERSUCHE wrong guesses --
# 6 digits are guessable otherwise.
KOPPEL_MINUTEN = 10
KOPPEL_VERSUCHE = 5
_kopplung: dict = {}              # {"code", "bis", "fehl"} -- at most one open code
_kopplung_lock = threading.Lock()


def kopplung_neu() -> dict:
    with _kopplung_lock:
        _kopplung.clear()
        _kopplung.update(code=f"{secrets.randbelow(10 ** 6):06d}", bis=time.time() + KOPPEL_MINUTEN * 60, fehl=0)
        return {"code": _kopplung["code"], "gueltig_minuten": KOPPEL_MINUTEN}


def koppeln(code: str, geraet: str, anlegen) -> dict:
    """Code -> new scoped key. `anlegen(uid, name, scopes)` is job_api._add_user."""
    with _kopplung_lock:
        offen = bool(_kopplung) and time.time() < _kopplung["bis"]
        if not offen:
            _kopplung.clear()
            raise LogoFehler(t("Kein gültiger Kopplungscode -- auf der Logo-Seite einen neuen erzeugen.",
                               "No valid pairing code -- create a new one on the logo page."), 403)
        if not secrets.compare_digest(str(code or "").strip(), _kopplung["code"]):
            _kopplung["fehl"] += 1
            if _kopplung["fehl"] >= KOPPEL_VERSUCHE:
                _kopplung.clear()
            raise LogoFehler(t("Falscher Code.", "Wrong code."), 403)
        _kopplung.clear()                          # single use
    name = re.sub(r"[^A-Za-z0-9 äöüÄÖÜß-]", "", str(geraet or ""))[:40] or "App"
    uid = f"logo-{secrets.token_hex(3)}"
    eintrag = anlegen(uid, f"Logo-App: {name}", ["logo"])
    return {"schluessel": eintrag["key"], "id": uid}


# --- Overview ----------------------------------------------------------------
def status(pid: str) -> dict:
    return gespeichert_felder(_versionen(pid), "status")


def liste() -> list[dict]:
    aufraeumen()
    if not BASIS.exists():
        return []
    projekte = [json.loads((p / "logo.json").read_text()) for p in BASIS.iterdir() if (p / "logo.json").exists()]
    return [gespeichert_felder(m, "status") for m in sorted(projekte, key=lambda m: m["angelegt"], reverse=True)]


def loeschen(pid: str) -> dict:
    shutil.rmtree(_ordner(pid))
    return {"geloescht": pid}
