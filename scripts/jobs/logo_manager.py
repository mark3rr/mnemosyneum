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
# background) -- or the owner uploads a picture of their own. The page shows
# the picture, then the SVG; the sliders "Farben" and "Detail" and the switch
# "Hintergrund transparent" vectorize again (8-15 s). Every variant is cached,
# moving a slider back costs nothing.
#
#   /var/lib/mnemo-logo/<id>/
#       logo.json          description, kind, status, source, timestamps
#       vorlage.png        the picture (generated or uploaded)
#       svg/<f>-<d>-<t>.svg  cached variants (colours, detail, transparent)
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


# --- Picture -----------------------------------------------------------------
def anlegen(beschreibung: str, art: str) -> dict:
    """New project from a description; the picture is drawn in the background."""
    beschreibung = " ".join(str(beschreibung or "").split())[:MAX_BESCHREIBUNG]
    if len(beschreibung) < 3:
        raise LogoFehler(t("Bitte beschreiben, was zu sehen sein soll.", "Please describe what should be shown."))
    art = art if art in ARTEN else "logo"
    pid = _neu(beschreibung, art, "beschreibung")
    threading.Thread(target=_zeichnen, args=(pid,), daemon=True).start()
    return status(pid)


def neu_zeichnen(pid: str) -> dict:
    """Another picture for the same description (the image model varies per seed)."""
    meta = _meta(pid)
    if meta["quelle"] != "beschreibung":
        raise LogoFehler(t("Hochgeladene Bilder lassen sich nicht neu zeichnen.", "Uploaded pictures cannot be redrawn."))
    if meta["status"] == "zeichnet":
        raise LogoFehler(t("Das Bild wird gerade gezeichnet.", "The picture is being drawn."), 409)
    threading.Thread(target=_zeichnen, args=(pid,), daemon=True).start()
    return status(pid)


def _zeichnen(pid: str) -> None:
    meta = _schreiben(pid, status="zeichnet", fehler="")
    body = json.dumps({"prompt": meta["beschreibung"], "art": meta["art"], "size": "1328x1328",
                       "nur_vorlage": True}).encode()
    req = urllib.request.Request(BRIDGE, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=BRIDGE_TIMEOUT) as r:
            png = base64.b64decode(json.loads(r.read())["png_b64"])
        d = BASIS / pid
        (d / "vorlage.png").write_bytes(png)
        for alt in (d / "svg").glob("*.svg"):      # variants of the old picture
            alt.unlink()
        _schreiben(pid, status="fertig", bild_stand=int(time.time()))
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as exc:
        _schreiben(pid, status="fehler", fehler=t(f"Bild-Bridge: {exc}", f"image bridge: {exc}"))


def hochladen(lesen, laenge: int) -> dict:
    """New project from an own picture (PNG/JPEG as raw request body)."""
    if not 0 < laenge <= MAX_UPLOAD_BYTES:
        raise LogoFehler(t("Bild fehlt oder ist größer als 15 MB.", "Picture missing or larger than 15 MB."), 413)
    daten = lesen(laenge)
    if not daten.startswith(_KENNUNGEN):
        raise LogoFehler(t("Nur PNG- oder JPEG-Bilder.", "PNG or JPEG pictures only."), 415)
    pid = _neu(t("Eigenes Bild", "Own picture"), "illustration", "upload")
    # Stored under the same name; the vectorizer reads JPEG as well.
    (BASIS / pid / "vorlage.png").write_bytes(daten)
    _schreiben(pid, status="fertig", bild_stand=int(time.time()))
    return status(pid)


# --- SVG ---------------------------------------------------------------------
def svg(pid: str, farben: int, detail: int, transparent: bool) -> bytes:
    """SVG variant from the cache, or vectorized now (sandboxed)."""
    d = _ordner(pid)
    if not (d / "vorlage.png").exists():
        raise LogoFehler(t("Noch kein Bild vorhanden.", "No picture yet."), 409)
    farben, detail = max(2, min(int(farben), 32)), max(1, min(int(detail), 5))
    ziel = d / "svg" / f"{farben}-{detail}-{int(bool(transparent))}.svg"
    if ziel.exists():
        return ziel.read_bytes()
    cmd = SANDBOX + [VEKTOR_PYTHON, "-I", str(VEKTOR_SCRIPT), "--farben", str(farben), "--detail", str(detail)]
    if transparent:
        cmd.append("--transparent")
    with _LOCK:
        r = subprocess.run(cmd, input=(d / "vorlage.png").read_bytes(), capture_output=True,
                           timeout=VEKTOR_TIMEOUT + 30)
    if r.returncode != 0 or b"<svg" not in r.stdout:
        # Only the end of stderr, never picture data (third-party rule: no content in logs).
        raise LogoFehler(t("Vektorisieren fehlgeschlagen: ", "Vectorizing failed: ")
                         + r.stderr.decode(errors="replace")[-300:], 500)
    ziel.write_bytes(r.stdout)
    _schreiben(pid, zuletzt={"farben": farben, "detail": detail, "transparent": bool(transparent)})
    return r.stdout


def vorlage(pid: str) -> bytes:
    datei = _ordner(pid) / "vorlage.png"
    if not datei.exists():
        raise LogoFehler(t("Noch kein Bild vorhanden.", "No picture yet."), 409)
    return datei.read_bytes()


def vorlage_typ(daten: bytes) -> str:
    return "image/png" if daten.startswith(_KENNUNGEN[0]) else "image/jpeg"


# --- Overview ----------------------------------------------------------------
def status(pid: str) -> dict:
    return gespeichert_felder(_meta(pid), "status")


def liste() -> list[dict]:
    aufraeumen()
    if not BASIS.exists():
        return []
    projekte = [json.loads((p / "logo.json").read_text()) for p in BASIS.iterdir() if (p / "logo.json").exists()]
    return [gespeichert_felder(m, "status") for m in sorted(projekte, key=lambda m: m["angelegt"], reverse=True)]


def loeschen(pid: str) -> dict:
    shutil.rmtree(_ordner(pid))
    return {"geloescht": pid}
