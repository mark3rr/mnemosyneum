"""Veroeffentlichen: kleine Websites direkt auf den Webspace laden (ADR-0081).

Baut auf backup_manager.py auf (gleiche Verbindungen, gleiche rclone-
Ansteuerung ohne rclone.conf, gleiche Pfad-Freigaben) und ergaenzt, was
ein Backup-Job bewusst nicht tut: Dateien landen *direkt* im Zielordner
(kein aktuell/<name>/-Layout, keine Verschluesselung).

Eine "Seite" (config/mnemo/backup/sites.json, Git) = Name + Verbindung +
Zielordner + Quelle:

- source.type "upload": Dateien/ZIPs vom Handy. Jeder Upload-Vorgang
  erzeugt einen Stand unter generated/publish/<seite>/uploads/<ts>/
  (ZIPs werden dort sicher entpackt); veroeffentlicht wird der neueste.
- source.type "folder": ein Ordner auf dem Mnemosyneum (innerhalb der
  push_source_roots, z. B. eine Seite, die Claude im Repo/Private baut).

Ablauf einer Veroeffentlichung (als eigene systemd-Unit):
1. Sicherung: der komplette bisherige Zielordner wird nach
   generated/publish/<seite>/runs/<ts>/vorher/ kopiert (bis
   settings.publish_backup_limit_mb, Standard 500 MB).
2. rclone copy (Standard: nur hochladen/ueberschreiben) oder sync
   (spiegeln: am Ziel loeschen, was in der Quelle fehlt).
3. "Rueckgaengig" = rclone sync vorher/ -> Ziel, stellt exakt den
   Zustand vor der letzten Veroeffentlichung her.

CLI (fuer systemd-run aus der Job API):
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

SITES_FILE = bm.CONFIG_DIR / "sites.json"
PUBLISH_DIR = bm.REPO_ROOT / "generated" / "publish"
SELF = Path(__file__).resolve()

MAX_UPLOAD_BYTES = 1024 ** 3          # je Datei/ZIP
MAX_EXTRACT_BYTES = 2 * 1024 ** 3     # entpackt je ZIP
MAX_EXTRACT_FILES = 20000
KEEP_UPLOADS = 3
KEEP_RUNS = 5
SESSION_MAX_AGE_S = 15 * 60           # mehrere Dateien = ein Stand, solange zuegig hochgeladen wird


def _state_key(site_id: str) -> str:
    return f"site:{site_id}"


def load_sites() -> dict:
    return bm._read_json(SITES_FILE, {})


def _site(site_id: str) -> dict:
    s = load_sites().get(site_id)
    if not s:
        raise BackupError("Seite nicht gefunden")
    return s


def _limit_mb() -> int:
    return int(bm.load_settings().get("publish_backup_limit_mb", 500))


# --- Seiten ------------------------------------------------------------------
def save_site(data: dict) -> dict:
    sites = load_sites()
    conns = bm.load_connections()
    name = (data.get("name") or "").strip()
    if not name:
        raise BackupError("Name der Seite fehlt")
    site_id = data.get("id") or bm.unique_id(name, sites)
    bm._check_id(site_id, "Seiten")
    if data.get("connection") not in conns:
        raise BackupError("Verbindung fehlt oder existiert nicht")
    src = data.get("source") or {}
    stype = src.get("type") or "upload"
    if stype not in ("upload", "folder"):
        raise BackupError("Quelle muss 'upload' oder 'folder' sein")
    source = {"type": stype}
    if stype == "folder":
        source["path"] = bm.check_local_path((src.get("path") or "").strip(), bm.load_settings()["push_source_roots"], "Quellordner")
    mode = data.get("mode") or "copy"
    if mode not in ("copy", "sync"):
        raise BackupError("Modus muss 'copy' oder 'sync' sein")
    url = (data.get("url") or "").strip()
    if url and not re.match(r"^https?://", url):
        raise BackupError("Adresse der Seite muss mit http:// oder https:// beginnen")
    site = {
        "name": name, "connection": data["connection"],
        "remote_path": bm._clean_remote_path(data.get("remote_path") or ""),
        "source": source, "mode": mode, "url": url,
        "excludes": [e.strip() for e in (data.get("excludes") or []) if isinstance(e, str) and e.strip()][:100],
        "modified": bm._now(),
    }
    if mode == "sync" and not site["remote_path"] and not bm.load_connections()[site["connection"]].get("base_path"):
        # Spiegeln in den Startordner des Webspace wuerde dort alles andere loeschen
        raise BackupError("Spiegeln braucht einen Zielordner (nicht den Startordner des Webspace)")
    sites[site_id] = site
    bm._write_json(SITES_FILE, sites)
    return {"id": site_id, **site}


def delete_site(site_id: str) -> None:
    sites = load_sites()
    if sites.pop(site_id, None) is None:
        raise BackupError("Seite nicht gefunden")
    if bm.load_state().get(_state_key(site_id), {}).get("status") == "running":
        raise BackupError("Seite wird gerade veröffentlicht")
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
        raise BackupError(f"Ungültiger Dateiname: {name}")
    return Path(*parts)


def _extract_zip(zpath: Path, dest: Path) -> int:
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as exc:
        raise BackupError("ZIP-Datei ist beschädigt") from exc
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")
                 and not i.filename.rsplit("/", 1)[-1] in (".DS_Store", "Thumbs.db")]
        if len(infos) > MAX_EXTRACT_FILES:
            raise BackupError(f"ZIP enthält zu viele Dateien (> {MAX_EXTRACT_FILES})")
        if sum(i.file_size for i in infos) > MAX_EXTRACT_BYTES:
            raise BackupError("ZIP ist entpackt größer als 2 GB")
        # Liegt alles in genau einem Oberordner (typisch fuer "Ordner
        # komprimieren"), diesen weglassen -- index.html soll direkt im
        # Zielordner landen, nicht in einem Unterordner.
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
    """Eine Datei (oder ein ZIP) in den aktuellen Upload-Stand aufnehmen.

    Ohne gueltige Sitzung beginnt ein neuer Stand. Mehrere Dateien eines
    Upload-Vorgangs schickt die Seite mit derselben Sitzung (= Name des
    Stands), sie landen zusammen in einem Stand."""
    site = _site(site_id)
    if site["source"]["type"] != "upload":
        raise BackupError("Diese Seite veröffentlicht einen Ordner auf dem Server, keinen Upload")
    if length <= 0 or length > MAX_UPLOAD_BYTES:
        raise BackupError("Datei fehlt oder ist größer als 1 GB")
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
        raise BackupError("Upload abgebrochen -- bitte erneut versuchen")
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
    # alte Staende aufraeumen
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
            raise BackupError(f"Quellordner {p} existiert nicht")
        return p
    snap = _latest_upload(site_id)
    if not snap:
        raise BackupError("Noch nichts hochgeladen")
    return snap


# --- Vorschau ----------------------------------------------------------------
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
        # Zielordner existiert noch nicht -> alles neu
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


# --- Veroeffentlichen --------------------------------------------------------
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

        # 1. Sicherung des bisherigen Zielordners
        r = bm._rclone(["size", "--json", dst], env, timeout=600)
        if r.returncode == 0:
            size = json.loads(r.stdout or "{}")
            mb = size.get("bytes", 0) / 1024 ** 2
            if size.get("count", 0) == 0:
                log.line("Zielordner ist leer oder neu -- nichts zu sichern")
                backed_up = True
            elif mb > _limit_mb() and not allow_no_backup:
                raise BackupError(f"Zielordner ist {mb:.0f} MB groß (Grenze für die Rückgängig-Sicherung: {_limit_mb()} MB) -- "
                                  "mit „ohne Sicherung“ trotzdem veröffentlichen oder Grenze in settings.json erhöhen")
            elif mb > _limit_mb():
                log.line(f"WARNUNG: Zielordner {mb:.0f} MB -- ohne Rückgängig-Sicherung veröffentlicht (ausdrücklich gewählt)")
            else:
                log.line(f"Sichere bisherigen Stand ({size.get('count')} Dateien, {mb:.1f} MB) für „Rückgängig“ …")
                rb = bm._rclone(["copy", dst, str(run_dir / "vorher"), "-v"], env, log=log.f)
                if rb.returncode != 0:
                    raise BackupError("Sicherung des bisherigen Stands fehlgeschlagen -- nichts veröffentlicht")
                backed_up = True
        else:
            log.line("Zielordner existiert noch nicht -- wird angelegt")
            backed_up = True

        # 2. Hochladen
        flags = ["-v", "--stats", "20s", "--stats-one-line", "--retries", "3"] + _excl_flags(site)
        if force_all:
            flags.append("--ignore-times")
        r = bm._rclone([site["mode"], str(src), dst] + flags, env, log=log.f)
        if r.returncode != 0:
            raise BackupError(f"Hochladen fehlgeschlagen (Exit {r.returncode}) -- Details im Protokoll"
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
            raise BackupError("Keine Veröffentlichung mit Sicherung zum Rückgängigmachen vorhanden")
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
            raise BackupError(f"Rückgängig fehlgeschlagen (Exit {r.returncode}) -- Details im Protokoll")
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
        raise BackupError("Nichts läuft gerade")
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
