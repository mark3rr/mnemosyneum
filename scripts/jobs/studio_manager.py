"""Local video inbox, private render cache and shared night/manual lock (ADR-0183)."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import threading
import time

ROOT = Path("/var/lib/mnemo-studio")
FOLDER = "Archive/Kreativstudio"
MAX_BYTES = 8 * 1024**3
OUTPUTS = {"thumb-1.jpg": "image/jpeg", "thumb-2.jpg": "image/jpeg",
           "thumb-3.jpg": "image/jpeg", "short.mp4": "video/mp4", "cuts.csv": "text/csv"}


def inbox():
    archive = Path("/srv/mnemo/archive")
    if not archive.exists():
        config = Path("/etc/mnemosyneum/install.conf")
        if config.exists():
            match = re.search(r'^ARCHIVE="(/[^"\n]+)"$', config.read_text(), re.M)
            if not match:
                return None
            archive = Path(match[1])
        else:
            disks = [p for p in Path("/srv").glob("dev-disk-by-*/Archive")
                     if p.parent.is_mount() and p.is_dir() and not p.is_symlink()]
            if len(disks) != 1:
                return None
            archive = disks[0]
    archive = archive.resolve()
    if archive.parent.name.startswith("dev-disk-by-") and not archive.parent.is_mount():
        return None
    folder = archive / "Kreativstudio"
    return folder if not folder.is_symlink() and folder.is_dir() else None


def _identity(name, info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 0 < info.st_size <= MAX_BYTES):
        return None
    attrs = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return hashlib.sha256(os.fsencode(name) + repr(attrs).encode()).hexdigest()[:32]


def _sources(folder):
    # Hold the directory open: replacing it with a symlink cannot redirect a scan.
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in sorted(os.listdir(fd)):
            if (name.startswith(".") or not name.isprintable()
                    or Path(name).suffix.lower() not in {".mp4", ".mov", ".webm", ".mkv"}):
                continue
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            key = _identity(name, info)
            if key:
                yield {"id": key, "name": name, "size": info.st_size,
                       "status": "waiting" if time.time() - max(info.st_mtime, info.st_ctime) < 120 else "new",
                       "title": ""}
    finally:
        os.close(fd)


def _lock():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    guard = (ROOT / "lock").open("a")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        guard.close()
        return None
    return guard


def _save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, allow_nan=False))
    temp.replace(path)


def _load(path):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}


def listing():
    folder = inbox()
    guard = _lock()
    active = None
    if guard:
        guard.close()
    else:
        active = _load(ROOT / "active.json").get("id")
    items = list(_sources(folder)) if folder else []
    for item in items:
        item.update(_load(ROOT / (item["id"] + ".json")))
        if active == item["id"]:
            item["status"] = "running"
    return {"ready": bool(folder), "folder": FOLDER, "items": items, "busy": guard is None}


def _copy(folder, item, dest, check):
    if shutil.disk_usage(ROOT).free < item["size"] + 2 * 1024**3:
        raise OSError("space")
    name = item["name"]
    parent = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as source, dest.open("xb") as target:
            if _identity(name, os.fstat(fd)) != item["id"]:
                raise ValueError("changed")
            remaining = item["size"]
            while remaining:
                check()
                data = source.read(min(4 * 1024**2, remaining))
                if not data:
                    raise ValueError("short read")
                target.write(data)
                remaining -= len(data)
            if _identity(name, os.fstat(fd)) != item["id"]:
                raise ValueError("changed")
    finally:
        os.close(parent)
    dest.chmod(0o444)


def _render(jail, source, check):
    """Expose just one copy and system binaries to a disposable, offline user."""
    unit = "mnemo-studio-" + secrets.token_hex(8)
    props = [f"RootDirectory={jail}", "DynamicUser=yes", "PrivateNetwork=yes",
             # Debian may resolve GL, BLAS and LAPACK via alternatives.
             "BindReadOnlyPaths=/usr -/etc/fonts -/etc/ld.so.cache -/etc/alternatives",
             "MountAPIVFS=yes", "PrivateDevices=yes", "ProtectSystem=strict",
             "ReadWritePaths=+/out", "NoNewPrivileges=yes", "TasksMax=64",
             "MemoryMax=2G", "CPUQuota=200%", "RuntimeMaxSec=1000", "LimitFSIZE=80M"]
    cmd = ["systemd-run", "--wait", "--collect", "--quiet", "--unit=" + unit,
           *["--property=" + p for p in props],
           "/usr/bin/python3", "-IB", "/worker.py", "/" + source.name, "/out"]
    with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            while True:
                try:
                    code = proc.wait(timeout=2)
                    break
                except subprocess.TimeoutExpired:
                    check()
        finally:
            if proc.poll() is None:
                subprocess.run(["systemctl", "stop", unit], capture_output=True, timeout=30)
        if code:
            raise ValueError("worker")


def _validate(result):
    """Keep arbitrary strings, invalid offsets and unbounded lists out of the API."""
    if not isinstance(result, dict) or set(result) != {
            "duration", "width", "height", "audio", "frames", "pauses", "short"}:
        raise ValueError("manifest")
    duration = result["duration"]
    if (type(duration) not in (int, float) or not 0 < duration <= 7200
            or type(result["audio"]) is not bool
            or any(type(n) is not int or not 1 <= n <= 8192
                   for n in (result["width"], result["height"]))
            or result["width"] * result["height"] > 18_000_000):
        raise ValueError("metadata")

    def offset(n):
        return type(n) in (int, float) and 0 <= n <= duration + 0.001

    def interval(pair):
        return (isinstance(pair, dict) and set(pair) == {"start", "end"}
                and all(map(offset, pair.values())) and pair["start"] < pair["end"])

    frames, pauses, clip = result["frames"], result["pauses"], result["short"]
    if (not isinstance(frames, list) or len(frames) != 3 or not all(map(offset, frames))
            or not isinstance(pauses, list) or len(pauses) > 2000 or not all(map(interval, pauses))
            or not interval(clip) or clip["end"] - clip["start"] > 30.001):
        raise ValueError("timeline")


def _produce(item, title, check):
    key = item["id"]
    folder = inbox()
    if not folder:
        raise ValueError("offline")
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        # The outer 0700 directory is never exposed to the worker or other users.
        jail = Path(temp) / "root"
        jail.mkdir()
        jail.chmod(0o755)
        for name in ("usr", "etc", "tmp", "dev", "proc", "out"):
            (jail / name).mkdir()
        for name in ("bin", "lib", "lib64"):
            (jail / name).symlink_to("usr/" + name)
        out = jail / "out"
        out.chmod(0o1777)
        worker = jail / "worker.py"
        shutil.copyfile(Path(__file__).with_name("studio_render.py"), worker)
        worker.chmod(0o444)
        _save(out / "request.json", {"title": title})
        (out / "request.json").chmod(0o444)
        source = jail / ("source" + Path(item["name"]).suffix.lower())
        _copy(folder, item, source, check)
        check()
        _render(jail, source, check)
        check()
        if folder != inbox() or not any(x["id"] == key for x in _sources(folder)):
            raise ValueError("changed")
        # Never publish a worker-controlled directory or follow worker links.
        version = secrets.token_hex(8)
        stage = Path(temp) / "checked"
        stage.mkdir()
        for name in [*OUTPUTS, "result.json"]:
            path = out / name
            info = path.lstat()
            limit = 70 if name == "short.mp4" else 4 if name.endswith(".jpg") else 1
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or not 0 < info.st_size <= limit * 1024**2):
                raise ValueError("output")
            if name in OUTPUTS:
                shutil.copyfile(path, stage / name)
        result = _load(out / "result.json")
        _validate(result)
        stage.rename(ROOT / (key + "-" + version))
        return {"version": version, "result": result, "status": "ready", "title": title}


def _run(guard, item, title, check):
    with guard:
        key = item["id"]
        path = ROOT / (key + ".json")
        old = _load(path)
        try:
            _save(ROOT / "active.json", {"id": key})
            try:
                new = _produce(item, title, check)
            except (OSError, ValueError, subprocess.SubprocessError):
                _save(path, {**old, "status": "error"})
                return False
            _save(path, new)
            if "version" in old:
                shutil.rmtree(ROOT / (key + "-" + old["version"]), ignore_errors=True)
            return True
        finally:
            (ROOT / "active.json").unlink(missing_ok=True)


def start(key, title):
    if not isinstance(title, str) or not title.isprintable() or len(title) > 72:
        raise ValueError("title")
    guard = _lock()
    if guard is None:
        return False
    try:
        (ROOT / "active.json").unlink(missing_ok=True)
        item = next((x for x in listing()["items"] if x["id"] == key), None)
        if not item or item["status"] == "waiting" or (
                item["status"] == "ready" and title.strip() == item["title"]):
            guard.close()
            return False
        threading.Thread(target=_run, args=(guard, item, title.strip(), lambda: None),
                         name="studio", daemon=True).start()
        return True
    except Exception:
        guard.close()
        raise


def night(check):
    failed = False
    for item in listing()["items"]:
        check()
        if item["status"] != "new":
            continue
        guard = _lock()
        if guard is None:
            return False
        with guard:
            if not _load(ROOT / (item["id"] + ".json")):
                failed |= not _run(guard, item, "", check)
    return not failed


def download(key, version, name):
    if name not in OUTPUTS or not re.fullmatch("[0-9a-f]{32}", key) or not re.fullmatch("[0-9a-f]{16}", version):
        raise FileNotFoundError
    folder = inbox()
    if (not folder or _load(ROOT / (key + ".json")).get("version") != version
            or not any(x["id"] == key for x in _sources(folder))):
        raise FileNotFoundError
    return (ROOT / (key + "-" + version) / name).open("rb")
