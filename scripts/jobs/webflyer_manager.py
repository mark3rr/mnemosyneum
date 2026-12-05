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

import base64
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

from sprache import gespeichert, t  # ADR-0149: messages German/English per request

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

# PBKDF2 like scripts/dienst/website.py -- the CMS (Security::passwortPruefen)
# rejects fewer than 100 000 iterations; 600 000 = OWASP recommendation.
# Own copy, because scripts/dienst/ is private and not in the package.
PBKDF2_ITER = 600_000


def passwort_hash(passwort: str) -> str:
    salz = secrets.token_bytes(16)
    roh = hashlib.pbkdf2_hmac("sha256", passwort.encode(), salz, PBKDF2_ITER)
    return f"pbkdf2_sha256${PBKDF2_ITER}${base64.b64encode(salz).decode()}${base64.b64encode(roh).decode()}"


class WebflyerError(Exception):
    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


# --- Storage helpers -----------------------------------------------------------
def _dir(pid: str) -> Path:
    if not _ID_RE.match(pid or ""):
        raise WebflyerError(t("Unbekanntes Projekt", "unknown website"), 404)
    d = BASE / pid
    if not d.is_dir():
        raise WebflyerError(t("Unbekanntes Projekt", "unknown website"), 404)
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
        raise WebflyerError(t("Unbekanntes Projekt", "unknown website"), 404)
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
                out.append({"id": d.name, **{k: m.get(k) for k in ("name", "kunde", "kunde_id", "status", "geaendert", "live", "testort")},
                            # "status" stays the code the UI decides on; this is what it shows (ADR-0149).
                            "status_text": gespeichert(m.get("status"))})
    return sorted(out, key=lambda p: p.get("geaendert") or "", reverse=True)


def anlegen(name: str, cid: str, kunde_id: str = "") -> dict:
    """New project (one website) of a customer (ADR-0146: customers with webspace login)."""
    name = (name or "").strip()[:80]
    if not name:
        raise WebflyerError(t("Bitte einen Namen für das Projekt angeben", "please enter a name for the website"))
    pid = secrets.token_hex(8)
    d = BASE / pid
    d.mkdir(parents=True, mode=0o700)
    shutil.chown(d, USER, USER)
    kunde = _customers().get(kunde_id, {})
    (d / "meta.json").write_text(json.dumps({"name": name, "kunde_id": kunde_id if kunde else "",
                                             "kunde": kunde.get("name", ""), "besitzer": cid,
                                             "status": "neu", "live": False, "testort": "kunde",
                                             "aufbau": "einseitig",     # ADR-0148: like a flyer, all on one page
                                             "angelegt": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False))
    return status(pid, cid, True)


def status(pid: str, cid: str, admin: bool) -> dict:
    m = _own(pid, cid, admin)
    d = _dir(pid)
    return {"id": pid, **m, "status_text": gespeichert(m.get("status")), "laeuft": pid in _RUNNING,
            "flyer": any(d.glob("flyer.*")), "ausgelesen": (d / "flyer.json").exists(),
            "seiten": _pages(pid), "kontakt": _read(d / "kontakt.json", None),
            "stil": _read(d / "style.json", None), "vorschau": (d / "vorschau" / "start.html").exists(),
            "ticket": ticket(pid), "ziele": _targets(pid), "aufbau": _aufbau(pid),
            **({"admin_passwort": _access(pid)["passwort"], "vorschau_passwort": _access(pid)["vorschau"]}
               if (d / "seiten").is_dir() else {})}


def flyer_hochladen(pid: str, cid: str, admin: bool, filename: str, read, length: int) -> dict:
    _own(pid, cid, admin)
    ext = Path(filename or "").suffix.lower()
    if ext not in FLYER_TYPES:
        raise WebflyerError(t("Bitte ein Bild (JPG, PNG, WebP) oder PDF hochladen", "please upload an image (JPG, PNG, WebP) or a PDF"))
    if not 0 < length <= MAX_FLYER_BYTES:
        raise WebflyerError(t("Datei fehlt oder ist größer als 30 MB", "file missing or larger than 30 MB"))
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
        raise WebflyerError(t("Seitenname: nur Kleinbuchstaben, Ziffern und Bindestrich", "page name: only lower-case letters, digits and hyphens"))
    if not isinstance(text, str) or len(text.encode()) > MAX_PAGE_BYTES:
        raise WebflyerError(t("Seite fehlt oder ist zu lang", "page missing or too long"))
    # The CMS reads its page data (title, menu position) from the front matter.
    if not re.match(r"^---\n.*?\n---\n", text.replace("\r\n", "\n"), re.S):
        raise WebflyerError(t(f"Seite {slug}: Kopfdaten zwischen --- fehlen (titel, navigation, vorlage)", f"page {slug}: header data between --- missing (titel, navigation, vorlage)"))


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
            raise WebflyerError(t("Die Startseite kann nicht gelöscht werden", "the home page can't be deleted"))
        if _PAGE_RE.match(str(slug)):
            (d / "seiten" / f"{slug}.md").unlink(missing_ok=True)
    if isinstance(kontakt, dict):
        _write(d / "kontakt.json", {k: str(kontakt.get(k) or "")[:200] for k in _KONTAKT_KEYS})
    if isinstance(stil, dict):
        _write(d / "style.json", stil)
    return starten(pid, cid, admin, "build")


# --- Layout: one page like the flyer, or the menu/offer as its own page (ADR-0148) ---
_PRODUKTE = "produkte"                     # slug of the menu/offer page


def _aufbau(pid: str) -> str:
    """Chosen layout; projects from before ADR-0148 keep what they have."""
    m = _meta(pid)
    if m.get("aufbau") in ("einseitig", "mehrseitig"):
        return m["aufbau"]
    return "mehrseitig" if (BASE / pid / "seiten" / f"{_PRODUKTE}.md").exists() else "einseitig"


def _split(text: str) -> tuple[str, str]:
    """(front matter incl. ---, body) of a page."""
    m = re.match(r"^(---\n.*?\n---)\n?(.*)$", text.replace("\r\n", "\n"), re.S)
    return (m.group(1), m.group(2)) if m else ("", text)


def _sections(body: str) -> list[str]:
    """Body cut at the "## " headings (the first part may be the intro)."""
    return [p for p in re.split(r"(?m)^(?=## )", body) if p.strip()]


def _front(front: str, key: str) -> str:
    m = re.search(rf"(?m)^{key}:\s*(.*)$", front)
    return m.group(1).strip() if m else ""


def aufbau_setzen(pid: str, cid: str, admin: bool, aufbau: str) -> dict:
    """Switch the layout of an existing website without losing edits: the
    menu/offer section moves between the start page and its own page."""
    _own(pid, cid, admin)
    if aufbau not in ("einseitig", "mehrseitig"):
        raise WebflyerError(t("Aufbau: einseitig oder mehrseitig", "layout: einseitig or mehrseitig"))
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
    d = _dir(pid) / "seiten"
    start_f, prod_f = d / "start.md", d / f"{_PRODUKTE}.md"
    if not start_f.exists():
        raise WebflyerError(t("Erst einen Flyer hochladen", "upload a flyer first"))
    front, body = _split(start_f.read_text())
    teile = _sections(body)
    if aufbau == "einseitig" and prod_f.exists():
        pfront, pbody = _split(prod_f.read_text())
        titel = _front(pfront, "titel") or "Angebot"
        block = f"## {titel}\n\n{pbody.strip()}\n\n"
        # Replace the section that only links to the page; else put it before the opening hours.
        idx = next((i for i, t in enumerate(teile) if f"]({_PRODUKTE})" in t), None)
        if idx is None:
            idx = next((i for i, t in enumerate(teile) if t.startswith(("## Öffnungszeiten", "## Kontakt"))), len(teile))
            teile.insert(idx, block)
        else:
            teile[idx] = block
        prod_f.unlink()
    elif aufbau == "mehrseitig" and not prod_f.exists():
        # The section with the product tables ("| Produkt") becomes its own page.
        idx = next((i for i, t in enumerate(teile) if t.startswith("## ") and "| Produkt" in t), None)
        if idx is not None:
            kopf, _, rest = teile[idx].partition("\n")
            titel = kopf[3:].strip() or "Angebot"
            _write(prod_f, f"---\ntitel: {titel}\nbeschreibung: {_front(front, 'titel')}\nnavigation: 20\n"
                           f"nav_titel: {titel}\nvorlage: seite\n---\n\n{rest.strip()}\n")
            teile[idx] = f"## {titel}\n\nDas ganze Angebot: [{titel}]({_PRODUKTE})\n\n"
    _write(start_f, front + "\n\n" + "".join(t if t.endswith("\n") else t + "\n\n" for t in teile).strip() + "\n")
    _save_meta(pid, aufbau=aufbau)
    return starten(pid, cid, admin, "build")


def neu_aus_flyer(pid: str, cid: str, admin: bool) -> dict:
    """Write the pages again from what was read off the flyer (overwrites edits)."""
    _own(pid, cid, admin)
    if not (_dir(pid) / "flyer.json").exists():
        raise WebflyerError(t("Erst einen Flyer hochladen", "upload a flyer first"))
    return starten(pid, cid, admin, "seiten")


# --- CMS assembly (root) -------------------------------------------------------------
def _website_values(pid: str) -> dict:
    """Name, contact data and design of the site -- the part the site's backend may
    change too (data/website.json, ADR-0147)."""
    d = BASE / pid
    kontakt = _read(d / "kontakt.json", {})
    stil = _read(d / "style.json", {}) or {}
    # Only valid values reach the config; services/website/app/Design.php checks again.
    design = {"thema": "flyer", **{k: v for k, v in (stil.get("farben") or {}).items()
                                   if k in ("primaer", "akzent", "hintergrund", "text") and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v))}}
    if stil.get("schrift"):
        design["schrift"] = str(stil["schrift"])
    return {"site_name": kontakt.get("name") or _meta(pid).get("name") or "Website",
            # Building blocks [[visitenkarte]] / [[karte]] and the vCard read these.
            "visitenkarte": {k: kontakt.get(k, "") for k in _KONTAKT_KEYS} | {"land": "", "mobil": "", "karte_suche": ""},
            "design": design}


def _php_config(pid: str, live: bool = False, basis_url: str = "") -> str:
    """config/config.php of the instance: JSON inside a PHP body, the same form as
    scripts/dienst/website.py. The JSON is escaped for a single-quoted PHP string
    (backslash and quote), so customer text can never break out into PHP code.
    live/basis_url differ per upload target (ADR-0146): the test copy (own or
    customer webspace) is always protected, only the live upload is public."""
    acc = _access(pid)
    site = {
        **_website_values(pid),
        "testmodus": False, "dienst": False,         # a plain website: no order/payment routes
        "suchmaschinen": live,
        # ADR-0145: until switched live, the site on the webspace shows only an
        # "under construction" page; the real pages need the preview password.
        "baustelle": {"aktiv": not live, "passwort_hash": passwort_hash(acc["vorschau"])},
        "admin_passwort_hash": passwort_hash(acc["passwort"]),
        # Unused without "dienst", but the CMS expects a value: a hash nobody knows the key to.
        "worker_token_hash": hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
        "geheimnis": acc["geheimnis"],
        "basis_url": basis_url,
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
    (site / "assets" / "logo.svg").unlink(missing_ok=True)   # monogram comes from the CMS route /logo.svg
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
        # The worker reads the chosen layout from the project (it can't see meta's owner data).
        _write(proj / "aufbau.txt", _aufbau(pid))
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
        raise WebflyerError(t("Unbekannter Schritt", "unknown step"))
    if cmd == "style" and not wish.strip():
        raise WebflyerError(t("Was soll anders werden?", "what should change?"))
    if cmd in ("build", "style") and not (_dir(pid) / "seiten").is_dir():
        raise WebflyerError(t("Erst einen Flyer hochladen", "upload a flyer first"))
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
    _RUNNING.add(pid)
    _save_meta(pid, status={"extract": "liest Flyer", "seiten": "schreibt Seiten", "build": "baut",
                            "style": "passt an"}[cmd], antwort="")
    threading.Thread(target=_run, args=(pid, cmd, wish[:500]), daemon=True).start()
    return status(pid, cid, admin)


# --- Preview -----------------------------------------------------------------------
def vorschau(pid: str, path: str, tkt: str) -> tuple[bytes, str]:
    """Serve the rendered pages (vorschau/<slug>.html) and the site's assets."""
    if not hmac.compare_digest(tkt or "", ticket(pid)):
        raise WebflyerError(t("Kein Zugriff", "no access"), 403)
    d = _dir(pid)
    path = (path or "").strip("/")
    if path.startswith("assets/"):
        name = path[len("assets/"):]
        f = d / "site" / "assets" / name
        if "/" in name or ".." in name or f.suffix.lower() not in ASSET_TYPES or not f.is_file():
            raise WebflyerError(t("Nicht gefunden", "not found"), 404)
        return f.read_bytes(), (mimetypes.guess_type(name)[0] or "application/octet-stream")
    if path in ("design.css", "logo.svg"):      # colours and monogram (rendered CMS routes, ADR-0147)
        return (d / "vorschau" / path).read_bytes(), "text/css; charset=utf-8" if path.endswith(".css") else "image/svg+xml"
    slug = path or "start"
    f = d / "vorschau" / f"{slug}.html"
    if not _PAGE_RE.match(slug) or not f.is_file():
        raise WebflyerError(t("Diese Seite gibt es in der Vorschau nicht", "this page doesn't exist in the preview"), 404)
    return f.read_bytes(), "text/html; charset=utf-8"


# --- Customers and their webspace logins (ADR-0146) ---------------------------------
# A customer = name + webspace login. The login is a connection of
# backup_manager with an id "kunde-..." -- stored root-only in
# /var/lib/mnemo-webflyer/.kunden (never in the repo, Git or own backups), but
# usable by publish_manager like any other connection.
CUSTOMER_DIR = BASE / ".kunden"
CUSTOMERS_FILE = CUSTOMER_DIR / "kunden.json"
SETTINGS_FILE = CUSTOMER_DIR / "einstellungen.json"
_CONN_FIELDS = ("type", "host", "port", "user", "base_path", "password", "key_pem")
_KID_RE = re.compile(r"^k[0-9a-f]{10}$")


def _customers() -> dict:
    return _read(CUSTOMERS_FILE, {})


def _save_customers(data: dict) -> None:
    CUSTOMER_DIR.mkdir(mode=0o700, exist_ok=True)
    CUSTOMERS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    CUSTOMERS_FILE.chmod(0o600)


def kunden_liste() -> list[dict]:
    """Customers with their login data -- without passwords (has_password only)."""
    import backup_manager as bm
    conns = bm.load_connections()
    out = []
    for kid, k in sorted(_customers().items(), key=lambda kv: kv[1].get("name", "").lower()):
        conn = conns.get(k.get("verbindung") or "")
        out.append({"id": kid, **k, "webspace": bm.public_connection(k["verbindung"], conn) if conn else None})
    return out


def kunde_speichern(data: dict) -> dict:
    """Create or update a customer; webspace login fields are optional (a customer
    without own webspace is tested and later hosted elsewhere)."""
    import backup_manager as bm
    kunden = _customers()
    kid = data.get("id") or ""
    if kid and kid not in kunden:
        raise WebflyerError(t("Unbekannter Kunde", "unknown customer"), 404)
    kid = kid or "k" + secrets.token_hex(5)
    name = str(data.get("name") or "").strip()[:80]
    if not name:
        raise WebflyerError(t("Bitte einen Namen für den Kunden angeben", "please enter a name for the customer"))
    k = {**kunden.get(kid, {}), "name": name, "notiz": str(data.get("notiz") or "")[:500],
         "zielordner": str(data.get("zielordner") or "").strip()[:200],
         "adresse": str(data.get("adresse") or "").strip()[:300]}
    ws = data.get("webspace") or {}
    if ws.get("host"):
        try:
            conn = bm.save_connection({**{f: ws.get(f) for f in _CONN_FIELDS}, "kunde": True,
                                       "id": k.get("verbindung") or None, "name": name})   # id becomes "kunde-<name>"
        except bm.BackupError as exc:
            raise WebflyerError(str(exc)) from exc
        k["verbindung"] = conn["id"]
    kunden[kid] = k
    _save_customers(kunden)
    return {"id": kid, **k}


def kunde_testen(kid: str) -> dict:
    import backup_manager as bm
    k = _customers().get(kid)
    if not k or not k.get("verbindung"):
        raise WebflyerError(t("Für diesen Kunden ist kein Webspace hinterlegt", "no webspace stored for this customer"))
    try:
        return bm.test_connection(k["verbindung"])
    except bm.BackupError as exc:
        raise WebflyerError(str(exc)) from exc


def kunde_loeschen(kid: str) -> dict:
    """Delete a customer and his webspace login -- only without websites."""
    import backup_manager as bm
    kunden = _customers()
    if kid not in kunden:
        raise WebflyerError(t("Unbekannter Kunde", "unknown customer"), 404)
    if any(p.get("kunde_id") == kid for p in liste("", True)):
        raise WebflyerError(t("Der Kunde hat noch Websites -- erst diese löschen", "the customer still has websites -- delete them first"))
    k = kunden.pop(kid)
    if k.get("verbindung"):
        try:
            bm.delete_connection(k["verbindung"])
        except bm.BackupError:
            pass                                   # already gone
    _save_customers(kunden)
    return {"geloescht": kid}


def einstellungen() -> dict:
    """Own preview area for test copies (ADR-0146): a connection to MY webspace,
    a base folder and the matching web address."""
    return {"vorschau_verbindung": "", "vorschau_ordner": "", "vorschau_adresse": "", **_read(SETTINGS_FILE, {})}


def einstellungen_speichern(data: dict) -> dict:
    import backup_manager as bm
    neu = {k: str(data.get(k) or "").strip()[:300] for k in ("vorschau_verbindung", "vorschau_ordner", "vorschau_adresse")}
    if neu["vorschau_verbindung"]:
        if neu["vorschau_verbindung"].startswith(bm.CUSTOMER_PREFIX) or neu["vorschau_verbindung"] not in bm.load_connections():
            raise WebflyerError(t("Für den eigenen Vorschau-Bereich bitte eine eigene Verbindung wählen", "please choose one of your own connections for the preview area"))
        if not neu["vorschau_ordner"].strip("/"):
            raise WebflyerError(t("Bitte einen Ordner für den Vorschau-Bereich angeben (nicht das Hauptverzeichnis)", "please enter a folder for the preview area (not the root folder)"))
    CUSTOMER_DIR.mkdir(mode=0o700, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(neu, indent=2, ensure_ascii=False))
    SETTINGS_FILE.chmod(0o600)
    return neu


# --- Publishing ---------------------------------------------------------------------
def _targets(pid: str) -> dict:
    """Where test and live copy go. Live: always the customer's webspace. Test:
    "eigen" = a sub-folder of MY preview area, "kunde" = the customer's webspace."""
    m = _meta(pid)
    k = _customers().get(m.get("kunde_id") or "", {})
    live = {"verbindung": k.get("verbindung", ""), "ordner": m.get("zielordner") or k.get("zielordner", ""),
            "adresse": m.get("adresse") or k.get("adresse", "")}
    if m.get("testort") == "eigen":
        e = einstellungen()
        sub = m.get("test_unterordner") or ""
        test = {"verbindung": e["vorschau_verbindung"], "ordner": f"{e['vorschau_ordner'].strip('/')}/{sub}" if sub else "",
                "adresse": f"{e['vorschau_adresse'].rstrip('/')}/{sub}/" if sub and e["vorschau_adresse"] else ""}
    else:
        test = dict(live)
    return {"test": test, "live": live}


# What the site's backend may change on the webspace (ADR-0147): the pages and
# data/website.json (name, contact, design). Compared before every upload.
_REMOTE_EDITABLE = ("content/pages", "data/website.json")


def _remote_state(target: dict, into: Path) -> None:
    """Fetch the backend-editable files of a site from the webspace into a folder."""
    import backup_manager as bm
    env = bm.rclone_env_for_connection(target["verbindung"])
    base = target["ordner"].strip("/")
    bm._rclone(["copy", bm.remote_spec(target["verbindung"], f"{base}/content/pages"), str(into / "content" / "pages")],
               env, timeout=300)
    bm._rclone(["copyto", bm.remote_spec(target["verbindung"], f"{base}/data/website.json"), str(into / "data" / "website.json")],
               env, timeout=120)


def _files(root: Path) -> dict[str, bytes]:
    out = {}
    for rel in _REMOTE_EDITABLE:
        p = root / rel
        for f in ([p] if p.is_file() else sorted(p.glob("*.md")) if p.is_dir() else []):
            out[str(f.relative_to(root))] = f.read_bytes()
    return out


def _fingerprint(files: dict[str, bytes]) -> dict[str, str]:
    return {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}


def _backend_changes(pid: str, ziel: str, target: dict) -> list[str]:
    """Files changed in the site's backend since the last known state of this
    target -- our last upload or our last take-over (meta "abgleich").
    Without a known state there is nothing to protect."""
    import tempfile
    bekannt = (_meta(pid).get("abgleich") or {}).get(ziel)
    if not bekannt:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        _remote_state(target, Path(tmp))
        remote = _fingerprint(_files(Path(tmp)))
    return sorted(k for k in remote if remote[k] != bekannt.get(k))


def _merke_stand(pid: str, ziel: str, files: dict[str, bytes]) -> None:
    abgleich = {**(_meta(pid).get("abgleich") or {}), ziel: _fingerprint(files)}
    _save_meta(pid, abgleich=abgleich)


def _website_json(pid: str) -> str:
    """data/website.json for the upload: the project's current name, contact and
    design -- so the backend shows the same values as /webflyer after an upload."""
    return json.dumps(_website_values(pid), ensure_ascii=False, indent=2)


def _upload(pid: str, ziel: str, target: dict, ueberschreiben: bool = False) -> dict:
    """Copy the built site into publish_manager's upload area with the config of
    this target and start publishing. publish_manager backs up the old state
    first ("Rückgängig" on the Backup page). Refuses when the site's backend
    changed pages or settings since the last upload (ADR-0147), unless
    "ueberschreiben" is given."""
    import publish_manager
    m = _meta(pid)
    if not target["verbindung"] or not target["ordner"].strip("/"):
        raise WebflyerError(t("Webspace und Zielordner fehlen", "webspace and target folder missing")
                            + (t(" (Kunde)", " (customer)") if ziel == "live" else t(" (Vorschau-Bereich)", " (preview area)")))
    if not ueberschreiben:
        geaendert = _backend_changes(pid, ziel, target)
        if geaendert:
            # The UI recognises this case by status 409 + the word "backend" (both languages).
            liste = ", ".join(geaendert[:6])
            raise WebflyerError(t(f"Auf der Website wurde im Backend etwas geändert ({liste}). Erst „Vom Webspace übernehmen“ "
                                  "– oder bewusst „trotzdem überschreiben“.",
                                  f"Something was changed in the website's backend ({liste}). First \"take over from the "
                                  "webspace\" – or deliberately \"overwrite anyway\"."), 409)
    key = "seite_" + ziel
    site = publish_manager.save_site({"id": m.get(key) or None,
                                      "name": f"Webflyer {m.get('name')} ({'Test' if ziel == 'test' else 'live'})",
                                      "connection": target["verbindung"], "remote_path": target["ordner"],
                                      "source": {"type": "upload"}, "mode": "copy", "url": target["adresse"]})
    snap = publish_manager._uploads_dir(site["id"]) / datetime.now().strftime("%Y%m%d-%H%M%S")
    # data/ holds the CMS's runtime files (rate limits) from the preview render.
    shutil.copytree(_dir(pid) / "site", snap, ignore=shutil.ignore_patterns("data"))
    (snap / "config" / "config.php").write_text(_php_config(pid, live=ziel == "live", basis_url=target["adresse"]))
    # Backend-editable settings travel along (otherwise an old backend value would
    # win over the new one from /webflyer); data/ is closed like on first start.
    (snap / "data").mkdir(exist_ok=True)
    (snap / "data" / ".htaccess").write_text("# Laufzeitdaten (Aufträge, Sitzungen) -- nie abrufbar.\nRequire all denied\n")
    (snap / "data" / "website.json").write_text(_website_json(pid))
    unit = publish_manager.spawn(["publish", site["id"]], "webflyer")
    _save_meta(pid, **{key: site["id"]})
    _merke_stand(pid, ziel, _files(snap))        # what is on the webspace after this upload
    return {"seite": site["id"], "unit": unit, "adresse": target["adresse"]}


def ziel_speichern(pid: str, cid: str, admin: bool, kunde_id: str | None = None, testort: str | None = None,
                   zielordner: str | None = None, adresse: str | None = None) -> dict:
    """Customer, test location and live target of a website."""
    m = _own(pid, cid, admin)
    changes = {}
    if kunde_id is not None:
        if kunde_id and kunde_id not in _customers():
            raise WebflyerError(t("Unbekannter Kunde", "unknown customer"), 404)
        changes.update(kunde_id=kunde_id, kunde=_customers().get(kunde_id, {}).get("name", m.get("kunde", "")))
    if testort is not None:
        if testort not in ("eigen", "kunde"):
            raise WebflyerError(t("Testort: eigen oder kunde", "test location: eigen or kunde"))
        changes["testort"] = testort
        if testort == "eigen" and not m.get("test_unterordner"):
            # Own sub-folder per website; random part, so nobody guesses other test sites.
            changes["test_unterordner"] = (re.sub(r"[^a-z0-9]+", "-", (m.get("name") or "seite").lower()).strip("-")[:30]
                                           + "-" + secrets.token_hex(3))
    if zielordner is not None:
        changes["zielordner"] = zielordner.strip()[:200]
    if adresse is not None:
        changes["adresse"] = adresse.strip()[:300]
    _save_meta(pid, **changes)
    return status(pid, cid, admin)


def _aktuelles_ziel(pid: str) -> tuple[str, dict]:
    """The copy on the web that the backend may have changed: live if live, else the test copy."""
    t = _targets(pid)
    return ("live", t["live"]) if _meta(pid).get("live") else ("test", t["test"])


def uebernehmen(pid: str, cid: str, admin: bool) -> dict:
    """Take over what was changed in the site's backend (pages, name, contact,
    design) into the project, then rebuild -- the counterpart of uploading."""
    import tempfile
    _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
    ziel, target = _aktuelles_ziel(pid)
    if not _meta(pid).get("seite_" + ziel):
        raise WebflyerError(t("Die Website wurde noch nicht hochgeladen", "the website hasn't been uploaded yet"))
    d = _dir(pid)
    with tempfile.TemporaryDirectory() as tmp:
        _remote_state(target, Path(tmp))
        seiten = {f.stem: f.read_text() for f in (Path(tmp) / "content" / "pages").glob("*.md") if _PAGE_RE.match(f.stem)}
        if not seiten:
            raise WebflyerError(t("Auf dem Webspace wurden keine Seiten gefunden", "no pages found on the webspace"))
        for slug, text in seiten.items():
            _check_page(slug, text)
        for old in (d / "seiten").glob("*.md"):
            if old.stem not in seiten:
                old.unlink()                        # deleted in the backend
        w = _read(Path(tmp) / "data" / "website.json", {})
        _merke_stand(pid, ziel, _files(Path(tmp)))  # taken over = known state from now on
    for slug, text in seiten.items():
        _write(d / "seiten" / f"{slug}.md", text)
    if isinstance(w.get("visitenkarte"), dict):
        k = w["visitenkarte"]
        _write(d / "kontakt.json", {key: str(k.get(key) or "")[:200] for key in _KONTAKT_KEYS} |
               {"name": str(w.get("site_name") or k.get("firma") or k.get("name") or "")[:200]})
    if isinstance(w.get("design"), dict):
        stil = _read(d / "style.json", {}) or {}
        farben = {**(stil.get("farben") or {}), **{k: v for k, v in w["design"].items()
                                                    if k in ("primaer", "akzent", "hintergrund", "text")}}
        _write(d / "style.json", {**stil, "farben": farben, **({"schrift": w["design"]["schrift"]} if w["design"].get("schrift") else {})})
    return starten(pid, cid, admin, "build")


def hochladen(pid: str, cid: str, admin: bool, ueberschreiben: bool = False) -> dict:
    """Upload the protected test copy to the chosen test location."""
    _own(pid, cid, admin)
    d = _dir(pid)
    if not (d / "vorschau" / "start.html").exists():
        raise WebflyerError(t("Erst eine Website erzeugen", "create a website first"))
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
    out = _upload(pid, "test", _targets(pid)["test"], ueberschreiben)
    for f in d.glob("flyer.*"):         # the raw flyer is not needed any more (AGENTS.md)
        f.unlink()
    _save_meta(pid, status="im Testbetrieb", live=False)
    return {**out, "hinweis": t("Testkopie wird hochgeladen – geschützt mit dem Vorschau-Passwort.", "Test copy is being uploaded – protected with the preview password.")}


PRUEFPUNKTE = ("impressum", "datenschutz", "preise", "kontakt")   # must all be confirmed before going live


def live_schalten(pid: str, cid: str, admin: bool, live: bool, geprueft: dict | None,
                  ueberschreiben: bool = False) -> dict:
    """Switch the site live on the customer's webspace, or back into test mode.

    Going live needs every check confirmed on the page -- legal texts and prices
    come from a model reading a flyer and must have been read by a human. Live
    always goes to the customer's webspace. A test copy in MY preview area is
    removed then (it is not needed any more and should not linger)."""
    import backup_manager as bm
    m = _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
    if live and not all((geprueft or {}).get(k) for k in PRUEFPUNKTE):
        raise WebflyerError(t("Vor dem Scharfschalten bitte Impressum, Datenschutz, Preise und Kontakt prüfen und abhaken", "before switching live please check and tick imprint, privacy policy, prices and contact"))
    targets = _targets(pid)
    if live:
        out = _upload(pid, "live", targets["live"], ueberschreiben)
        if m.get("testort") == "eigen" and m.get("seite_test") and targets["test"]["ordner"]:
            # Only the website's own random sub-folder below the preview area.
            try:
                env = bm.rclone_env_for_connection(targets["test"]["verbindung"])
                bm._rclone(["purge", bm.remote_spec(targets["test"]["verbindung"], targets["test"]["ordner"])], env, timeout=300)
            except bm.BackupError:
                pass
        _save_meta(pid, live=True, status="live", live_seit=datetime.now().isoformat(timespec="seconds"))
        return {**out, "live": True, "hinweis": t("Die Website ist jetzt öffentlich. Wird hochgeladen (Verlauf: Backup → Seiten veröffentlichen).", "The website is public now. Uploading (history: Backup → publish pages).")}
    # Back to test mode: the customer's site becomes protected again right where it is.
    out = _upload(pid, "test", targets["live"] if m.get("live") else targets["test"], ueberschreiben)
    _save_meta(pid, live=False, status="im Testbetrieb")
    return {**out, "live": False, "hinweis": t("Die Website ist wieder im geschützten Testbetrieb.", "The website is back in protected test mode.")}


def loeschen(pid: str, cid: str, admin: bool) -> dict:
    _own(pid, cid, admin)
    if pid in _RUNNING:
        raise WebflyerError(t("Der Agent arbeitet gerade an diesem Projekt", "the agent is working on this website right now"), 409)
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
