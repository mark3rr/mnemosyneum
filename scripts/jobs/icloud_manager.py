"""iCloud-Synchronisierung ohne Mac (ADR-0092).

Zwei getrennte, einseitige Wege (iCloud -> Mnemosyneum, nie zurück):

- **Fotos:** Container `icloudpd` (compose/medien/icloudpd.yml). Die Apple-ID
  steht in compose/medien/icloudpd.env; Passwort und Zwei-Faktor-Code gibt
  man in der Weboberfläche von icloudpd ein (Port 10443) -- das Passwort
  wird nirgends gespeichert.
- **iCloud Drive:** rclone (Backend `iclouddrive`, ab 1.69) mit eigener
  rclone.conf unter config/mnemo/icloud/ (0600, gitignored), weil rclone
  nach dem Zwei-Faktor-Code Sitzungs-Token dauerhaft zurückschreibt. Das
  Apple-Passwort liegt dort rclone-typisch nur "obscured" (umkehrbar) --
  dokumentierte Einschränkung. Abgleich täglich per systemd-Timer und auf
  Knopfdruck: `rclone sync` mit --backup-dir, d. h. was in iCloud Drive
  gelöscht/überschrieben wird, wandert hier in einen datierten Ordner statt
  zu verschwinden.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = Path("/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive")
PHOTOS_DIR = ARCHIVE / "media" / "photos" / "icloud"
DRIVE_DIR = ARCHIVE / "documents" / "iCloud-Drive"
DRIVE_TRASH = ARCHIVE / "documents" / "iCloud-Drive-geloescht"

CONFIG_DIR = REPO_ROOT / "config" / "mnemo" / "icloud"
STATE_FILE = CONFIG_DIR / "state.json"
RCLONE_CONF = CONFIG_DIR / "rclone.conf"
REMOTE = "icloud"

COMPOSE_FILE = REPO_ROOT / "compose" / "medien" / "icloudpd.yml"
ENV_FILE = REPO_ROOT / "compose" / "medien" / "icloudpd.env"
COMPOSE_PROJECT = "medien-icloud"

RUNTIME_DIR = REPO_ROOT / "generated" / "icloud"
DRIVE_LOG = RUNTIME_DIR / "drive-sync.log"
DRIVE_RESULT = RUNTIME_DIR / "drive-last.json"
SYNC_SCRIPT = REPO_ROOT / "scripts" / "icloud-drive-sync.sh"
SYNC_UNIT = "mnemo-icloud-drive-sync"

APPLE_ID_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ICloudError(Exception):
    pass


# --- Hilfen ------------------------------------------------------------------
def _ensure_dirs() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(state: dict) -> None:
    _ensure_dirs()
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1))
    os.chmod(tmp, 0o600)
    tmp.replace(STATE_FILE)


def _run(cmd: list[str], timeout: int = 120, input_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input_text)


def _rclone(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    _ensure_dirs()
    r = _run(["rclone", *args, "--config", str(RCLONE_CONF)], timeout=timeout)
    if RCLONE_CONF.exists():
        os.chmod(RCLONE_CONF, 0o600)
    return r


def _rclone_question(r: subprocess.CompletedProcess) -> dict | None:
    """rclone --non-interactive gibt die nächste Rückfrage als JSON aus."""
    out = (r.stdout or "").strip()
    start = out.find("{")
    if start < 0:
        return None
    try:
        q = json.loads(out[start:])
    except json.JSONDecodeError:
        return None
    return q if q.get("State") else None


def _apple_error(text: str) -> str:
    t = text or ""
    if "-20101" in t or "Check the account information" in t:
        return "Apple-ID oder Passwort falsch."
    if "-20209" in t or "locked" in t.lower():
        return "Das Apple-Konto ist gesperrt -- bitte auf iforgot.apple.com entsperren."
    if "ADP" in t or "Advanced Data Protection" in t or "-20210" in t:
        return "Erweiterter Datenschutz ist eingeschaltet -- in den iCloud-Einstellungen ausschalten."
    lines = [l for l in t.strip().splitlines() if l.strip() and not l.startswith("Usage:")]
    return (lines[0] if lines else "Unbekannter Fehler")[:300]


# --- Apple-ID + Fotos --------------------------------------------------------
def set_apple_id(apple_id: str) -> dict:
    apple_id = (apple_id or "").strip()
    if not APPLE_ID_RE.match(apple_id):
        raise ICloudError("Das sieht nicht wie eine Apple-ID (E-Mail-Adresse) aus.")
    state = _load_state()
    changed = state.get("apple_id") != apple_id
    state["apple_id"] = apple_id
    _save_state(state)
    ENV_FILE.write_text(f"# ADR-0092 -- gesetzt von der Seite /icloud\nICLOUD_USERNAME={apple_id}\n")
    os.chmod(ENV_FILE, 0o600)
    r = _run(["docker", "compose", "-p", COMPOSE_PROJECT, "--env-file", str(ENV_FILE),
              "-f", str(COMPOSE_FILE), "up", "-d"], timeout=300)
    if r.returncode != 0:
        raise ICloudError("Foto-Container konnte nicht gestartet werden: " + (r.stderr or r.stdout)[-300:])
    if changed and RCLONE_CONF.exists():
        # andere Apple-ID -> alte Drive-Anmeldung gehört nicht mehr dazu
        RCLONE_CONF.unlink()
        state.pop("drive_pending", None)
        _save_state(state)
    return status()


def photos_restart() -> dict:
    _run(["docker", "restart", "icloudpd"], timeout=120)
    return status()


_photo_count_cache: dict = {"ts": 0, "files": 0, "bytes": 0}


def _photo_count() -> tuple[int, int]:
    if time.time() - _photo_count_cache["ts"] > 300:
        files = size = 0
        for root, _dirs, names in os.walk(PHOTOS_DIR):
            for n in names:
                try:
                    size += os.stat(os.path.join(root, n)).st_size
                    files += 1
                except OSError:
                    pass
        _photo_count_cache.update(ts=time.time(), files=files, bytes=size)
    return _photo_count_cache["files"], _photo_count_cache["bytes"]


def _photos_status() -> dict:
    r = _run(["docker", "inspect", "-f", "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}",
              "icloudpd"], timeout=20)
    running = r.returncode == 0 and r.stdout.startswith("running")
    logs = ""
    if r.returncode == 0:
        lr = _run(["docker", "logs", "--tail", "40", "icloudpd"], timeout=20)
        logs = (lr.stdout + lr.stderr)
    lines = [l for l in logs.splitlines() if l.strip()][-12:]
    low = logs.lower()[-4000:]
    if not running:
        phase = "stopped"
    elif re.search(r"waiting for (password|mfa|2fa)|enter (password|code)|authentication required|web ?ui", low) \
            and "downloading" not in low[-800:]:
        phase = "needs_auth"
    elif "downloading" in low[-1500:] or "processing" in low[-600:]:
        phase = "syncing"
    else:
        phase = "idle"
    files, size = _photo_count()
    return {"container": r.stdout.strip() if r.returncode == 0 else "fehlt", "running": running,
            "phase": phase, "files": files, "bytes": size, "log": lines}


# --- iCloud Drive ------------------------------------------------------------
def drive_login(password: str) -> dict:
    state = _load_state()
    apple_id = state.get("apple_id")
    if not apple_id:
        raise ICloudError("Zuerst die Apple-ID eintragen.")
    if not password:
        raise ICloudError("Passwort fehlt.")
    if RCLONE_CONF.exists():
        RCLONE_CONF.unlink()
    r = _rclone(["config", "create", REMOTE, "iclouddrive", f"apple_id={apple_id}",
                 f"password={password}", "--obscure", "--non-interactive"], timeout=120)
    q = _rclone_question(r)
    if q:
        state["drive_pending"] = {"state": q["State"], "asked": time.time(),
                                  "help": ((q.get("Option") or {}).get("Help") or "")[:300]}
        _save_state(state)
        return {"step": "code", "message": "Apple hat einen Bestätigungscode an deine Geräte geschickt. Bitte hier eingeben."}
    if r.returncode != 0:
        raise ICloudError(_apple_error(r.stderr + r.stdout))
    return _drive_finish(state)


def drive_code(code: str) -> dict:
    state = _load_state()
    pending = state.get("drive_pending")
    if not pending:
        raise ICloudError("Es läuft gerade keine Anmeldung -- bitte zuerst Passwort senden.")
    code = re.sub(r"\D", "", code or "")
    if len(code) != 6:
        raise ICloudError("Der Code hat 6 Ziffern.")
    r = _rclone(["config", "update", REMOTE, "--continue", "--state", pending["state"],
                 "--result", code, "--non-interactive"], timeout=120)
    q = _rclone_question(r)
    if q:
        state["drive_pending"] = {"state": q["State"], "asked": time.time(),
                                  "help": ((q.get("Option") or {}).get("Help") or "")[:300]}
        _save_state(state)
        raise ICloudError("Code nicht akzeptiert -- bitte den neuesten Code eingeben.")
    if r.returncode != 0:
        raise ICloudError(_apple_error(r.stderr + r.stdout))
    return _drive_finish(state)


def _drive_finish(state: dict) -> dict:
    state.pop("drive_pending", None)
    state["drive_authed_at"] = time.time()
    _save_state(state)
    t = drive_test()
    if not t["ok"]:
        raise ICloudError("Angemeldet, aber iCloud Drive antwortet nicht: " + t["error"])
    return {"step": "done", "message": "iCloud Drive ist verbunden. Erster Abgleich startet."} | {"sync": drive_sync()}


def drive_test() -> dict:
    if not RCLONE_CONF.exists():
        return {"ok": False, "error": "nicht eingerichtet"}
    r = _rclone(["lsd", f"{REMOTE}:", "--max-depth", "1"], timeout=90)
    if r.returncode == 0:
        return {"ok": True, "folders": len([l for l in r.stdout.splitlines() if l.strip()])}
    return {"ok": False, "error": _apple_error(r.stderr)}


def drive_sync() -> dict:
    if not RCLONE_CONF.exists():
        raise ICloudError("iCloud Drive ist noch nicht verbunden.")
    if _unit_active(SYNC_UNIT):
        return {"started": False, "message": "Abgleich läuft bereits."}
    r = _run(["systemd-run", f"--unit={SYNC_UNIT}", "--collect", str(SYNC_SCRIPT)], timeout=30)
    if r.returncode != 0:
        raise ICloudError("Abgleich konnte nicht gestartet werden: " + r.stderr[-200:])
    return {"started": True}


def drive_disconnect() -> dict:
    state = _load_state()
    if RCLONE_CONF.exists():
        RCLONE_CONF.unlink()
    for k in ("drive_pending", "drive_authed_at"):
        state.pop(k, None)
    _save_state(state)
    return status()


def _unit_active(unit: str) -> bool:
    return _run(["systemctl", "is-active", "--quiet", unit], timeout=10).returncode == 0


def _drive_status() -> dict:
    state = _load_state()
    last = {}
    try:
        last = json.loads(DRIVE_RESULT.read_text())
    except (OSError, json.JSONDecodeError):
        pass
    log_tail = []
    try:
        with open(DRIVE_LOG, "rb") as f:
            f.seek(max(0, os.path.getsize(DRIVE_LOG) - 6000))
            log_tail = [l for l in f.read().decode("utf-8", "replace").splitlines() if l.strip()][-8:]
    except OSError:
        pass
    configured = RCLONE_CONF.exists() and "drive_pending" not in state
    needs_auth = bool(last) and not last.get("ok") and re.search(
        r"2fa|two.factor|trust|unauthor|401|421|session|re-?auth|authSRP", last.get("error", ""), re.I) is not None
    return {"configured": configured, "pending_code": "drive_pending" in state,
            "authed_at": state.get("drive_authed_at"), "running": _unit_active(SYNC_UNIT),
            "last": last, "needs_auth": needs_auth, "log": log_tail}


# --- Übersicht ---------------------------------------------------------------
def status() -> dict:
    state = _load_state()
    disk = os.statvfs(str(ARCHIVE))
    # Apple verlangt die Anmeldung erfahrungsgemäß etwa alle 60 Tage neu.
    authed = state.get("drive_authed_at")
    return {
        "apple_id": state.get("apple_id"),
        "photos": _photos_status(),
        "drive": _drive_status(),
        "reauth_due_days": None if not authed else max(0, 60 - int((time.time() - authed) / 86400)),
        "archive_free": disk.f_bavail * disk.f_frsize,
        "paths": {"photos": str(PHOTOS_DIR), "drive": str(DRIVE_DIR), "drive_trash": str(DRIVE_TRASH)},
    }
