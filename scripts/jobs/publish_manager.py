"""Publishing: upload small websites directly to the webspace (ADR-0081).

Builds on backup_manager.py (same connections, same rclone
control without rclone.conf, same path permissions) and adds what
a backup job deliberately doesn't do: files land *directly* in the target folder
(no aktuell/<name>/ layout, no encryption).

A "site" (config/mnemo/backup/sites.json, Git) = name + connection +
target folder + source:

- source.type "upload": files/ZIPs from the phone. Every upload
  creates a state under generated/publish/<seite>/uploads/<ts>/
  (ZIPs are unpacked safely there); the newest one is published.
- source.type "folder": a folder on the Mnemosyneum (within the
  push_source_roots, e.g. a site that Claude builds in the repo/Private).

Flow of a publication (as its own systemd unit):
1. Backup: the complete previous target folder is copied to
   generated/publish/<seite>/runs/<ts>/vorher/ (up to
   settings.publish_backup_limit_mb, default 500 MB).
2. rclone copy (default: only upload/overwrite) or sync
   (mirror: delete at the target what is missing in the source).
3. "Undo" = rclone sync vorher/ -> target, restores exactly the
   state before the last publication.

CLI (for systemd-run from the Job API):
    publish_manager.py publish <seite> [--force-all] [--allow-no-backup]
    publish_manager.py undo <seite>
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import backup_manager as bm
from backup_manager import BackupError
import sprache  # ADR-0149: messages German/English per request

SITES_FILE = bm.CONFIG_DIR / "sites.json"
PUBLISH_DIR = bm.REPO_ROOT / "generated" / "publish"
SELF = Path(__file__).resolve()

MAX_UPLOAD_BYTES = 1024 ** 3          # per file/ZIP
MAX_EXTRACT_BYTES = 2 * 1024 ** 3     # unpacked per ZIP
MAX_EXTRACT_FILES = 20000
KEEP_UPLOADS = 3
KEEP_RUNS = 5
SESSION_MAX_AGE_S = 15 * 60           # several files = one state, as long as uploading is swift


def _state_key(site_id: str) -> str:
    return f"site:{site_id}"


def load_sites() -> dict:
    return bm._read_json(SITES_FILE, {})


def _site(site_id: str) -> dict:
    s = load_sites().get(site_id)
    if not s:
        raise BackupError(sprache.t("Seite nicht gefunden", "site not found"))
    return s


def _limit_mb() -> int:
    return int(bm.load_settings().get("publish_backup_limit_mb", 500))


# --- Sites -------------------------------------------------------------------
def save_site(data: dict) -> dict:
    sites = load_sites()
    conns = bm.load_connections()
    name = (data.get("name") or "").strip()
    if not name:
        raise BackupError(sprache.t("Name der Seite fehlt", "site name missing"))
    site_id = data.get("id") or bm.unique_id(name, sites)
    bm._check_id(site_id, "Seiten")
    if data.get("connection") not in conns:
        raise BackupError(sprache.t("Verbindung fehlt oder existiert nicht", "connection missing or doesn't exist"))
    src = data.get("source") or {}
    stype = src.get("type") or "upload"
    if stype not in ("upload", "folder"):
        raise BackupError(sprache.t("Quelle muss 'upload' oder 'folder' sein", "source must be 'upload' or 'folder'"))
    source = {"type": stype}
    if stype == "folder":
        source["path"] = bm.check_local_path((src.get("path") or "").strip(), bm.load_settings()["push_source_roots"], "Quellordner")
    mode = data.get("mode") or "copy"
    if mode not in ("copy", "sync"):
        raise BackupError(sprache.t("Modus muss 'copy' oder 'sync' sein", "mode must be 'copy' or 'sync'"))
    url = (data.get("url") or "").strip()
    if url and not re.match(r"^https?://", url):
        raise BackupError(sprache.t("Adresse der Seite muss mit http:// oder https:// beginnen", "the address of the site must start with http:// or https://"))
    site = {
        "name": name, "connection": data["connection"],
        "remote_path": bm._clean_remote_path(data.get("remote_path") or ""),
        "source": source, "mode": mode, "url": url,
        "excludes": [e.strip() for e in (data.get("excludes") or []) if isinstance(e, str) and e.strip()][:100],
        "modified": bm._now(),
    }
    if mode == "sync" and not site["remote_path"] and not bm.load_connections()[site["connection"]].get("base_path"):
        # Mirroring into the webspace's start folder would delete everything else there
        raise BackupError(sprache.t("Spiegeln braucht einen Zielordner (nicht den Startordner des Webspace)", "mirroring needs a target folder (not the webspace's root folder)"))
    sites[site_id] = site
    bm._write_json(SITES_FILE, sites)
    return {"id": site_id, **site}


def delete_site(site_id: str) -> None:
    sites = load_sites()
    if sites.pop(site_id, None) is None:
        raise BackupError(sprache.t("Seite nicht gefunden", "site not found"))
    if bm.load_state().get(_state_key(site_id), {}).get("status") == "running":
        raise BackupError(sprache.t("Seite wird gerade veröffentlicht", "site is being published right now"))
    bm._write_json(SITES_FILE, sites)
    shutil.rmtree(PUBLISH_DIR / site_id, ignore_errors=True)
    bm._with_state(lambda s: s.pop(_state_key(site_id), None))


# --- Uploads -----------------------------------------------------------------
def _uploads_dir(site_id: str) -> Path:
    return PUBLISH_DIR / site_id / "uploads"


def _latest_upload(site_id: str) -> Path | None:
    d = _uploads_dir(site_id)
    if not d.exists():
        return None
    snaps = sorted(p for p in d.iterdir() if p.is_dir() and re.match(r"^\d{8}-\d{6}$", p.name))
    return snaps[-1] if snaps else None


def _safe_rel(name: str) -> Path:
    """Relativer Pfad aus Dateiname/ZIP-Eintrag -- ohne absolute Pfade und '..' (Zip-Slip)."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise BackupError(sprache.t(f"Ungültiger Dateiname: {name}", f"invalid file name: {name}"))
    return Path(*parts)


def _extract_zip(zpath: Path, dest: Path) -> int:
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as exc:
        raise BackupError(sprache.t("ZIP-Datei ist beschädigt", "ZIP file is damaged")) from exc
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")
                 and not i.filename.rsplit("/", 1)[-1] in (".DS_Store", "Thumbs.db")]
        if len(infos) > MAX_EXTRACT_FILES:
            raise BackupError(sprache.t(f"ZIP enthält zu viele Dateien (> {MAX_EXTRACT_FILES})", f"ZIP contains too many files (> {MAX_EXTRACT_FILES})"))
        if sum(i.file_size for i in infos) > MAX_EXTRACT_BYTES:
            raise BackupError(sprache.t("ZIP ist entpackt größer als 2 GB", "ZIP is larger than 2 GB when unpacked"))
        # If everything lies in exactly one top folder (typical for "compress
        # folder"), drop it -- index.html should land directly in the
        # target folder, not in a subfolder.
        rels = [_safe_rel(i.filename) for i in infos]
        tops = {r.parts[0] for r in rels}
        strip = len(tops) == 1 and all(len(r.parts) > 1 for r in rels)
        for info, rel in zip(infos, rels):
            target = dest / (Path(*rel.parts[1:]) if strip else rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            mt = datetime(*info.date_time).timestamp()
            os.utime(target, (mt, mt))
        return len(infos)


def receive_upload(site_id: str, filename: str, rfile, length: int, session: str | None) -> dict:
    """Add a file (or a ZIP) to the current upload state.

    Without a valid session a new state begins. The page sends several files of
    one upload with the same session (= name of the
    state), they land together in one state."""
    site = _site(site_id)
    if site["source"]["type"] != "upload":
        raise BackupError(sprache.t("Diese Seite veröffentlicht einen Ordner auf dem Server, keinen Upload", "this site publishes a folder on the server, not an upload"))
    if length <= 0 or length > MAX_UPLOAD_BYTES:
        raise BackupError(sprache.t("Datei fehlt oder ist größer als 1 GB", "file missing or larger than 1 GB"))
    rel = _safe_rel(filename or "datei")
    udir = _uploads_dir(site_id)
    snap = None
    if session and re.match(r"^\d{8}-\d{6}$", session) and (udir / session).is_dir():
        if time.time() - (udir / session).stat().st_ctime < SESSION_MAX_AGE_S:
            snap = udir / session
    if snap is None:
        snap = udir / datetime.now().strftime("%Y%m%d-%H%M%S")
        while snap.exists():
            time.sleep(1)
            snap = udir / datetime.now().strftime("%Y%m%d-%H%M%S")
        snap.mkdir(parents=True)
    tmp = snap.parent / f".{snap.name}-{os.getpid()}-{time.time_ns()}.part"
    remaining = length
    with tmp.open("wb") as f:
        while remaining > 0:
            chunk = rfile.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            f.write(chunk)
            remaining -= len(chunk)
    if remaining > 0:
        tmp.unlink(missing_ok=True)
        raise BackupError(sprache.t("Upload abgebrochen -- bitte erneut versuchen", "upload interrupted -- please try again"))
    try:
        if rel.suffix.lower() == ".zip":
            count = _extract_zip(tmp, snap)
        else:
            target = snap / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(tmp), target)
            count = 1
    finally:
        tmp.unlink(missing_ok=True)
    # clean up old states
    snaps = sorted(p for p in udir.iterdir() if p.is_dir() and re.match(r"^\d{8}-\d{6}$", p.name))
    for old in snaps[:-KEEP_UPLOADS]:
        shutil.rmtree(old, ignore_errors=True)
    return {"session": snap.name, "added": count, "upload": upload_info(site_id)}


def upload_info(site_id: str) -> dict | None:
    snap = _latest_upload(site_id)
    if not snap:
        return None
    files = [p for p in snap.rglob("*") if p.is_file()]
    return {"name": snap.name, "files": len(files), "bytes": sum(p.stat().st_size for p in files),
            "has_index": (snap / "index.html").exists() or (snap / "index.php").exists(),
            "sample": sorted(str(p.relative_to(snap)) for p in files)[:15]}


def _source_dir(site_id: str, site: dict) -> Path:
    if site["source"]["type"] == "folder":
        p = Path(bm.check_local_path(site["source"]["path"], bm.load_settings()["push_source_roots"], "Quellordner"))
        if not p.is_dir():
            raise BackupError(sprache.t(f"Quellordner {p} existiert nicht", f"source folder {p} doesn't exist"))
        return p
    snap = _latest_upload(site_id)
    if not snap:
        raise BackupError(sprache.t("Noch nichts hochgeladen", "nothing uploaded yet"))
    return snap


# --- Preview -----------------------------------------------------------------
def _excl_flags(site: dict) -> list[str]:
    out = []
    for e in site.get("excludes") or []:
        out += ["--exclude", e]
    return out


def preview(site_id: str) -> dict:
    """Was wuerde eine Veroeffentlichung aendern? (rclone check, nichts wird geschrieben)"""
    site = _site(site_id)
    src = _source_dir(site_id, site)
    env = bm.rclone_env_for_connection(site["connection"])
    dst = bm.remote_spec(site["connection"], site["remote_path"])
    r = bm._rclone(["check", str(src), dst, "--combined", "-", "--contimeout", "15s", "--timeout", "60s",
                    "--low-level-retries", "2", "--retries", "1"] + _excl_flags(site), env, timeout=300)
    new, changed, same, only_remote, errors = [], [], [], [], []
    for line in (r.stdout or "").splitlines():
        if len(line) < 3:
            continue
        flag, path = line[0], line[2:]
        {"+": new, "*": changed, "=": same, "-": only_remote, "!": errors}.get(flag, errors).append(path)
    if r.returncode not in (0, 1) and not (new or changed or same or only_remote):
        # Target folder doesn't exist yet -> everything new
        if "directory not found" in (r.stderr or "").lower():
            new = sorted(str(p.relative_to(src)) for p in src.rglob("*") if p.is_file())
        else:
            raise BackupError(bm._short_err(r.stderr))
    lim = 300
    return {
        "source": str(src), "target": dst.split(":", 1)[1] or "/", "mode": site["mode"],
        "new": sorted(new)[:lim], "changed": sorted(changed)[:lim],
        "deleted": sorted(only_remote)[:lim] if site["mode"] == "sync" else [],
        "kept_remote": len(only_remote) if site["mode"] == "copy" else 0,
        "unchanged": len(same), "errors": errors[:20],
        "counts": {"new": len(new), "changed": len(changed), "unchanged": len(same),
                   "deleted": len(only_remote) if site["mode"] == "sync" else 0},
        "note": ("Hinweis: Diese Verbindung liefert keine Prüfsummen -- Dateien gleicher Größe gelten als "
                 "unverändert. Im Zweifel „Alle Dateien neu hochladen“ wählen.")
        if bm.load_connections()[site["connection"]]["type"] in ("ftp", "ftps", "ftps-implicit") else None,
    }


# --- Publishing --------------------------------------------------------------
def _runs_dir(site_id: str) -> Path:
    return PUBLISH_DIR / site_id / "runs"


def publish(site_id: str, force_all: bool = False, allow_no_backup: bool = False) -> bool:
    site = _site(site_id)
    key = _state_key(site_id)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = _runs_dir(site_id) / ts
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = bm.LOG_DIR / f"seite-{site_id}-{ts}.log"
    log = bm._Log(log_path)
    bm.update_job_state(key, status="running", action="publish", started=bm._now(), finished=None, error=None,
                        log=bm._rel(log_path), unit=os.environ.get("MNEMO_BACKUP_UNIT"))
    ok, error, backed_up = True, None, False
    try:
        src = _source_dir(site_id, site)
        env = bm.rclone_env_for_connection(site["connection"])
        dst = bm.remote_spec(site["connection"], site["remote_path"])
        log.line(f"Veröffentlichen: {site['name']} -- {src} -> {dst} (Modus {site['mode']})")

        # 1. Backup of the previous target folder
        r = bm._rclone(["size", "--json", dst], env, timeout=600)
        if r.returncode == 0:
            size = json.loads(r.stdout or "{}")
            mb = size.get("bytes", 0) / 1024 ** 2
            if size.get("count", 0) == 0:
                log.line("Zielordner ist leer oder neu -- nichts zu sichern")
                backed_up = True
            elif mb > _limit_mb() and not allow_no_backup:
                raise BackupError(sprache.t(
                    f"Zielordner ist {mb:.0f} MB groß (Grenze für die Rückgängig-Sicherung: {_limit_mb()} MB) -- "
                    "mit „ohne Sicherung“ trotzdem veröffentlichen oder Grenze in settings.json erhöhen",
                    f"target folder is {mb:.0f} MB (limit for the undo backup: {_limit_mb()} MB) -- "
                    "publish \"without backup\" anyway or raise the limit in settings.json"))
            elif mb > _limit_mb():
                log.line(f"WARNUNG: Zielordner {mb:.0f} MB -- ohne Rückgängig-Sicherung veröffentlicht (ausdrücklich gewählt)")
            else:
                log.line(f"Sichere bisherigen Stand ({size.get('count')} Dateien, {mb:.1f} MB) für „Rückgängig“ …")
                rb = bm._rclone(["copy", dst, str(run_dir / "vorher"), "-v"], env, log=log.f)
                if rb.returncode != 0:
                    raise BackupError(sprache.t("Sicherung des bisherigen Stands fehlgeschlagen -- nichts veröffentlicht", "backup of the previous state failed -- nothing published"))
                backed_up = True
        else:
            log.line("Zielordner existiert noch nicht -- wird angelegt")
            backed_up = True

        # 2. Upload
        flags = ["-v", "--stats", "20s", "--stats-one-line", "--retries", "3"] + _excl_flags(site)
        if force_all:
            flags.append("--ignore-times")
        r = bm._rclone([site["mode"], str(src), dst] + flags, env, log=log.f)
        if r.returncode != 0:
            raise BackupError(sprache.t(f"Hochladen fehlgeschlagen (Exit {r.returncode}) -- Details im Protokoll", f"upload failed (exit {r.returncode}) -- details in the log")
                              + ("; mit „Rückgängig“ lässt sich der vorherige Stand wiederherstellen" if backed_up else ""))
        bm._write_json(run_dir / "manifest.json", {"site": site_id, "source": str(src), "target": dst, "mode": site["mode"],
                                                   "backed_up": backed_up, "finished": bm._now()})
    except BackupError as exc:
        ok, error = False, str(exc)
    except Exception as exc:  # noqa: BLE001
        ok, error = False, f"{type(exc).__name__}: {exc}"
    log.line("Fertig: OK" if ok else f"Fertig: FEHLER -- {error}")
    if not backed_up:
        shutil.rmtree(run_dir, ignore_errors=True)
    else:
        (run_dir / "backed_up").touch()
    runs = sorted(p for p in _runs_dir(site_id).iterdir() if p.is_dir())
    for old in runs[:-KEEP_RUNS]:
        shutil.rmtree(old, ignore_errors=True)
    fields = {"status": "ok" if ok else "failed", "finished": bm._now(), "error": error}
    if ok:
        fields["last_published"] = fields["finished"]
    bm.update_job_state(key, **fields)
    log.f.close()
    return ok


def _undo_candidate(site_id: str) -> Path | None:
    d = _runs_dir(site_id)
    if not d.exists():
        return None
    runs = sorted((p for p in d.iterdir() if p.is_dir() and (p / "backed_up").exists() and not (p / "undone").exists()), reverse=True)
    return runs[0] if runs else None


def undo(site_id: str) -> bool:
    site = _site(site_id)
    key = _state_key(site_id)
    run = _undo_candidate(site_id)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = bm.LOG_DIR / f"seite-{site_id}-{ts}-rueckgaengig.log"
    log = bm._Log(log_path)
    bm.update_job_state(key, status="running", action="undo", started=bm._now(), finished=None, error=None,
                        log=bm._rel(log_path), unit=os.environ.get("MNEMO_BACKUP_UNIT"))
    ok, error = True, None
    try:
        if not run:
            raise BackupError(sprache.t("Keine Veröffentlichung mit Sicherung zum Rückgängigmachen vorhanden", "no publication with a backup to undo"))
        env = bm.rclone_env_for_connection(site["connection"])
        dst = bm.remote_spec(site["connection"], site["remote_path"])
        before = run / "vorher"
        log.line(f"Rückgängig: stelle Stand vor der Veröffentlichung vom {run.name} wieder her -> {dst}")
        if before.exists() and any(before.rglob("*")):
            r = bm._rclone(["sync", str(before), dst, "-v"], env, log=log.f)
        else:
            log.line("Zielordner war vorher leer -- lösche die veröffentlichten Dateien")
            r = bm._rclone(["delete", dst, "-v", "--rmdirs"], env, log=log.f)
        if r.returncode != 0:
            raise BackupError(sprache.t(f"Rückgängig fehlgeschlagen (Exit {r.returncode}) -- Details im Protokoll", f"undo failed (exit {r.returncode}) -- details in the log"))
        (run / "undone").touch()
    except BackupError as exc:
        ok, error = False, str(exc)
    except Exception as exc:  # noqa: BLE001
        ok, error = False, f"{type(exc).__name__}: {exc}"
    log.line("Fertig: OK" if ok else f"Fertig: FEHLER -- {error}")
    bm.update_job_state(key, status="ok" if ok else "failed", finished=bm._now(), error=error)
    log.f.close()
    return ok


def spawn(args: list[str], unit_hint: str) -> str:
    unit = f"mnemo-publish-{unit_hint}-{int(time.time())}"
    subprocess.run(["systemd-run", f"--unit={unit}", "--collect", "--quiet", f"--setenv=MNEMO_BACKUP_UNIT={unit}",
                    f"--working-directory={SELF.parent}", "python3", str(SELF)] + args, check=True)
    return unit


def cancel(site_id: str) -> None:
    st = bm.load_state().get(_state_key(site_id), {})
    if st.get("status") != "running" or not st.get("unit"):
        raise BackupError(sprache.t("Nichts läuft gerade", "nothing is running"))
    subprocess.run(["systemctl", "stop", st["unit"]], check=False)
    bm.update_job_state(_state_key(site_id), status="failed", finished=bm._now(), error="Abgebrochen")


def sites_overview() -> list[dict]:
    state = bm.load_state()
    out = []
    for sid, s in load_sites().items():
        st = dict(state.get(_state_key(sid), {}))
        if st.get("status") == "running" and st.get("unit"):
            r = subprocess.run(["systemctl", "is-active", st["unit"]], capture_output=True, text=True)
            if r.stdout.strip() not in ("active", "activating"):
                st.update(status="failed", error=st.get("error") or "Lauf wurde unerwartet beendet")
        cand = _undo_candidate(sid)
        out.append({"id": sid, **s, "state": st, "upload": upload_info(sid) if s["source"]["type"] == "upload" else None,
                    "undo_available": cand.name if cand else None})
    return out


def read_log(site_id: str, lines: int = 200) -> dict:
    rel = bm.load_state().get(_state_key(site_id), {}).get("log")
    if not rel:
        return {"log": None, "lines": []}
    try:
        content = (bm.REPO_ROOT / rel).read_text(errors="replace").splitlines()
    except OSError:
        content = []
    return {"log": rel, "lines": content[-lines:]}


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 0
    try:
        if argv[0] == "publish":
            return 0 if publish(argv[1], force_all="--force-all" in argv, allow_no_backup="--allow-no-backup" in argv) else 1
        if argv[0] == "undo":
            return 0 if undo(argv[1]) else 1
        if argv[0] == "preview":
            print(json.dumps(preview(argv[1]), indent=2, ensure_ascii=False))
            return 0
    except BackupError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    print(f"Unbekannter Befehl '{argv[0]}'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
