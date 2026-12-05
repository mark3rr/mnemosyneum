"""Webflyer agent: projects, sandboxed worker, preview, hand-over to publishing (ADR-0142).

Imported by scripts/jobs/job_api.py (page /webflyer, API /v1/webflyer/...).
The actual flyer reading and site building happens in
scripts/webflyer/worker.py, started here in a hardened transient systemd unit:

  user mnemo-webflyer, no network at all (PrivateNetwork), read-only system,
  only the own project folder writable, /Mnemosyneum and all data disks
  invisible. The model is reached through the chat-only Ollama gate
  (scripts/agents/lokal_proxy.py, same as the local agent ADR-0141).

Why so strict: a customer's flyer is third-party data (AGENTS.md "Fremde
Daten strikt abkapseln", ADR-0108). It lives only in
/var/lib/mnemo-webflyer/<project> (0700) -- outside the repo, the knowledge
base, Qdrant and all backup jobs. The raw flyer is deleted once the site is
handed over to publishing; whole projects expire after PROJECT_MAX_AGE_DAYS.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
BASE = Path("/var/lib/mnemo-webflyer")
USER = "mnemo-webflyer"
WORKER_SRC = REPO / "scripts" / "webflyer"
GATE = REPO / "scripts" / "agents" / "lokal_proxy.py"
MAX_FLYER_BYTES = 30 * 1024 ** 2
FLYER_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
PROJECT_MAX_AGE_DAYS = 90      # untouched projects are deleted after this
WORKER_TIMEOUT = "15min"       # model swaps (vision <-> text) take a while
SITE_FILES = {"index.html", "impressum.html", "datenschutz.html", "style.css"}
_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_RUNNING: set[str] = set()     # projects with a worker running right now


class WebflyerError(Exception):
    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


# --- Storage helpers -----------------------------------------------------------
def _dir(pid: str) -> Path:
    if not _ID_RE.match(pid or ""):
        raise WebflyerError("Unbekanntes Projekt", 404)
    d = BASE / pid
    if not d.is_dir():
        raise WebflyerError("Unbekanntes Projekt", 404)
    return d


def _read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _meta(pid: str) -> dict:
    return _read(_dir(pid) / "meta.json", {})


def _save_meta(pid: str, **changes) -> dict:
    m = {**_meta(pid), **changes, "geaendert": datetime.now().isoformat(timespec="seconds")}
    (BASE / pid / "meta.json").write_text(json.dumps(m, indent=2, ensure_ascii=False))
    return m


def _secret() -> bytes:
    f = BASE / ".secret"
    if not f.exists():
        f.write_bytes(secrets.token_bytes(32))
        f.chmod(0o600)
    return f.read_bytes()


def ticket(pid: str) -> str:
    """Preview links work without the API key (iframe), but only with this ticket."""
    return hmac.new(_secret(), pid.encode(), hashlib.sha256).hexdigest()[:32]


def _own(pid: str, cid: str, admin: bool) -> dict:
    m = _meta(pid)
    if not admin and m.get("besitzer") != cid:
        raise WebflyerError("Unbekanntes Projekt", 404)
    return m


# --- Projects ------------------------------------------------------------------
def liste(cid: str, admin: bool) -> list[dict]:
    if not BASE.exists():
        return []
    out = []
    for d in sorted(BASE.iterdir()):
        if _ID_RE.match(d.name):
            m = _read(d / "meta.json", {})
            if admin or m.get("besitzer") == cid:
                out.append({"id": d.name, **{k: m.get(k) for k in ("name", "status", "geaendert", "seite")}})
    return sorted(out, key=lambda p: p.get("geaendert") or "", reverse=True)


def anlegen(name: str, cid: str) -> dict:
    name = (name or "").strip()[:80]
    if not name:
        raise WebflyerError("Bitte einen Namen für das Projekt angeben")
    pid = secrets.token_hex(8)
    d = BASE / pid
    d.mkdir(parents=True, mode=0o700)
    shutil.chown(d, USER, USER)
    (d / "meta.json").write_text(json.dumps({"name": name, "besitzer": cid, "status": "neu",
                                             "angelegt": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False))
    return status(pid, cid, True)


def status(pid: str, cid: str, admin: bool) -> dict:
    m = _own(pid, cid, admin)
    d = _dir(pid)
    return {"id": pid, **m, "laeuft": pid in _RUNNING,
            "flyer": any(d.glob("flyer.*")), "inhalt": _read(d / "content.json", None),
            "stil": _read(d / "style.json", None), "vorschau": (d / "site" / "index.html").exists(),
            "ticket": ticket(pid)}


def flyer_hochladen(pid: str, cid: str, admin: bool, filename: str, read, length: int) -> dict:
    _own(pid, cid, admin)
    ext = Path(filename or "").suffix.lower()
    if ext not in FLYER_TYPES:
        raise WebflyerError("Bitte ein Bild (JPG, PNG, WebP) oder PDF hochladen")
    if not 0 < length <= MAX_FLYER_BYTES:
        raise WebflyerError("Datei fehlt oder ist größer als 30 MB")
    d = _dir(pid)
    for old in d.glob("flyer*"):
        old.unlink()
    f = d / f"flyer{ext}"
    f.write_bytes(read(length))
    shutil.chown(f, USER, USER)
    f.chmod(0o600)
    _save_meta(pid, status="flyer da")
    return starten(pid, cid, admin, "extract")


def inhalt_speichern(pid: str, cid: str, admin: bool, inhalt: dict | None, stil: dict | None) -> dict:
    _own(pid, cid, admin)
    d = _dir(pid)
    for name, data in (("content.json", inhalt), ("style.json", stil)):
        if isinstance(data, dict):
            (d / name).write_text(json.dumps(data, indent=2, ensure_ascii=False))
            shutil.chown(d / name, USER, USER)
    return starten(pid, cid, admin, "build")


# --- Sandboxed worker ------------------------------------------------------------
def _sandbox_cmd(pid: str, sock: Path, args: list[str]) -> list[str]:
    proj = BASE / pid
    return ["systemd-run", "--quiet", "--collect", "--wait", "--pipe",
            "-p", f"User={USER}", "-p", f"Group={USER}",
            "-p", "PrivateNetwork=yes", "-p", "PrivateTmp=yes", "-p", "PrivateDevices=yes",
            "-p", "ProtectSystem=strict", "-p", "ProtectHome=yes", "-p", "ProtectProc=invisible",
            "-p", "NoNewPrivileges=yes", "-p", "RestrictSUIDSGID=yes",
            "-p", "TemporaryFileSystem=/srv", "-p", f"TemporaryFileSystem={BASE}",
            "-p", f"BindPaths={proj}", "-p", f"BindReadOnlyPaths={BASE}/.bin",
            "-p", f"InaccessiblePaths={REPO}", "-p", "InaccessiblePaths=-/var/lib/mnemo-dienst",
            "-p", "InaccessiblePaths=-/run/docker.sock",
            "-p", "MemoryMax=3G", "-p", f"RuntimeMaxSec={WORKER_TIMEOUT}",
            "-p", f"Environment=MNEMO_OLLAMA_SOCKET={sock}", "-p", "Environment=HOME=/tmp",
            "--working-directory", str(proj),
            "python3", f"{BASE}/.bin/worker.py", *args]


def _run(pid: str, cmd: str, wish: str) -> None:
    proj = BASE / pid
    sock = proj / ".ollama.sock"
    gate = None
    try:
        # Fresh worker code for every run (root-owned, read-only inside).
        shutil.rmtree(BASE / ".bin", ignore_errors=True)
        shutil.copytree(WORKER_SRC, BASE / ".bin", ignore=shutil.ignore_patterns("__pycache__"))
        uid = int(subprocess.run(["id", "-u", USER], capture_output=True, text=True).stdout)
        gate = subprocess.Popen(["python3", str(GATE), str(sock), str(uid)])
        for _ in range(50):
            if sock.exists():
                break
            time.sleep(0.1)
        r = subprocess.run(_sandbox_cmd(pid, sock, [cmd, str(proj), *([wish] if wish else [])]),
                           capture_output=True, text=True)
        antwort = next((l[9:] for l in r.stdout.splitlines() if l.startswith("ANTWORT: ")), "")
        _save_meta(pid, status="fertig" if r.returncode == 0 else "fehler",
                   protokoll=(r.stdout + r.stderr)[-3000:], antwort=antwort)
    except Exception as exc:  # noqa: BLE001 -- shown on the page instead of a silent failure
        _save_meta(pid, status="fehler", protokoll=str(exc))
    finally:
        if gate:
            gate.terminate()
        sock.unlink(missing_ok=True)
        _RUNNING.discard(pid)


def starten(pid: str, cid: str, admin: bool, cmd: str, wish: str = "") -> dict:
    _own(pid, cid, admin)
    if cmd not in ("extract", "build", "style"):
        raise WebflyerError("Unbekannter Schritt")
    if cmd == "style" and not wish.strip():
        raise WebflyerError("Was soll anders werden?")
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    _RUNNING.add(pid)
    _save_meta(pid, status={"extract": "liest Flyer", "build": "baut", "style": "passt an"}[cmd], antwort="")
    threading.Thread(target=_run, args=(pid, cmd, wish[:500]), daemon=True).start()
    return status(pid, cid, admin)


# --- Preview -----------------------------------------------------------------------
def vorschau(pid: str, name: str, tkt: str) -> tuple[bytes, str]:
    if not hmac.compare_digest(tkt or "", ticket(pid)) or name not in SITE_FILES:
        raise WebflyerError("Kein Zugriff", 403)
    f = _dir(pid) / "site" / name
    if not f.exists():
        raise WebflyerError("Noch keine Vorschau", 404)
    data = f.read_bytes()
    if name.endswith(".html"):
        # The site links its files relatively (style.css, impressum.html) -- correct
        # for the webspace, but in the preview every request needs the ticket.
        data = re.sub(rb'(href|src)="((?:index|impressum|datenschutz)\.html|style\.css)"',
                      lambda m: m.group(1) + b'="' + m.group(2) + b"?ticket=" + tkt.encode() + b'"', data)
    return data, (mimetypes.guess_type(name)[0] or "text/plain") + "; charset=utf-8"


# --- Hand-over to "Seiten veröffentlichen" ------------------------------------------
def uebergeben(pid: str, cid: str, admin: bool, verbindung: str, zielordner: str, adresse: str) -> dict:
    """Create/update a publish site and give it the current site files as an upload.

    Publishing itself (preview of changes, upload, undo) stays on the /backup page.
    The raw flyer is deleted now: the site is the deliverable (AGENTS.md)."""
    import publish_manager  # local import: only needed here, keeps start-up light
    m = _own(pid, cid, admin)
    d = _dir(pid)
    if not (d / "site" / "index.html").exists():
        raise WebflyerError("Erst eine Website erzeugen")
    site = publish_manager.save_site({"id": m.get("seite") or None, "name": f"Webflyer {m.get('name')}",
                                      "connection": verbindung, "remote_path": zielordner,
                                      "source": {"type": "upload"}, "mode": "copy", "url": adresse})
    snap = publish_manager._uploads_dir(site["id"]) / datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copytree(d / "site", snap)
    for f in d.glob("flyer*"):
        f.unlink()
    _save_meta(pid, seite=site["id"], status="übergeben")
    return {"seite": site["id"], "hinweis": "Auf der Seite „Backup → Seiten veröffentlichen“ prüfen und hochladen."}


def loeschen(pid: str, cid: str, admin: bool) -> dict:
    _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    shutil.rmtree(_dir(pid))
    return {"geloescht": pid}


def aufraeumen() -> list[str]:
    """Delete projects untouched for PROJECT_MAX_AGE_DAYS (called by the job API daily)."""
    weg, grenze = [], time.time() - PROJECT_MAX_AGE_DAYS * 86400
    for d in BASE.glob("*"):
        if _ID_RE.match(d.name) and (d / "meta.json").exists() and (d / "meta.json").stat().st_mtime < grenze:
            shutil.rmtree(d, ignore_errors=True)
            weg.append(d.name)
    return weg
