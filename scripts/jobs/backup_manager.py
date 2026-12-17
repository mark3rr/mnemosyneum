"""Backup manager: freely configurable connections + jobs based on rclone (ADR-0079).

Complement to job_api.py (browser page /backup) and at the same time a
command line tool of its own, called by the systemd timer:

    backup_manager.py list                 jobs + last status
    backup_manager.py run <job> [--dry-run]
    backup_manager.py due                  all due jobs one after another (timer)
    backup_manager.py test <verbindung>
    backup_manager.py restore <job> <zielordner> [--version <ts>]

Basic idea -- "everything possible, nothing required":

- Connection = an rclone remote (SFTP, FTP, FTPS, WebDAV, S3, local
  folder/USB, or any other rclone type via "weitere Optionen").
  Non-secret details live in config/mnemo/backup/connections.json
  (Git), passwords in config/mnemo/backup/secrets/ (gitignored, 0600).
  rclone gets its configuration exclusively via environment
  variables (RCLONE_CONFIG_<NAME>_<OPTION>) -- no rclone.conf on
  disk that could drift apart from jobs.json.
- Job = direction (pull: connection -> Mnemosyneum, push: Mnemosyneum ->
  connection) + folder + optional building blocks (versioning,
  encryption, MySQL dump via SSH, Git bundle, exclusions,
  bandwidth, schedule). Definition in config/mnemo/backup/jobs.json.
- For local OMV paths, check the disk mount before a backup or restore.
  An unmounted disk can leave an empty directory on the system volume.
- Storage layout at the target (for push inside the possibly encrypted
  wrapper, for pull in the local target folder):
      <ziel>/aktuell/...              current state
      <ziel>/versionen/<zeitstempel>/  files replaced/deleted by the run
      <ziel>/datenbank/<db>-<ts>.sql.gz  (only pull with MySQL dump)
- Runtime data (status, logs, locks, staging) under
  generated/backup/ (gitignored).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
import sprache  # ADR-0149: messages German/English (sprache.t; a local name t exists here)

# --- Configuration: storage locations and connection types -------------------
REPO_ROOT = Path("/Mnemosyneum")
CONFIG_DIR = REPO_ROOT / "config" / "mnemo" / "backup"
CONNECTIONS_FILE = CONFIG_DIR / "connections.json"
JOBS_FILE = CONFIG_DIR / "jobs.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
KNOWN_HOSTS_FILE = CONFIG_DIR / "known_hosts"
SECRETS_DIR = CONFIG_DIR / "secrets"
# ADR-0146: webspace logins of webflyer CUSTOMERS are third-party data. They
# live root-only in the webflyer area (outside the repo, Git and every own
# backup) but work like any other connection here, so publishing (backup of
# the old state, upload, undo) is the same code. Their ids start with "kunde-".
CUSTOMER_CONN_DIR = Path("/var/lib/mnemo-webflyer/.kunden")
CUSTOMER_CONN_FILE = CUSTOMER_CONN_DIR / "connections.json"
CUSTOMER_PREFIX = "kunde-"
RUNTIME_DIR = REPO_ROOT / "generated" / "backup"
LOG_DIR = RUNTIME_DIR / "logs"
STATE_FILE = RUNTIME_DIR / "state.json"
LOCK_DIR = RUNTIME_DIR / "locks"
STAGING_DIR = RUNTIME_DIR / "staging"
SELF = Path(__file__).resolve()

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")

# Type templates for the UI. "rclone_type" + fixed options;
# "secret_fields" = fields that go into the secret file (and may need
# to be "obscured" for rclone).
CONNECTION_TYPES = {
    "sftp": {"label": "SFTP (SSH)", "rclone_type": "sftp", "fixed": {}, "default_port": 22},
    "ftps": {"label": "FTPS (explizit, Port 21)", "rclone_type": "ftp", "fixed": {"explicit_tls": "true"}, "default_port": 21},
    "ftps-implicit": {"label": "FTPS (implizit, Port 990)", "rclone_type": "ftp", "fixed": {"tls": "true"}, "default_port": 990},
    "ftp": {"label": "FTP (unverschlüsselt)", "rclone_type": "ftp", "fixed": {}, "default_port": 21},
    "webdav": {"label": "WebDAV (Nextcloud u. a.)", "rclone_type": "webdav", "fixed": {}, "default_port": None},
    "s3": {"label": "S3-kompatibel", "rclone_type": "s3", "fixed": {}, "default_port": None},
    "local": {"label": "Lokaler Ordner / USB-Platte", "rclone_type": "local", "fixed": {}, "default_port": None},
    "custom": {"label": "Anderer rclone-Typ (Experten)", "rclone_type": None, "fixed": {}, "default_port": None},
}
# rclone expects these options "obscured" (rclone obscure), all others in plain text.
OBSCURED_OPTIONS = {"pass", "password", "password2", "key_file_pass"}

DEFAULT_SETTINGS = {
    # Where pull jobs write / push jobs read from / where
    # restoring is allowed. Protects against overwriting arbitrary system paths via the
    # web UI (the service runs as root).
    "pull_target_roots": [
        "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive",
        "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private",
        "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Public",
    ],
    "push_source_roots": [
        "/Mnemosyneum",
        "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive",
        "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private",
        "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Public",
    ],
    "default_pull_base": "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/backups",
    "default_restore_base": "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/backups/_wiederherstellung",
    "log_keep_days": 60,
}

# Quick selection for push sources in the UI.
SOURCE_PRESETS = [
    {"label": "Git-Repository (als Bundle, inkl. komplette Historie)", "preset": "git_bundle"},
    {"label": "Konfiguration & Zugangsdaten (config/mnemo, HA secrets) – nur verschlüsselt!", "path": "/Mnemosyneum/config/mnemo"},
    {"label": "Home-Assistant-Konfiguration", "path": "/Mnemosyneum/services/smarthome/homeassistant/config"},
    {"label": "App-Daten der Dienste (Immich, Vaultwarden, …)", "path": "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/appdata"},
    {"label": "Private Dateien", "path": "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private"},
    {"label": "Dokumente (Archive)", "path": "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/documents"},
]


class BackupError(Exception):
    """Fehler mit nutzerlesbarer (deutscher) Meldung."""


# --- Storage -----------------------------------------------------------------
def _rel(path: Path) -> str:
    """Path relative to the repo (for display/status), otherwise absolute."""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise BackupError(sprache.t(f"{path} ist kein gültiges JSON: {exc}", f"{path} is not valid JSON: {exc}")) from exc


def _write_json(path: Path, data, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    if mode is not None:
        os.chmod(tmp, mode)
    tmp.replace(path)


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update(_read_json(SETTINGS_FILE, {}))
    return s


def load_connections() -> dict:
    """Own connections + customer connections (ADR-0146, kept in a separate place)."""
    return {**_read_json(CONNECTIONS_FILE, {}), **_read_json(CUSTOMER_CONN_FILE, {})}


def _own_or_customer_file(conn_id: str) -> Path:
    return CUSTOMER_CONN_FILE if conn_id.startswith(CUSTOMER_PREFIX) else CONNECTIONS_FILE


def _write_connection(conn_id: str, conn: dict | None) -> None:
    """Write (or with conn=None remove) one connection in the file it belongs to."""
    path = _own_or_customer_file(conn_id)
    data = _read_json(path, {})
    if conn is None:
        data.pop(conn_id, None)
    else:
        data[conn_id] = conn
    if path == CUSTOMER_CONN_FILE:
        CUSTOMER_CONN_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(CUSTOMER_CONN_DIR, 0o700)
    _write_json(path, data, mode=0o600 if path == CUSTOMER_CONN_FILE else None)


def load_jobs() -> dict:
    return _read_json(JOBS_FILE, {})


def _secret_path(kind: str, item_id: str) -> Path:
    if kind == "conn" and item_id.startswith(CUSTOMER_PREFIX):   # ADR-0146: customer logins stay apart
        return CUSTOMER_CONN_DIR / f"{kind}-{item_id}.json"
    return SECRETS_DIR / f"{kind}-{item_id}.json"


def load_secret(kind: str, item_id: str) -> dict:
    return _read_json(_secret_path(kind, item_id), {})


def save_secret(kind: str, item_id: str, data: dict) -> None:
    path = _secret_path(kind, item_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    _write_json(path, data, mode=0o600)


def delete_secret(kind: str, item_id: str) -> None:
    _secret_path(kind, item_id).unlink(missing_ok=True)


_state_lock_path = RUNTIME_DIR / "state.lock"


def _with_state(fn):
    """state.json unter Dateisperre lesen-aendern-schreiben (API + Timer + Laeufe gleichzeitig)."""
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with open(_state_lock_path, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        state = _read_json(STATE_FILE, {})
        result = fn(state)
        _write_json(STATE_FILE, state)
        return result


def load_state() -> dict:
    return _read_json(STATE_FILE, {})


def update_job_state(job_id: str, **fields) -> None:
    def fn(state):
        state.setdefault(job_id, {}).update(fields)
    _with_state(fn)


# --- Validation --------------------------------------------------------------
def _check_id(item_id: str, what: str) -> str:
    if not isinstance(item_id, str) or not ID_RE.match(item_id):
        raise BackupError(sprache.t(f"Ungültige {what}-ID '{item_id}' (nur a-z, 0-9, Bindestrich, max. 48 Zeichen)", f"invalid {what} ID '{item_id}' (only a-z, 0-9, hyphen, max. 48 characters)"))
    return item_id


def slug(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")
    return t[:40].rstrip("-") or "eintrag"


def unique_id(base: str, existing) -> str:
    cand, n = slug(base), 2
    while cand in existing:
        cand = f"{slug(base)[:36]}-{n}"
        n += 1
    return cand


def check_local_path(path: str, roots: list[str], what: str) -> str:
    """The (resolved) path must lie inside one of the allowed roots."""
    if not path or not path.startswith("/"):
        raise BackupError(sprache.t(f"{what}: absoluter Pfad erwartet", f"{what}: absolute path expected"))
    real = os.path.realpath(path)
    for root in roots:
        r = os.path.realpath(root)
        if real == r or real.startswith(r + os.sep):
            return real
    raise BackupError(sprache.t(f"{what} '{path}' liegt außerhalb der erlaubten Bereiche ({', '.join(roots)})", f"{what} '{path}' is outside the allowed areas ({', '.join(roots)})"))


def _require_omv_mount(path: str | Path) -> None:
    """Check the disk root, even if the destination folder is still missing."""
    parts = Path(path).parts
    if len(parts) < 3 or parts[:2] != ("/", "srv") or not parts[2].startswith("dev-disk-by-uuid-"):
        return
    if not os.path.ismount(Path(*parts[:3])):
        # This message reaches job state and notifications. Keep paths and
        # device identifiers private, including on an unsuccessful run.
        raise BackupError(sprache.gespeichert("Ein OMV-Datenträger ist nicht eingebunden. Prüfe die Laufwerke in OpenMediaVault."))


def _check_job_mounts(job: dict, restore_target: Path | None = None) -> None:
    """Check all local endpoints before the first transfer or version cleanup."""
    connection = load_connections().get(job["connection"], {})
    if connection.get("type") == "local":
        _require_omv_mount(Path(connection["base_path"]) / _clean_remote_path(job.get("remote_path", "")))
    if restore_target is not None:
        # Recovery must still work when the original source disk is gone.
        _require_omv_mount(restore_target)
    elif job["direction"] == "pull":
        _require_omv_mount(job["local_target"])
    else:
        for source in job["sources"]:
            if source.get("path"):
                _require_omv_mount(source["path"])


def _clean_remote_path(p: str) -> str:
    p = (p or "").strip().strip("/")
    if ".." in p.split("/"):
        raise BackupError(sprache.t("Zielpfad darf kein '..' enthalten", "target path must not contain '..'"))
    return p


# --- Connections -------------------------------------------------------------
def _parse_kv_lines(text) -> dict:
    """'schluessel=wert' je Zeile (Oberflaeche) oder dict -> dict."""
    if isinstance(text, dict):
        return {str(k).strip(): str(v) for k, v in text.items() if str(k).strip()}
    out = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise BackupError(sprache.t(f"Zeile '{line}' hat kein '=' (Format: option=wert)", f"line '{line}' has no '=' (format: option=value)"))
        k, v = line.split("=", 1)
        k = k.strip().replace("-", "_")
        if not re.match(r"^[a-z0-9_]+$", k):
            raise BackupError(sprache.t(f"Ungültiger Optionsname '{k}'", f"invalid option name '{k}'"))
        out[k] = v.strip()
    return out


def save_connection(data: dict) -> dict:
    conns = load_connections()
    ctype = data.get("type")
    if ctype not in CONNECTION_TYPES:
        raise BackupError(sprache.t(f"Unbekannter Verbindungstyp '{ctype}'", f"unknown connection type '{ctype}'"))
    name = (data.get("name") or "").strip()
    if not name:
        raise BackupError(sprache.t("Name der Verbindung fehlt", "connection name missing"))
    conn_id = data.get("id") or unique_id((CUSTOMER_PREFIX if data.get("kunde") else "") + name, conns)
    _check_id(conn_id, "Verbindungs")
    conn = {
        "name": name, "type": ctype,
        "host": (data.get("host") or "").strip(),
        "port": str(data.get("port") or "").strip(),
        "user": (data.get("user") or "").strip(),
        "base_path": _clean_remote_path(data.get("base_path") or "") if ctype != "local" else (data.get("base_path") or "").strip(),
        "options": _parse_kv_lines(data.get("options") or {}),
        "rclone_type": (data.get("rclone_type") or "").strip() if ctype == "custom" else None,
        "modified": _now(),
    }
    if ctype in ("sftp", "ftp", "ftps", "ftps-implicit", "webdav") and not conn["host"]:
        raise BackupError(sprache.t("Host/Adresse fehlt", "host/address missing"))
    if ctype == "local":
        conn["base_path"] = check_local_path(conn["base_path"], load_settings()["pull_target_roots"] + ["/media", "/mnt"], "Ordner")
    if ctype == "custom" and not conn["rclone_type"]:
        raise BackupError(sprache.t("Bei 'Anderer rclone-Typ' muss der rclone-Typ angegeben werden", "with 'other rclone type' the rclone type must be given"))
    if data.get("kunde"):
        conn["kunde"] = True                     # shown as customer login, not offered for own backups
    conns[conn_id] = conn
    _write_connection(conn_id, conn)

    # Secrets: only overwrite what was sent (empty = keep)
    sec = load_secret("conn", conn_id)
    for field in ("password", "key_pem", "access_key_id", "secret_access_key"):
        val = data.get(field)
        if val:
            sec[field] = val
        if data.get(f"clear_{field}"):
            sec.pop(field, None)
    if data.get("secret_options"):
        sec["options"] = _parse_kv_lines(data["secret_options"])
    save_secret("conn", conn_id, sec)
    return {"id": conn_id, **public_connection(conn_id, conn)}


def public_connection(conn_id: str, conn: dict) -> dict:
    sec = load_secret("conn", conn_id)
    return {**conn, "id": conn_id,
            "has_password": bool(sec.get("password")), "has_key": bool(sec.get("key_pem")),
            "has_s3_keys": bool(sec.get("access_key_id")),
            "secret_option_names": sorted((sec.get("options") or {}).keys()),
            "host_key_known": _host_key_known(conn)}


def delete_connection(conn_id: str) -> None:
    jobs = [j["name"] for j in load_jobs().values() if j.get("connection") == conn_id]
    if jobs:
        raise BackupError(sprache.t(f"Verbindung wird noch von Jobs benutzt: {', '.join(jobs)}", f"connection is still used by jobs: {', '.join(jobs)}"))
    conns = load_connections()
    conn = conns.pop(conn_id, None)
    if conn is None:
        raise BackupError(sprache.t("Verbindung nicht gefunden", "connection not found"))
    _write_connection(conn_id, None)
    delete_secret("conn", conn_id)
    other = [c for c in conns.values() if c.get("host") == conn.get("host") and c.get("port") == conn.get("port")]
    if conn.get("type") == "sftp" and not other:
        forget_host_key(conn)


def _obscure(value: str) -> str:
    r = subprocess.run(["rclone", "obscure", "-"], input=value, capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _host_key_known(conn: dict) -> bool:
    if conn.get("type") != "sftp" or not KNOWN_HOSTS_FILE.exists():
        return False
    port = conn.get("port") or "22"
    token = conn["host"] if port == "22" else f"[{conn['host']}]:{port}"
    return any(line.split(" ", 1)[0].split(",").count(token) for line in KNOWN_HOSTS_FILE.read_text().splitlines() if line)


def learn_host_key(conn: dict) -> str:
    """Fetch and store the SSH host key once (trust on first use).

    After that rclone checks against this key on every run -- a
    replaced server (or an attacker in between) leads to an error
    instead of a silent upload of the data to the wrong place."""
    port = conn.get("port") or "22"
    r = subprocess.run(["ssh-keyscan", "-T", "10", "-p", port, conn["host"]], capture_output=True, text=True)
    lines = [l for l in r.stdout.splitlines() if l and not l.startswith("#")]
    if not lines:
        raise BackupError(sprache.t(f"Kein SSH-Host-Key von {conn['host']}:{port} erhalten ({r.stderr.strip()[:200]})", f"no SSH host key received from {conn['host']}:{port} ({r.stderr.strip()[:200]})"))
    KNOWN_HOSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with KNOWN_HOSTS_FILE.open("a") as f:
        f.write("\n".join(lines) + "\n")
    return lines[0].split(" ")[1]


def forget_host_key(conn: dict) -> None:
    if not KNOWN_HOSTS_FILE.exists():
        return
    port = conn.get("port") or "22"
    token = conn["host"] if port == "22" else f"[{conn['host']}]:{port}"
    keep = [l for l in KNOWN_HOSTS_FILE.read_text().splitlines() if l and token not in l.split(" ", 1)[0].split(",")]
    KNOWN_HOSTS_FILE.write_text("\n".join(keep) + ("\n" if keep else ""))


def _env_name(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "_", name.upper())


def rclone_env_for_connection(conn_id: str, remote_name: str = "ZIEL") -> dict:
    conns = load_connections()
    conn = conns.get(conn_id)
    if not conn:
        raise BackupError(sprache.t(f"Verbindung '{conn_id}' existiert nicht", f"connection '{conn_id}' doesn't exist"))
    sec = load_secret("conn", conn_id)
    tdef = CONNECTION_TYPES[conn["type"]]
    rtype = conn.get("rclone_type") or tdef["rclone_type"]
    opts: dict[str, str] = {"type": rtype, **tdef["fixed"]}
    if conn.get("host") and rtype in ("sftp", "ftp"):
        opts["host"] = conn["host"]
    if rtype == "webdav" and conn.get("host"):
        opts["url"] = conn["host"]
    if rtype == "s3":
        opts.setdefault("provider", "Other")
        if conn.get("host"):
            opts["endpoint"] = conn["host"]
    if conn.get("port") and rtype in ("sftp", "ftp"):
        opts["port"] = conn["port"]
    if conn.get("user"):
        opts["user"] = conn["user"]
    if rtype == "sftp":
        if not _host_key_known(conn):
            raise BackupError(sprache.t("SSH-Host-Key dieser Verbindung ist noch unbekannt -- erst 'Verbindung testen'", "SSH host key of this connection is still unknown -- 'test connection' first"))
        opts["known_hosts_file"] = str(KNOWN_HOSTS_FILE)
        if sec.get("key_pem"):
            opts["key_pem"] = sec["key_pem"].strip().replace("\n", "\\n")
    if sec.get("password"):
        opts["pass"] = sec["password"]
    if rtype == "s3":
        if sec.get("access_key_id"):
            opts["access_key_id"] = sec["access_key_id"]
        if sec.get("secret_access_key"):
            opts["secret_access_key"] = sec["secret_access_key"]
    opts.update(conn.get("options") or {})
    opts.update(sec.get("options") or {})
    env = {}
    prefix = f"RCLONE_CONFIG_{_env_name(remote_name)}_"
    for k, v in opts.items():
        if k in OBSCURED_OPTIONS and v:
            v = _obscure(v)
        env[prefix + _env_name(k)] = str(v)
    return env


def remote_spec(conn_id: str, subpath: str = "", remote_name: str = "ZIEL") -> str:
    conn = load_connections()[conn_id]
    base = conn.get("base_path") or ""
    parts = [p for p in (base.rstrip("/") if conn["type"] == "local" else base.strip("/"), _clean_remote_path(subpath)) if p]
    return f"{remote_name}:" + "/".join(parts)


def _rclone(args: list[str], env_extra: dict, timeout: int | None = None, log=None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("RCLONE_")}
    env.update(env_extra)
    env["RCLONE_CONFIG"] = "/dev/null"  # never use a foreign rclone.conf
    cmd = ["rclone"] + args
    if log is None:
        return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    return subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, text=True, timeout=timeout)


def test_connection(conn_id: str) -> dict:
    conn = load_connections().get(conn_id)
    if not conn:
        raise BackupError(sprache.t("Verbindung nicht gefunden", "connection not found"))
    learned = None
    if conn["type"] == "sftp" and not _host_key_known(conn):
        learned = learn_host_key(conn)
    env = rclone_env_for_connection(conn_id)
    t0 = time.monotonic()
    r = _rclone(["lsjson", "--max-depth", "1", "--dirs-only", remote_spec(conn_id), "--contimeout", "15s", "--timeout", "30s",
                 "--low-level-retries", "1", "--retries", "1"], env, timeout=90)
    ok = r.returncode == 0
    dirs = []
    if ok:
        try:
            dirs = sorted(e["Name"] for e in json.loads(r.stdout or "[]"))
        except json.JSONDecodeError:
            pass
    return {"ok": ok, "duration_s": round(time.monotonic() - t0, 1), "dirs": dirs[:200],
            "host_key_learned": learned, "error": None if ok else _short_err(r.stderr)}


def browse_remote(conn_id: str, path: str) -> dict:
    env = rclone_env_for_connection(conn_id)
    r = _rclone(["lsjson", "--max-depth", "1", remote_spec(conn_id, path), "--contimeout", "15s", "--timeout", "30s",
                 "--low-level-retries", "1", "--retries", "1"], env, timeout=90)
    if r.returncode != 0:
        raise BackupError(_short_err(r.stderr))
    entries = json.loads(r.stdout or "[]")
    return {"path": _clean_remote_path(path),
            "dirs": sorted(e["Name"] for e in entries if e.get("IsDir")),
            "files": len([e for e in entries if not e.get("IsDir")])}


def browse_local(path: str, roots: list[str]) -> dict:
    if not path:
        return {"path": "", "dirs": roots, "roots": True}
    real = check_local_path(path, roots, "Ordner")
    try:
        dirs = sorted(e.name for e in os.scandir(real) if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
    except OSError as exc:
        raise BackupError(sprache.t(f"Ordner nicht lesbar: {exc}", f"folder not readable: {exc}")) from exc
    return {"path": real, "dirs": dirs[:500], "roots": False}


def _clean_folder_name(name: str) -> str:
    """New folder name (one level): no path separators, no '..'."""
    n = (name or "").strip()
    if not n or n in (".", "..") or "/" in n or "\\" in n or len(n) > 120 or any(ord(c) < 32 for c in n):
        raise BackupError(sprache.t("Ungültiger Ordnername (keine Schrägstriche, nicht leer, max. 120 Zeichen)", "invalid folder name (no slashes, not empty, max. 120 characters)"))
    return n


def mkdir_remote(conn_id: str, path: str, name: str) -> dict:
    """Create a folder on the connection (folder picker in the browser)."""
    parent = _clean_remote_path(path)
    new = (parent + "/" if parent else "") + _clean_folder_name(name)
    env = rclone_env_for_connection(conn_id)
    r = _rclone(["mkdir", remote_spec(conn_id, new), "--contimeout", "15s", "--timeout", "30s",
                 "--low-level-retries", "1", "--retries", "1"], env, timeout=90)
    if r.returncode != 0:
        raise BackupError(_short_err(r.stderr))
    return {"path": new}


def mkdir_local(path: str, name: str, roots: list[str]) -> dict:
    """Create a folder locally, only within the allowed areas; owner
    like the parent folder (the Job API runs as root)."""
    parent = check_local_path(path, roots, "Ordner")
    new = os.path.join(parent, _clean_folder_name(name))
    check_local_path(new, roots, "Neuer Ordner")
    try:
        os.mkdir(new)
        st = os.stat(parent)
        os.chown(new, st.st_uid, st.st_gid)
    except FileExistsError:
        raise BackupError(sprache.t("Diesen Ordner gibt es schon", "this folder already exists"))
    except OSError as exc:
        raise BackupError(sprache.t(f"Ordner konnte nicht angelegt werden: {exc}", f"folder could not be created: {exc}")) from exc
    return {"path": new}


def _short_err(stderr: str) -> str:
    lines = [l for l in (stderr or "").splitlines() if "ERROR" in l or "Failed" in l or "error" in l.lower()]
    msg = (lines[-1] if lines else (stderr or "").strip().splitlines()[-1:] or ["unbekannter Fehler"])
    msg = msg if isinstance(msg, str) else msg[0]
    return re.sub(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d ", "", msg)[:400]


# --- Jobs --------------------------------------------------------------------
SCHEDULE_TYPES = ("manual", "hourly", "daily", "weekly", "monthly")


def save_job(data: dict) -> dict:
    """Validate and store a job from the backup page (new or changed).

    pull = fetch from a connection into a local folder (optionally with a MySQL
    dump over SSH); push = send local folders / the Git bundle to a connection
    (optionally encrypted with rclone crypt). Secrets (crypt and DB passwords)
    go to the job's secret file, never into jobs.json. Encryption cannot be
    switched on or off for a job that already wrote data: the target would
    end up half readable."""
    jobs = load_jobs()
    conns = load_connections()
    settings = load_settings()
    name = (data.get("name") or "").strip()
    if not name:
        raise BackupError(sprache.t("Name des Jobs fehlt", "job name missing"))
    job_id = data.get("id") or unique_id(name, jobs)
    _check_id(job_id, "Job")
    direction = data.get("direction")
    if direction not in ("pull", "push"):
        raise BackupError(sprache.t("Richtung muss 'pull' (holen) oder 'push' (senden) sein", "direction must be 'pull' or 'push'"))
    conn_id = data.get("connection")
    if conn_id not in conns:
        raise BackupError(sprache.t("Verbindung fehlt oder existiert nicht", "connection missing or doesn't exist"))
    mode = data.get("mode") or "sync"
    if mode not in ("sync", "copy"):
        raise BackupError(sprache.t("Modus muss 'sync' oder 'copy' sein", "mode must be 'sync' or 'copy'"))

    job = {
        "name": name, "enabled": bool(data.get("enabled", True)), "direction": direction,
        "connection": conn_id, "remote_path": _clean_remote_path(data.get("remote_path") or ""), "mode": mode,
        "versioning": {"enabled": bool((data.get("versioning") or {}).get("enabled")),
                       "keep_days": max(1, int((data.get("versioning") or {}).get("keep_days") or 30))},
        "excludes": [e.strip() for e in (data.get("excludes") or []) if isinstance(e, str) and e.strip()][:100],
        "bwlimit": (data.get("bwlimit") or "").strip(),
        "schedule": _validate_schedule(data.get("schedule") or {"type": "manual"}),
        "extra_flags": [f for f in (data.get("extra_flags") or []) if _allowed_flag(f)],
        "modified": _now(),
    }
    if direction == "pull":
        target = (data.get("local_target") or "").strip() or f"{settings['default_pull_base'].rstrip('/')}/{job_id}"
        job["local_target"] = check_local_path(target, settings["pull_target_roots"], "Lokaler Zielordner")
        m = data.get("mysql") or {}
        job["mysql"] = {"enabled": bool(m.get("enabled")), "db_host": (m.get("db_host") or "localhost").strip(),
                        "db_name": (m.get("db_name") or "").strip(), "db_user": (m.get("db_user") or "").strip(),
                        "ssh_port": str(m.get("ssh_port") or "").strip()}
        if job["mysql"]["enabled"]:
            if conns[conn_id]["type"] != "sftp":
                raise BackupError(sprache.t("MySQL-Dump geht nur über eine SFTP/SSH-Verbindung", "MySQL dump only works over an SFTP/SSH connection"))
            if not job["mysql"]["db_name"] or not job["mysql"]["db_user"]:
                raise BackupError(sprache.t("MySQL: Datenbankname und -benutzer angeben", "MySQL: give database name and user"))
        job["encrypt"] = {"enabled": False}
    else:
        sources = []
        for s in data.get("sources") or []:
            if s.get("preset") == "git_bundle":
                sources.append({"preset": "git_bundle", "label": s.get("label") or "git-repository"})
            elif s.get("path"):
                p = check_local_path(s["path"], settings["push_source_roots"], "Quelle")
                sources.append({"path": p, "label": slug(s.get("label") or Path(p).name)})
        if not sources:
            raise BackupError(sprache.t("Mindestens eine Quelle angeben", "give at least one source"))
        labels = [s["label"] for s in sources]
        if len(set(labels)) != len(labels):
            raise BackupError(sprache.t("Zwei Quellen haben denselben Namen am Ziel -- bitte umbenennen", "two sources have the same name at the target -- please rename"))
        job["sources"] = sources
        job["encrypt"] = {"enabled": bool((data.get("encrypt") or {}).get("enabled")),
                          "filenames": bool((data.get("encrypt") or {}).get("filenames", True)),
                          "key_confirmed": bool((data.get("encrypt") or {}).get("key_confirmed"))}

    old = jobs.get(job_id)
    if old and old.get("encrypt", {}).get("enabled") and job["encrypt"]["enabled"] is False and old.get("direction") == "push":
        # Switching encryption off afterwards would leave unreadable old data behind
        if not data.get("force_encrypt_change"):
            raise BackupError(sprache.t("Verschlüsselung kann für einen bestehenden Job nicht abgeschaltet werden -- neuen Job mit neuem Zielordner anlegen", "encryption can't be switched off for an existing job -- create a new job with a new target folder"))
    if old and old.get("direction") == "push" and old.get("encrypt", {}).get("enabled") is False and job["encrypt"]["enabled"] \
            and load_state().get(job_id, {}).get("last_ok"):
        if not data.get("force_encrypt_change"):
            raise BackupError(sprache.t("Dieser Job hat schon unverschlüsselt gesichert -- für Verschlüsselung bitte neuen Job mit neuem Zielordner anlegen", "this job has already backed up unencrypted -- for encryption create a new job with a new target folder"))

    sec = load_secret("job", job_id)
    if direction == "push" and job["encrypt"]["enabled"] and not sec.get("crypt_password"):
        given = (data.get("crypt_password") or "").strip()
        sec["crypt_password"] = given or secrets.token_urlsafe(24)
        sec["crypt_salt"] = secrets.token_urlsafe(24)
        job["encrypt"]["key_confirmed"] = False
    if direction == "pull" and job["mysql"]["enabled"]:
        if data.get("mysql_password"):
            sec["mysql_password"] = data["mysql_password"]
        if not sec.get("mysql_password"):
            raise BackupError(sprache.t("MySQL: Datenbank-Passwort angeben", "MySQL: give the database password"))
    save_secret("job", job_id, sec)
    jobs[job_id] = job
    _write_json(JOBS_FILE, jobs)
    return {"id": job_id, **job}


def confirm_key(job_id: str) -> None:
    jobs = load_jobs()
    if job_id not in jobs:
        raise BackupError(sprache.t("Job nicht gefunden", "job not found"))
    jobs[job_id].setdefault("encrypt", {})["key_confirmed"] = True
    _write_json(JOBS_FILE, jobs)


def get_crypt_key(job_id: str) -> dict:
    sec = load_secret("job", job_id)
    if not sec.get("crypt_password"):
        raise BackupError(sprache.t("Dieser Job ist nicht verschlüsselt", "this job is not encrypted"))
    job = load_jobs()[job_id]
    return {"password": sec["crypt_password"], "salt": sec["crypt_salt"],
            "filename_encryption": "standard" if job["encrypt"].get("filenames", True) else "off",
            "remote": remote_spec(job["connection"], job["remote_path"]).split(":", 1)[1]}


def delete_job(job_id: str) -> None:
    jobs = load_jobs()
    if jobs.pop(job_id, None) is None:
        raise BackupError(sprache.t("Job nicht gefunden", "job not found"))
    if load_state().get(job_id, {}).get("status") == "running":
        raise BackupError(sprache.t("Job läuft gerade -- erst abbrechen", "job is running -- cancel it first"))
    _write_json(JOBS_FILE, jobs)
    delete_secret("job", job_id)
    _with_state(lambda s: s.pop(job_id, None))


def _allowed_flag(f) -> bool:
    # Only harmless fine-tuning, no flags that redirect paths/configuration.
    return isinstance(f, str) and re.match(
        r"^--(transfers|checkers|tpslimit|tpslimit-burst|max-size|min-size|max-age|min-age|size-only|ignore-size|"
        r"checksum|ignore-checksum|update|use-server-modtime|no-update-modtime|fast-list|ftp-concurrency|"
        r"sftp-disable-hashcheck|sftp-set-modtime|sftp-shell-type|ftp-no-check-certificate|"
        r"ftp-disable-epsv|ftp-disable-mlsd|ftp-idle-timeout|timeout|contimeout|retries|low-level-retries|"
        r"copy-links|skip-links|one-file-system|delete-excluded)(=[A-Za-z0-9._:/+-]*)?$", f) is not None


def _validate_schedule(s: dict) -> dict:
    t = s.get("type", "manual")
    if t not in SCHEDULE_TYPES:
        raise BackupError(sprache.t(f"Unbekannter Zeitplan '{t}'", f"unknown schedule '{t}'"))
    out = {"type": t}
    if t == "hourly":
        out["minute"] = min(59, max(0, int(s.get("minute", 0))))
    if t in ("daily", "weekly", "monthly"):
        tm = s.get("time") or "03:00"
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", tm):
            raise BackupError(sprache.t("Uhrzeit im Format HH:MM", "time in the format HH:MM"))
        out["time"] = tm
    if t == "weekly":
        out["weekday"] = min(6, max(0, int(s.get("weekday", 0))))  # 0 = Monday
    if t == "monthly":
        out["day"] = min(28, max(1, int(s.get("day", 1))))
    return out


def last_due(schedule: dict, now: datetime) -> datetime | None:
    """Letzter planmaessiger Zeitpunkt <= now (lokale Zeit), None bei 'manual'."""
    t = schedule.get("type")
    if t == "manual":
        return None
    if t == "hourly":
        d = now.replace(minute=schedule.get("minute", 0), second=0, microsecond=0)
        return d if d <= now else d - timedelta(hours=1)
    hh, mm = map(int, schedule.get("time", "03:00").split(":"))
    d = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if t == "daily":
        return d if d <= now else d - timedelta(days=1)
    if t == "weekly":
        d -= timedelta(days=(d.weekday() - schedule.get("weekday", 0)) % 7)
        return d if d <= now else d - timedelta(days=7)
    if t == "monthly":
        d = d.replace(day=schedule.get("day", 1))
        if d > now:
            m = d.month - 1 or 12
            d = d.replace(year=d.year - (1 if m == 12 else 0), month=m)
        return d
    return None


def next_due(schedule: dict, now: datetime) -> datetime | None:
    t = schedule.get("type")
    if t == "manual":
        return None
    step = {"hourly": timedelta(hours=1), "daily": timedelta(days=1), "weekly": timedelta(days=7)}.get(t)
    ld = last_due(schedule, now)
    if step:
        return ld + step
    m = ld.month % 12 + 1
    return ld.replace(year=ld.year + (1 if m == 1 else 0), month=m)


# --- Execution ---------------------------------------------------------------
class _Log:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = path.open("a", buffering=1)

    def line(self, msg: str) -> None:
        self.f.write(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")


def _crypt_env(job_id: str, job: dict) -> dict:
    sec = load_secret("job", job_id)
    inner = remote_spec(job["connection"], job["remote_path"])
    return {"RCLONE_CONFIG_TRESOR_TYPE": "crypt",
            "RCLONE_CONFIG_TRESOR_REMOTE": inner,
            "RCLONE_CONFIG_TRESOR_PASSWORD": _obscure(sec["crypt_password"]),
            "RCLONE_CONFIG_TRESOR_PASSWORD2": _obscure(sec["crypt_salt"]),
            "RCLONE_CONFIG_TRESOR_FILENAME_ENCRYPTION": "standard" if job["encrypt"].get("filenames", True) else "off",
            "RCLONE_CONFIG_TRESOR_DIRECTORY_NAME_ENCRYPTION": "true"}


def _push_root(job_id: str, job: dict) -> tuple[str, dict]:
    """(rclone-Wurzel am Ziel, env) -- bei Verschluesselung die crypt-Huelle."""
    env = rclone_env_for_connection(job["connection"])
    if job["encrypt"].get("enabled"):
        env.update(_crypt_env(job_id, job))
        return "TRESOR:", env
    return remote_spec(job["connection"], job["remote_path"]), env


def _join(root: str, *parts: str) -> str:
    sep = "" if root.endswith(":") or root.endswith("/") else "/"
    return root + sep + "/".join(p.strip("/") for p in parts if p)


def _common_flags(job: dict, dry_run: bool) -> list[str]:
    flags = ["--stats", "30s", "--stats-one-line", "-v", "--retries", "3", "--low-level-retries", "10"]
    if dry_run:
        flags.append("--dry-run")
    if job.get("bwlimit"):
        flags += ["--bwlimit", job["bwlimit"]]
    for e in job.get("excludes") or []:
        flags += ["--exclude", e]
    flags += job.get("extra_flags") or []
    return flags


def _make_git_bundle(job_id: str, log: _Log) -> Path:
    out = STAGING_DIR / job_id / "git-repository"
    out.mkdir(parents=True, exist_ok=True)
    bundle = out / "mnemosyneum.bundle"
    tmp = out / "mnemosyneum.bundle.tmp"
    r = subprocess.run(["git", "-C", str(REPO_ROOT), "bundle", "create", str(tmp), "--all"], capture_output=True, text=True)
    if r.returncode != 0:
        raise BackupError(sprache.t(f"git bundle fehlgeschlagen: {r.stderr.strip()[:300]}", f"git bundle failed: {r.stderr.strip()[:300]}"))
    tmp.replace(bundle)
    head = subprocess.run(["git", "-C", str(REPO_ROOT), "log", "-1", "--format=%h %s"], capture_output=True, text=True).stdout.strip()
    (out / "LIESMICH.txt").write_text(
        "Komplettes Git-Repository des Mnemosyneums (alle Branches, ganze Historie).\n"
        "Wiederherstellen:  git clone mnemosyneum.bundle Mnemosyneum\n"
        f"Stand: {_now()} -- letzter Commit: {head}\n"
        "Achtung: nicht committete Änderungen sind NICHT enthalten.\n")
    log.line(f"Git-Bundle erstellt ({bundle.stat().st_size // 1024} KB, Stand {head})")
    return out


def _mysql_dump(job_id: str, job: dict, ts: str, log: _Log, dry_run: bool) -> None:
    m = job["mysql"]
    conn = load_connections()[job["connection"]]
    csec = load_secret("conn", job["connection"])
    jsec = load_secret("job", job_id)
    target_dir = Path(job["local_target"]) / "datenbank"
    target = target_dir / f"{slug(m['db_name'])}-{ts}.sql.gz"
    if dry_run:
        log.line(f"(Probelauf) MySQL-Dump von '{m['db_name']}' würde nach {target} geschrieben")
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    port = m.get("ssh_port") or conn.get("port") or "22"
    ssh = ["ssh", "-p", port, "-o", f"UserKnownHostsFile={KNOWN_HOSTS_FILE}", "-o", "StrictHostKeyChecking=yes",
           "-o", "ConnectTimeout=20", "-o", "BatchMode=" + ("no" if csec.get("password") and not csec.get("key_pem") else "yes")]
    key_file = None
    env = dict(os.environ)
    if csec.get("key_pem"):
        key_file = STAGING_DIR / job_id / "ssh-key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(csec["key_pem"].strip() + "\n")
        os.chmod(key_file, 0o600)
        ssh += ["-i", str(key_file), "-o", "IdentitiesOnly=yes"]
    elif csec.get("password"):
        ssh = ["sshpass", "-e"] + ssh
        env["SSHPASS"] = csec["password"]
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"
    # The DB password comes via stdin (read), so it appears neither in the
    # process list here nor on the host as an argument.
    remote_cmd = ("read -r P; MYSQL_PWD=\"$P\" mysqldump --single-transaction --quick --routines --triggers "
                  f"--no-tablespaces -h {q(m['db_host'])} -u {q(m['db_user'])} {q(m['db_name'])} | gzip -c; "
                  "exit ${PIPESTATUS[0]}")
    ssh += [f"{conn['user']}@{conn['host']}", f"bash -c {q(remote_cmd)}"]
    tmp = target.with_suffix(".tmp")
    try:
        with tmp.open("wb") as out:
            r = subprocess.run(ssh, input=(jsec["mysql_password"] + "\n").encode(), stdout=out, stderr=subprocess.PIPE,
                               env=env, timeout=3600)
    finally:
        if key_file:
            key_file.unlink(missing_ok=True)
    if r.returncode != 0 or tmp.stat().st_size < 100:
        tmp.unlink(missing_ok=True)
        fehler = r.stderr.decode(errors="replace").strip()[:300]
        raise BackupError(sprache.t(f"MySQL-Dump fehlgeschlagen (Exit {r.returncode}): {fehler} -- erlaubt der Hoster SSH-Befehle (nicht nur SFTP)?",
                                    f"MySQL dump failed (exit {r.returncode}): {fehler} -- does the host allow SSH commands (not only SFTP)?"))
    tmp.replace(target)
    log.line(f"MySQL-Dump gespeichert: {target.name} ({target.stat().st_size // 1024} KB)")


def _prune_versions(list_root: str, env: dict, keep_days: int, log: _Log, dry_run: bool, local_dir: Path | None = None) -> None:
    cutoff = datetime.now() - timedelta(days=keep_days)
    if local_dir is not None:
        names = [p.name for p in local_dir.iterdir()] if local_dir.exists() else []
    else:
        r = _rclone(["lsjson", "--dirs-only", "--max-depth", "1", list_root], env, timeout=300)
        names = [e["Name"] for e in json.loads(r.stdout or "[]")] if r.returncode == 0 else []
    for name in sorted(names):
        try:
            dt = datetime.strptime(name[:15], "%Y%m%d-%H%M%S")
        except ValueError:
            continue
        if dt >= cutoff:
            continue
        if dry_run:
            log.line(f"(Probelauf) alte Version {name} würde gelöscht")
            continue
        if local_dir is not None:
            p = local_dir / name
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        else:
            _rclone(["purge", _join(list_root, name)], env, timeout=3600)
        log.line(f"Alte Version gelöscht: {name} (älter als {keep_days} Tage)")


def run_job(job_id: str, dry_run: bool = False, trigger: str = "manuell") -> bool:
    """Run one job now; returns True on success. Runs in its own process (CLI,
    scheduler or systemd-run from the backup page). Writes a log per run and
    the status into the state file; a per-job lock file keeps a job from
    running twice at the same time. Every error ends up in the status --
    nothing is raised except "unknown job" and "already running"."""
    jobs = load_jobs()
    job = jobs.get(job_id)
    if not job:
        raise BackupError(sprache.t(f"Job '{job_id}' existiert nicht", f"job '{job_id}' doesn't exist"))
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    lock = open(LOCK_DIR / f"{job_id}.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise BackupError(sprache.t("Job läuft bereits", "job is already running")) from None
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = LOG_DIR / f"{job_id}-{ts}{'-probelauf' if dry_run else ''}.log"
    log = _Log(log_path)
    update_job_state(job_id, status="running", started=_now(), finished=None, dry_run=dry_run, trigger=trigger,
                     log=_rel(log_path), error=None, unit=os.environ.get("MNEMO_BACKUP_UNIT"))
    log.line(f"Start: {job['name']} ({'holen' if job['direction'] == 'pull' else 'senden'}, Modus {job['mode']}, "
             f"Auslöser: {trigger}{', PROBELAUF' if dry_run else ''})")
    ok, error = True, None
    try:
        # Stay inside the normal failure path so a missing disk is visible
        # to the scheduler and never advances the last successful run.
        _check_job_mounts(job)
        verb = job["mode"]
        if job["direction"] == "pull":
            env = rclone_env_for_connection(job["connection"])
            src = remote_spec(job["connection"], job["remote_path"])
            target = Path(job["local_target"])
            if job.get("mysql", {}).get("enabled"):
                _mysql_dump(job_id, job, ts, log, dry_run)
            flags = _common_flags(job, dry_run)
            if job["versioning"]["enabled"]:
                flags += ["--backup-dir", str(target / "versionen" / ts)]
            if not dry_run:
                (target / "aktuell").mkdir(parents=True, exist_ok=True)
            log.line(f"rclone {verb} {src} -> {target / 'aktuell'}")
            r = _rclone([verb, src, str(target / "aktuell")] + flags, env, log=log.f)
            if r.returncode != 0:
                raise BackupError(sprache.t(f"rclone beendet mit Exit-Code {r.returncode} (Details im Protokoll)", f"rclone ended with exit code {r.returncode} (details in the log)"))
            if job["versioning"]["enabled"]:
                _prune_versions("", env, job["versioning"]["keep_days"], log, dry_run, local_dir=target / "versionen")
            if job.get("mysql", {}).get("enabled"):
                _prune_dumps(target / "datenbank", job, log, dry_run)
        else:
            root, env = _push_root(job_id, job)
            failures = 0
            for s in job["sources"]:
                if s.get("preset") == "git_bundle":
                    src = str(_make_git_bundle(job_id, log)) if not dry_run else str(REPO_ROOT / ".git")
                    if dry_run:
                        log.line("(Probelauf) Git-Bundle würde erstellt und übertragen")
                        continue
                else:
                    src = s["path"]
                    if not os.path.exists(src):
                        log.line(f"FEHLER: Quelle {src} existiert nicht -- übersprungen")
                        failures += 1
                        continue
                flags = _common_flags(job, dry_run)
                if job["versioning"]["enabled"]:
                    flags += ["--backup-dir", _join(root, "versionen", ts, s["label"])]
                dst = _join(root, "aktuell", s["label"])
                log.line(f"rclone {verb} {src} -> {'[verschlüsselt] ' if job['encrypt'].get('enabled') else ''}{dst}")
                r = _rclone([verb, src, dst] + flags, env, log=log.f)
                if r.returncode != 0:
                    log.line(f"FEHLER bei Quelle '{s['label']}': Exit-Code {r.returncode}")
                    failures += 1
            if job["versioning"]["enabled"]:
                _prune_versions(_join(root, "versionen"), env, job["versioning"]["keep_days"], log, dry_run)
            if failures:
                raise BackupError(sprache.t(f"{failures} von {len(job['sources'])} Quellen fehlgeschlagen (Details im Protokoll)", f"{failures} of {len(job['sources'])} sources failed (details in the log)"))
    except BackupError as exc:
        ok, error = False, str(exc)
    except Exception as exc:  # noqa: BLE001 -- every error should end up in the status
        ok, error = False, f"{type(exc).__name__}: {exc}"
    log.line("Fertig: OK" if ok else f"Fertig: FEHLER -- {error}")
    fields = {"status": "ok" if ok else "failed", "finished": _now(), "error": error}
    if ok and not dry_run:
        fields["last_ok"] = fields["finished"]
    if not dry_run:
        fields["last_scheduled_run"] = _now()
    update_job_state(job_id, **fields)
    log.f.close()
    # Release the lock explicitly: the scheduler runs several jobs in one
    # process, and the lock should not outlive the run.
    lock.close()
    return ok


def _prune_dumps(dump_dir: Path, job: dict, log: _Log, dry_run: bool) -> None:
    keep = job["versioning"]["keep_days"] if job["versioning"]["enabled"] else 30
    cutoff = datetime.now() - timedelta(days=keep)
    if not dump_dir.exists():
        return
    for f in sorted(dump_dir.glob("*.sql.gz")):
        mt = re.search(r"(\d{8}-\d{6})\.sql\.gz$", f.name)
        if mt and datetime.strptime(mt.group(1), "%Y%m%d-%H%M%S") < cutoff:
            if not dry_run:
                f.unlink()
            log.line(f"{'(Probelauf) ' if dry_run else ''}Alter Dump gelöscht: {f.name}")


def list_versions(job_id: str) -> list[str]:
    job = load_jobs()[job_id]
    if job["direction"] == "pull":
        d = Path(job["local_target"]) / "versionen"
        return sorted((p.name for p in d.iterdir()), reverse=True) if d.exists() else []
    root, env = _push_root(job_id, job)
    r = _rclone(["lsjson", "--dirs-only", "--max-depth", "1", _join(root, "versionen")], env, timeout=120)
    if r.returncode != 0:
        return []
    return sorted((e["Name"] for e in json.loads(r.stdout or "[]")), reverse=True)


def restore(job_id: str, target: str, version: str | None = None, trigger: str = "manuell") -> bool:
    """push job: fetch the state from the target back into a local folder (decrypted).

    Without version: current state. With version: only the files that were
    replaced/deleted in that run (that's how --backup-dir works).
    Never writes into a non-empty folder."""
    job = load_jobs().get(job_id)
    if not job:
        raise BackupError(sprache.t("Job nicht gefunden", "job not found"))
    if job["direction"] != "push":
        raise BackupError(sprache.t("Wiederherstellen gibt es nur für Sende-Jobs -- bei Hol-Jobs liegt die Kopie schon lokal", "restore is only available for push jobs -- for pull jobs the copy is already local"))
    settings = load_settings()
    tgt = Path(check_local_path(target, settings["pull_target_roots"], "Wiederherstellungsziel"))
    try:
        _check_job_mounts(job, restore_target=tgt)
    except BackupError as exc:
        # The web UI starts this command in the background. Report the
        # failure before creating the destination or touching the source.
        update_job_state(job_id, restore={"status": "failed", "finished": _now(), "error": str(exc)})
        raise
    if tgt.exists() and any(tgt.iterdir()):
        raise BackupError(sprache.t("Zielordner ist nicht leer -- bitte einen neuen/leeren Ordner angeben", "target folder is not empty -- please give a new/empty folder"))
    if version and not re.match(r"^\d{8}-\d{6}$", version):
        raise BackupError(sprache.t("Ungültige Version", "invalid version"))
    tgt.mkdir(parents=True, exist_ok=True)
    root, env = _push_root(job_id, job)
    src = _join(root, "versionen", version) if version else _join(root, "aktuell")
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = LOG_DIR / f"{job_id}-{ts}-wiederherstellung.log"
    log = _Log(log_path)
    update_job_state(job_id, restore={"status": "running", "started": _now(), "target": str(tgt), "version": version,
                                      "log": _rel(log_path)})
    log.line(f"Wiederherstellung {'Version ' + version if version else 'aktueller Stand'} -> {tgt}")
    r = _rclone(["copy", src, str(tgt), "--stats", "30s", "--stats-one-line", "-v"], env, log=log.f)
    ok = r.returncode == 0
    log.line("Fertig: OK" if ok else f"Fertig: FEHLER (Exit {r.returncode})")
    update_job_state(job_id, restore={"status": "ok" if ok else "failed", "finished": _now(), "target": str(tgt),
                                      "version": version, "log": _rel(log_path)})
    log.f.close()
    return ok


def due_jobs(now: datetime | None = None) -> list[str]:
    now = now or datetime.now()
    state = load_state()
    out = []
    for job_id, job in load_jobs().items():
        if not job.get("enabled"):
            continue
        ld = last_due(job.get("schedule") or {}, now)
        if ld is None:
            continue
        last = state.get(job_id, {}).get("last_scheduled_run")
        last_dt = datetime.fromisoformat(last).replace(tzinfo=None) if last else None
        if last_dt is None or last_dt < ld:
            out.append(job_id)
    return out


def cleanup_logs() -> None:
    keep = load_settings().get("log_keep_days", 60)
    cutoff = time.time() - keep * 86400
    for f in LOG_DIR.glob("*.log"):
        if f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)


def spawn(args: list[str], unit_hint: str) -> str:
    """Lauf als eigene transiente systemd-Unit starten (losgeloest vom API-Prozess)."""
    unit = f"mnemo-backup-{unit_hint}-{int(time.time())}"
    subprocess.run(["systemd-run", f"--unit={unit}", "--collect", "--quiet", f"--setenv=MNEMO_BACKUP_UNIT={unit}",
                    "--property=Nice=10", "--property=IOSchedulingClass=idle",
                    "python3", str(SELF)] + args, check=True)
    return unit


def cancel(job_id: str) -> None:
    unit = load_state().get(job_id, {}).get("unit")
    if not unit:
        raise BackupError(sprache.t("Kein laufender Lauf bekannt", "no running run known"))
    subprocess.run(["systemctl", "stop", unit], check=False)
    update_job_state(job_id, status="failed", finished=_now(), error="Abgebrochen")


def overview() -> dict:
    conns = load_connections()
    jobs = load_jobs()
    state = load_state()
    now = datetime.now()
    out_jobs = []
    for jid, j in jobs.items():
        st = state.get(jid, {})
        # Detect a stuck "running" (e.g. restart in the middle of a run)
        if st.get("status") == "running" and st.get("unit"):
            r = subprocess.run(["systemctl", "is-active", st["unit"]], capture_output=True, text=True)
            if r.stdout.strip() not in ("active", "activating"):
                st = {**st, "status": "failed", "error": st.get("error") or "Lauf wurde unerwartet beendet"}
        nd = next_due(j.get("schedule") or {}, now) if j.get("enabled") else None
        st = sprache.gespeichert_felder(st, "error")
        if st.get("restore"):
            st = {**st, "restore": sprache.gespeichert_felder(st["restore"], "error")}
        out_jobs.append({"id": jid, **j, "state": st, "next_run": nd.isoformat(timespec="minutes") if nd else None})
    return {
        "connections": [public_connection(cid, c) for cid, c in conns.items()],
        "jobs": out_jobs,
        "connection_types": {k: {"label": v["label"], "default_port": v["default_port"]} for k, v in CONNECTION_TYPES.items()},
        "source_presets": SOURCE_PRESETS,
        "settings": load_settings(),
    }


def read_log(job_id: str, which: str = "run", lines: int = 200) -> dict:
    st = load_state().get(job_id, {})
    rel = (st.get("restore") or {}).get("log") if which == "restore" else st.get("log")
    if not rel:
        # Mount checks run before a restore log is opened.
        if which == "restore" and (st.get("restore") or {}).get("error"):
            return {"log": None, "lines": [sprache.gespeichert(st["restore"]["error"])]}
        return {"log": None, "lines": []}
    p = REPO_ROOT / rel
    try:
        content = p.read_text(errors="replace").splitlines()
    except OSError:
        content = []
    return {"log": rel, "lines": content[-lines:]}


# --- CLI ---------------------------------------------------------------------
def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "list":
            for j in overview()["jobs"]:
                st = j["state"]
                print(f"{j['id']:<28} {j['direction']:<5} {'an ' if j['enabled'] else 'aus'} "
                      f"{j['schedule']['type']:<8} {st.get('status', '-'):<8} {st.get('finished') or ''}")
            return 0
        if cmd == "run":
            return 0 if run_job(rest[0], dry_run="--dry-run" in rest,
                                trigger="Zeitplan" if "--scheduled" in rest else "manuell") else 1
        if cmd == "due":
            cleanup_logs()
            rc = 0
            for jid in due_jobs():
                try:
                    if not run_job(jid, trigger="Zeitplan"):
                        rc = 1
                except BackupError as exc:
                    print(f"{jid}: {exc}", file=sys.stderr)
            return rc
        if cmd == "test":
            print(json.dumps(test_connection(rest[0]), indent=2, ensure_ascii=False))
            return 0
        if cmd == "restore":
            version = rest[rest.index("--version") + 1] if "--version" in rest else None
            return 0 if restore(rest[0], rest[1], version) else 1
    except BackupError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    print(f"Unbekannter Befehl '{cmd}'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
