"""Webflyer agent: projects, sandboxed worker, CMS assembly, preview, publishing (ADR-0142, ADR-0145).

Imported by scripts/jobs/job_api.py (page /webflyer, API /v1/webflyer/...).
Reading the flyer, writing the pages and rendering the preview happens in
scripts/webflyer/worker.py, started here in a hardened transient systemd unit:

  user mnemo-webflyer, no network at all (PrivateNetwork), read-only system,
  only the own project folder writable, /Mnemosyneum and all data disks
  invisible. The model is reached through the chat-only Ollama gate
  (scripts/agents/lokal_proxy.py, same as the local agent ADR-0141).

What a project becomes (ADR-0145): a complete instance of the own flat-file
CMS (services/website, ADR-0109) -- Markdown pages, the "flyer" theme in the
flyer's colours and font, two-click Google map, imprint, privacy policy and an
admin area (/admin) with its own password. This module (root) assembles the
instance: CMS code from the repository + the project's pages + config.php.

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
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
BASE = Path("/var/lib/mnemo-webflyer")
ACCESS_DIR = BASE / ".zugang"      # root-only: admin passwords of the sites (outside every sandbox)
USER = "mnemo-webflyer"
WORKER_SRC = REPO / "scripts" / "webflyer"
GATE = REPO / "scripts" / "agents" / "lokal_proxy.py"
CMS_SRC = REPO / "services" / "website"
CMS_CODE = ("app", "assets", "config")                      # folders copied as they are
CMS_FILES = ("index.php", ".htaccess", ".user.ini")
CMS_GUARDS = ("content/.htaccess", "media/.htaccess")       # keep the private folders closed
MAX_FLYER_BYTES = 30 * 1024 ** 2
MAX_PAGE_BYTES = 200_000           # one Markdown page; more is a mistake, not a page
FLYER_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
PROJECT_MAX_AGE_DAYS = 90          # untouched projects are deleted after this
WORKER_TIMEOUT = "15min"           # model swaps (vision <-> text) take a while
ASSET_TYPES = {".css", ".js", ".svg", ".png", ".jpg", ".webp", ".ico"}
_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_PAGE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
_KONTAKT_KEYS = ("name", "firma", "titel", "email", "telefon", "strasse", "plz", "ort", "web")
_RUNNING: set[str] = set()         # projects with a worker running right now

sys.path.insert(0, str(REPO / "scripts" / "dienst"))
from website import passwort_hash  # noqa: E402 -- same PBKDF2 format the CMS checks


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


def _write(path: Path, data, owner: bool = True) -> None:
    """Write JSON/text into a project and hand it to the worker user."""
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False))
    if owner:
        shutil.chown(path, USER, USER)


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


def _access(pid: str) -> dict:
    """Admin password, preview password (test mode) and form secret of the
    project's CMS, created once. Root-only file outside the project folder, so
    the sandbox never sees it."""
    ACCESS_DIR.mkdir(mode=0o700, exist_ok=True)
    f = ACCESS_DIR / f"{pid}.json"
    data = _read(f, None) or {}
    neu = {"passwort": secrets.token_urlsafe(12), "geheimnis": secrets.token_hex(32),
           # Short and readable: the owner passes it to the customer for checking.
           "vorschau": "-".join(secrets.token_hex(2) for _ in range(3))}
    if any(k not in data for k in neu):          # projects from before ADR-0145 get the missing keys
        data = {**neu, **data}
        f.write_text(json.dumps(data))
        f.chmod(0o600)
    return data


def _pages(pid: str) -> dict[str, str]:
    d = _dir(pid) / "seiten"
    return {p.stem: p.read_text() for p in sorted(d.glob("*.md"))} if d.is_dir() else {}


# --- Projects ------------------------------------------------------------------
def liste(cid: str, admin: bool) -> list[dict]:
    if not BASE.exists():
        return []
    out = []
    for d in sorted(BASE.iterdir()):
        if _ID_RE.match(d.name):
            m = _read(d / "meta.json", {})
            if admin or m.get("besitzer") == cid:
                out.append({"id": d.name, **{k: m.get(k) for k in ("name", "kunde", "status", "geaendert", "seite", "live")}})
    return sorted(out, key=lambda p: p.get("geaendert") or "", reverse=True)


def anlegen(name: str, cid: str, kunde: str = "") -> dict:
    """New project (one website). "kunde" groups several sites of one customer on the page."""
    name = (name or "").strip()[:80]
    if not name:
        raise WebflyerError("Bitte einen Namen für das Projekt angeben")
    pid = secrets.token_hex(8)
    d = BASE / pid
    d.mkdir(parents=True, mode=0o700)
    shutil.chown(d, USER, USER)
    (d / "meta.json").write_text(json.dumps({"name": name, "kunde": (kunde or name).strip()[:80], "besitzer": cid,
                                             "status": "neu", "live": False,
                                             "angelegt": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False))
    return status(pid, cid, True)


def status(pid: str, cid: str, admin: bool) -> dict:
    m = _own(pid, cid, admin)
    d = _dir(pid)
    return {"id": pid, **m, "laeuft": pid in _RUNNING,
            "flyer": any(d.glob("flyer.*")), "ausgelesen": (d / "flyer.json").exists(),
            "seiten": _pages(pid), "kontakt": _read(d / "kontakt.json", None),
            "stil": _read(d / "style.json", None), "vorschau": (d / "vorschau" / "start.html").exists(),
            "ticket": ticket(pid),
            **({"admin_passwort": _access(pid)["passwort"], "vorschau_passwort": _access(pid)["vorschau"]}
               if (d / "seiten").is_dir() else {})}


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


# --- Editing: pages, contact data, style -------------------------------------------
def _check_page(slug: str, text: str) -> None:
    if not _PAGE_RE.match(slug or ""):
        raise WebflyerError("Seitenname: nur Kleinbuchstaben, Ziffern und Bindestrich")
    if not isinstance(text, str) or len(text.encode()) > MAX_PAGE_BYTES:
        raise WebflyerError("Seite fehlt oder ist zu lang")
    # The CMS reads its page data (title, menu position) from the front matter.
    if not re.match(r"^---\n.*?\n---\n", text.replace("\r\n", "\n"), re.S):
        raise WebflyerError(f"Seite {slug}: Kopfdaten zwischen --- fehlen (titel, navigation, vorlage)")


def speichern(pid: str, cid: str, admin: bool, seiten: dict | None = None, kontakt: dict | None = None,
              stil: dict | None = None, loeschen: list | None = None) -> dict:
    """Save edited pages / contact data / style (page editor, coder chat), then rebuild."""
    _own(pid, cid, admin)
    d = _dir(pid)
    if seiten:
        (d / "seiten").mkdir(exist_ok=True)
        shutil.chown(d / "seiten", USER, USER)
        for slug, text in seiten.items():
            _check_page(slug, text)
        for slug, text in seiten.items():
            _write(d / "seiten" / f"{slug}.md", text.replace("\r\n", "\n").rstrip() + "\n")
    for slug in loeschen or []:
        if slug == "start":
            raise WebflyerError("Die Startseite kann nicht gelöscht werden")
        if _PAGE_RE.match(str(slug)):
            (d / "seiten" / f"{slug}.md").unlink(missing_ok=True)
    if isinstance(kontakt, dict):
        _write(d / "kontakt.json", {k: str(kontakt.get(k) or "")[:200] for k in _KONTAKT_KEYS})
    if isinstance(stil, dict):
        _write(d / "style.json", stil)
    return starten(pid, cid, admin, "build")


def neu_aus_flyer(pid: str, cid: str, admin: bool) -> dict:
    """Write the pages again from what was read off the flyer (overwrites edits)."""
    _own(pid, cid, admin)
    if not (_dir(pid) / "flyer.json").exists():
        raise WebflyerError("Erst einen Flyer hochladen")
    return starten(pid, cid, admin, "seiten")


# --- CMS assembly (root) -------------------------------------------------------------
def _php_config(pid: str) -> str:
    """config/config.php of the instance: JSON inside a PHP body, the same form as
    scripts/dienst/website.py. The JSON is escaped for a single-quoted PHP string
    (backslash and quote), so customer text can never break out into PHP code."""
    d = BASE / pid
    kontakt = _read(d / "kontakt.json", {})
    farben = (_read(d / "style.json", {}) or {}).get("farben") or {}
    acc = _access(pid)
    live = bool(_meta(pid).get("live"))
    primaer = farben.get("primaer") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(farben.get("primaer"))) else "#2b6cb0"
    site = {
        "site_name": kontakt.get("name") or _meta(pid).get("name") or "Website",
        "testmodus": False, "dienst": False,         # a plain website: no order/payment routes
        "suchmaschinen": live,
        # ADR-0145: until switched live, the site on the webspace shows only an
        # "under construction" page; the real pages need the preview password.
        "baustelle": {"aktiv": not live, "passwort_hash": passwort_hash(acc["vorschau"])},
        "admin_passwort_hash": passwort_hash(acc["passwort"]),
        # Unused without "dienst", but the CMS expects a value: a hash nobody knows the key to.
        "worker_token_hash": hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
        "geheimnis": acc["geheimnis"],
        "basis_url": _meta(pid).get("adresse", ""),
        # Building blocks [[visitenkarte]] / [[karte]] and the vCard read these.
        "visitenkarte": {k: kontakt.get(k, "") for k in _KONTAKT_KEYS} | {"land": "", "mobil": "", "karte_suche": ""},
        "design": {"thema": "flyer", "primaer": primaer},
    }
    data = json.dumps(site, ensure_ascii=False).replace("\\", "\\\\").replace("'", "\\'")
    return ("<?php\n// Generated by scripts/jobs/webflyer_manager.py (ADR-0145) -- regenerated on every build.\n"
            "defined('MNEMO_CMS') || exit;\n"
            f"return json_decode('{data}', true);\n")


def _assemble(pid: str) -> None:
    """site/ = CMS code from the repository + the project's pages + config.php.
    Rebuilt from scratch every time, so a CMS update reaches every project."""
    d = BASE / pid
    site = d / "site"
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir()
    for name in CMS_FILES:
        shutil.copy2(CMS_SRC / name, site / name)
    for folder in CMS_CODE:
        shutil.copytree(CMS_SRC / folder, site / folder, ignore=shutil.ignore_patterns("config.php", "*.tmp*"))
    for guard in CMS_GUARDS:
        (site / guard).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CMS_SRC / guard, site / guard)
    pages = site / "content" / "pages"
    pages.mkdir(parents=True)
    for p in (d / "seiten").glob("*.md"):
        if _PAGE_RE.match(p.stem):
            shutil.copy2(p, pages / p.name)
    (site / "assets" / "logo.svg").unlink(missing_ok=True)   # the worker writes the site's own monogram
    (site / "config" / "config.php").write_text(_php_config(pid))
    subprocess.run(["chown", "-R", f"{USER}:{USER}", str(site)], check=True)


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
            "-p", f"Environment=MNEMO_WEBFLYER_PREVIEW_BASE=/v1/webflyer/{pid}/vorschau/{ticket(pid)}",
            "--working-directory", str(proj),
            "python3", f"{BASE}/.bin/worker.py", *args]


def _run(pid: str, cmd: str, wish: str) -> None:
    """One job: optional model step (extract/seiten/style), then assemble + build."""
    proj = BASE / pid
    sock = proj / ".ollama.sock"
    gate, log = None, []
    try:
        # Fresh worker code for every run (root-owned, read-only inside).
        shutil.rmtree(BASE / ".bin", ignore_errors=True)
        shutil.copytree(WORKER_SRC, BASE / ".bin", ignore=shutil.ignore_patterns("__pycache__"))
        antwort = ""
        if cmd != "build":
            uid = int(subprocess.run(["id", "-u", USER], capture_output=True, text=True).stdout)
            gate = subprocess.Popen(["python3", str(GATE), str(sock), str(uid)])
            for _ in range(50):
                if sock.exists():
                    break
                time.sleep(0.1)
            r = subprocess.run(_sandbox_cmd(pid, sock, [cmd, str(proj), *([wish] if wish else [])]),
                               capture_output=True, text=True)
            log.append(r.stdout + r.stderr)
            antwort = next((l[9:] for l in r.stdout.splitlines() if l.startswith("ANTWORT: ")), "")
            if r.returncode != 0:
                raise RuntimeError("Schritt fehlgeschlagen")
        _save_meta(pid, status="baut")
        _assemble(pid)
        r = subprocess.run(_sandbox_cmd(pid, sock, ["build", str(proj)]), capture_output=True, text=True)
        log.append(r.stdout + r.stderr)
        _save_meta(pid, status="fertig" if r.returncode == 0 else "fehler",
                   protokoll="\n".join(log)[-3000:], antwort=antwort)
    except Exception as exc:  # noqa: BLE001 -- shown on the page instead of a silent failure
        _save_meta(pid, status="fehler", protokoll=("\n".join(log) + f"\n{exc}")[-3000:])
    finally:
        if gate:
            gate.terminate()
        sock.unlink(missing_ok=True)
        _RUNNING.discard(pid)


def starten(pid: str, cid: str, admin: bool, cmd: str, wish: str = "") -> dict:
    _own(pid, cid, admin)
    if cmd not in ("extract", "seiten", "build", "style"):
        raise WebflyerError("Unbekannter Schritt")
    if cmd == "style" and not wish.strip():
        raise WebflyerError("Was soll anders werden?")
    if cmd in ("build", "style") and not (_dir(pid) / "seiten").is_dir():
        raise WebflyerError("Erst einen Flyer hochladen")
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    _RUNNING.add(pid)
    _save_meta(pid, status={"extract": "liest Flyer", "seiten": "schreibt Seiten", "build": "baut",
                            "style": "passt an"}[cmd], antwort="")
    threading.Thread(target=_run, args=(pid, cmd, wish[:500]), daemon=True).start()
    return status(pid, cid, admin)


# --- Preview -----------------------------------------------------------------------
def vorschau(pid: str, path: str, tkt: str) -> tuple[bytes, str]:
    """Serve the rendered pages (vorschau/<slug>.html) and the site's assets."""
    if not hmac.compare_digest(tkt or "", ticket(pid)):
        raise WebflyerError("Kein Zugriff", 403)
    d = _dir(pid)
    path = (path or "").strip("/")
    if path.startswith("assets/"):
        name = path[len("assets/"):]
        f = d / "site" / "assets" / name
        if "/" in name or ".." in name or f.suffix.lower() not in ASSET_TYPES or not f.is_file():
            raise WebflyerError("Nicht gefunden", 404)
        return f.read_bytes(), (mimetypes.guess_type(name)[0] or "application/octet-stream")
    slug = path or "start"
    f = d / "vorschau" / f"{slug}.html"
    if not _PAGE_RE.match(slug) or not f.is_file():
        raise WebflyerError("Diese Seite gibt es in der Vorschau nicht", 404)
    return f.read_bytes(), "text/html; charset=utf-8"


# --- Publishing ---------------------------------------------------------------------
def uebergeben(pid: str, cid: str, admin: bool, verbindung: str, zielordner: str, adresse: str,
               sofort: bool = False) -> dict:
    """Create/update a publish site, give it the current CMS instance as an upload
    and -- with "sofort" -- upload it to the webspace right away.

    Publishing itself (backup of the old state, upload, undo) is publish_manager's
    job, the same as on the /backup page. The raw flyer is deleted now: the site
    is the deliverable (AGENTS.md)."""
    import publish_manager  # local import: only needed here, keeps start-up light
    m = _own(pid, cid, admin)
    d = _dir(pid)
    if not (d / "vorschau" / "start.html").exists():
        raise WebflyerError("Erst eine Website erzeugen")
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    if adresse and adresse != m.get("adresse"):
        # The public address goes into the CMS config (search engines, links in the vCard).
        _save_meta(pid, adresse=adresse.strip()[:300])
        _assemble(pid)
    site = publish_manager.save_site({"id": m.get("seite") or None, "name": f"Webflyer {m.get('name')}",
                                      "connection": verbindung, "remote_path": zielordner,
                                      "source": {"type": "upload"}, "mode": "copy", "url": adresse})
    snap = publish_manager._uploads_dir(site["id"]) / datetime.now().strftime("%Y%m%d-%H%M%S")
    # data/ holds the CMS's runtime files (rate limits) from the preview render.
    shutil.copytree(d / "site", snap, ignore=shutil.ignore_patterns("data"))
    for f in d.glob("flyer.*"):
        f.unlink()
    _save_meta(pid, seite=site["id"], status="übergeben")
    if sofort:
        unit = publish_manager.spawn(["publish", site["id"]], "webflyer")
        return {"seite": site["id"], "unit": unit,
                "hinweis": "Wird jetzt hochgeladen. Verlauf und „Rückgängig“: Backup → Seiten veröffentlichen."}
    return {"seite": site["id"], "hinweis": "Auf der Seite „Backup → Seiten veröffentlichen“ prüfen und hochladen."}


PRUEFPUNKTE = ("impressum", "datenschutz", "preise", "kontakt")   # must all be confirmed before going live


def live_schalten(pid: str, cid: str, admin: bool, live: bool, geprueft: dict | None) -> dict:
    """Switch the site live (no test mode, indexable) or back into test mode.

    Going live needs every check confirmed on the page -- legal texts and prices
    come from a model reading a flyer and must have been read by a human. If the
    site already has a webspace target, the changed configuration is uploaded
    right away."""
    import publish_manager
    m = _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    if live and not all((geprueft or {}).get(k) for k in PRUEFPUNKTE):
        raise WebflyerError("Vor dem Scharfschalten bitte Impressum, Datenschutz, Preise und Kontakt prüfen und abhaken")
    _save_meta(pid, live=bool(live), live_seit=datetime.now().isoformat(timespec="seconds") if live else "")
    _assemble(pid)
    if not m.get("seite"):
        return {"live": live, "hinweis": "Gespeichert. Wirkt auf dem Webspace beim nächsten Hochladen."}
    snap = publish_manager._uploads_dir(m["seite"]) / datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copytree(_dir(pid) / "site", snap, ignore=shutil.ignore_patterns("data"))
    unit = publish_manager.spawn(["publish", m["seite"]], "webflyer")
    return {"live": live, "unit": unit,
            "hinweis": ("Die Website ist jetzt öffentlich." if live else "Die Website ist wieder im geschützten Testbetrieb.")
                       + " Wird hochgeladen (Verlauf: Backup → Seiten veröffentlichen)."}


def loeschen(pid: str, cid: str, admin: bool) -> dict:
    _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError("Der Agent arbeitet gerade an diesem Projekt", 409)
    shutil.rmtree(_dir(pid))
    (ACCESS_DIR / f"{pid}.json").unlink(missing_ok=True)
    return {"geloescht": pid}


def aufraeumen() -> list[str]:
    """Delete projects untouched for PROJECT_MAX_AGE_DAYS (called by the job API daily)."""
    weg, grenze = [], time.time() - PROJECT_MAX_AGE_DAYS * 86400
    for d in BASE.glob("*"):
        if _ID_RE.match(d.name) and (d / "meta.json").exists() and (d / "meta.json").stat().st_mtime < grenze:
            shutil.rmtree(d, ignore_errors=True)
            (ACCESS_DIR / f"{d.name}.json").unlink(missing_ok=True)
            weg.append(d.name)
    return weg
