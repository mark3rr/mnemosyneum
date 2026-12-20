"""Local video inbox, private render cache and shared night/manual lock (ADR-0183)."""
from __future__ import annotations

from contextlib import contextmanager
import errno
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
import unicodedata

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
    received = _load(ROOT / "received.json")
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in sorted(os.listdir(fd)):
            if (name.startswith(".") or not name.isprintable()
                    or Path(name).suffix.lower() not in UPLOAD_SUFFIXES):
                continue
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            key = _identity(name, info)
            if key:
                settling = key not in received and time.time() - max(info.st_mtime, info.st_ctime) < 120
                yield {"id": key, "name": name, "size": info.st_size,
                       "status": "waiting" if settling else "new",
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


# --- Orphaned drafts: retention with preview and explicit deletion (ADR-0183) -----
# A draft becomes orphaned when its source leaves the inbox (deleted or replaced):
# the metadata and the version directory stay in the private cache but can never be
# downloaded again (download() requires the current source). The owner should be
# able to see what is left and delete it on purpose. We only ever report orphans
# while the inbox is readable -- a momentary outage must never look like an orphan --
# and never the draft of the currently running render.


def _dir_bytes(path):
    total = 0
    try:
        for child in path.iterdir():
            if child.is_file() and not child.is_symlink():
                total += child.lstat().st_size
    except OSError:
        pass
    return total


def _active_id():
    """The id of the running render, or None when the lock is free. Reading the
    marker only matters while someone holds the lock (a stale marker is ignored)."""
    guard = _lock()
    if guard:
        guard.close()
        return None
    return _load(ROOT / "active.json").get("id")


def orphans():
    folder = inbox()
    if not folder:
        # Cannot tell without the inbox; never offer to delete on a blind guess.
        return {"ready": False, "items": []}
    sources = {x["id"] for x in _sources(folder)}
    active = _active_id()
    seen = {}
    for meta in sorted(ROOT.glob("*.json")):
        key = meta.stem
        if not re.fullmatch("[0-9a-f]{32}", key) or key in sources or key == active:
            continue
        state = _load(meta)
        version = state.get("version")
        has_dir = isinstance(version, str) and bool(re.fullmatch("[0-9a-f]{16}", version))
        result = state.get("result") if isinstance(state.get("result"), dict) else {}
        seen[key] = {"id": key, "version": version if has_dir else None,
                     "title": state.get("title", "") if isinstance(state.get("title"), str) else "",
                     "status": state.get("status"),
                     "duration": result.get("duration"),
                     "size": _dir_bytes(ROOT / (key + "-" + version)) if has_dir else 0}
    # Version directories left behind without any metadata (e.g. a half-done cleanup).
    for directory in sorted(ROOT.glob("*-*")):
        match = re.fullmatch("([0-9a-f]{32})-([0-9a-f]{16})", directory.name)
        if not match or not directory.is_dir() or directory.is_symlink():
            continue
        key = match.group(1)
        if key in sources or key == active or key in seen:
            continue
        seen[key] = {"id": key, "version": match.group(2), "title": "", "status": "stray",
                     "duration": None, "size": _dir_bytes(directory)}
    return {"ready": True, "items": list(seen.values())}


def orphan_preview(key, version, name):
    """A draft file of an orphan, for the preview before deletion. Only for keys
    whose source is really gone -- a current source still uses download()."""
    if name not in OUTPUTS or not re.fullmatch("[0-9a-f]{32}", key) or not re.fullmatch("[0-9a-f]{16}", version):
        raise FileNotFoundError
    folder = inbox()
    if not folder or any(x["id"] == key for x in _sources(folder)):
        raise FileNotFoundError
    return (ROOT / (key + "-" + version) / name).open("rb")


def forget(key):
    """Serialize deletion with renders and recheck the inbox under the lock."""
    guard = _lock()
    if guard is None:
        raise ValueError("busy")
    with guard:
        return _forget_locked(key)


def _forget_locked(key):
    """Delete an orphaned draft on the owner's explicit request: every version
    directory of the key plus its metadata. Refuses while the source is back in the
    inbox, while the inbox is unreadable, or while this key is being rendered."""
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("key")
    folder = inbox()
    if not folder:
        raise ValueError("offline")
    if any(x["id"] == key for x in _sources(folder)):
        raise ValueError("present")
    if inbox() != folder:
        raise ValueError("offline")
    removed = 0
    for directory in ROOT.glob(key + "-*"):
        if directory.is_dir() and not directory.is_symlink() and re.fullmatch(key + "-[0-9a-f]{16}", directory.name):
            shutil.rmtree(directory)
            removed += 1
    (ROOT / (key + ".json")).unlink(missing_ok=True)
    return {"removed": removed}


# --- Direct upload from the dashboard, iOS and Mac (ADR-0184) -----------------
# The owner may add one video at a time. Full validation and all decoding
# stay inside the render sandbox. No client-supplied path is ever opened.
UPLOAD_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}
UPLOAD_MAX = 6 * 1024**3
CHUNK = 1024**2
RESERVE = 2 * 1024**3


def _safe_name(name):
    name = unicodedata.normalize("NFC", os.path.basename(str(name or "").strip()))
    if (not name or name.startswith(".") or len(name) > 120 or len(os.fsencode(name)) > 255
            or not name.isprintable() or any(c in name for c in "/\\:")
            or Path(name).suffix.lower() not in UPLOAD_SUFFIXES):
        return None
    return name


def _check_header(name, head):
    # Only a container sanity check. No probing or decoding in the API.
    if len(head) < 12:
        raise ValueError("format")
    if Path(name).suffix.lower() in {".mkv", ".webm"}:
        if head[:4] != b"\x1aE\xdf\xa3":
            raise ValueError("format")
    elif (head[4:8] not in {b"ftyp", b"wide", b"moov", b"mdat", b"free", b"skip"}
          or head[4:8] == b"ftyp" and head[8:12] in
          {b"avif", b"heic", b"heix", b"mif1", b"M4A ", b"M4B "}):
        raise ValueError("format")


@contextmanager
def _staging(parent):
    """Prefer a nameless inode. On other volumes use a private hidden part."""
    tmp = None
    fd = None
    if hasattr(os, "O_TMPFILE"):
        try:
            fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=parent)
        except OSError as exc:
            if exc.errno not in (errno.EOPNOTSUPP, errno.EINVAL, errno.EISDIR):
                raise
    if fd is None:
        tmp = ".studio-" + secrets.token_hex(16) + ".part"
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600, dir_fd=parent)
    with os.fdopen(fd, "wb") as file:
        try:
            yield file, tmp
        finally:
            if tmp:
                try:
                    if os.path.samestat(os.fstat(fd), os.stat(tmp, dir_fd=parent, follow_symlinks=False)):
                        os.unlink(tmp, dir_fd=parent)
                except FileNotFoundError:
                    pass


def _publish(parent, fd, tmp, name):
    """Link a complete file without replacing an existing file or symlink."""
    source = tmp or f"/proc/self/fd/{fd}"
    stem, suffix = os.path.splitext(name)
    for i in range(1, 1001):
        ending = (f" ({i})" if i > 1 else "") + suffix
        candidate = stem.encode()[:255 - len(ending.encode())].decode(errors="ignore") + ending
        try:
            os.link(source, candidate, src_dir_fd=parent, dst_dir_fd=parent,
                    follow_symlinks=tmp is None)
        except FileExistsError:
            continue
        return candidate
    raise ValueError("busy")


def _store(parent, name, size, reader):
    owner = os.fstat(parent)
    if stat.S_IMODE(owner.st_mode) & 0o077:
        raise ValueError("offline")
    try:
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise ValueError("busy") from None
    space = os.fstatvfs(parent)
    if space.f_bavail * space.f_frsize < size + RESERVE:
        raise ValueError("space")
    with _staging(parent) as (file, tmp):
        fd = file.fileno()
        remaining = size
        head = bytearray()
        while remaining:
            block = reader(min(CHUNK, remaining))
            if not block:
                raise ValueError("short")
            if len(head) < 12:
                head.extend(block[:12 - len(head)])
                if len(head) >= 12:
                    _check_header(name, bytes(head))
            file.write(block)
            remaining -= len(block)
        if len(head) < 12:
            raise ValueError("format")
        file.flush()
        if os.geteuid() == 0:
            os.fchown(fd, owner.st_uid, owner.st_gid)
        os.fchmod(fd, 0o600)
        os.fsync(fd)
        current = inbox()
        if not current or not os.path.samestat(current.lstat(), owner):
            raise ValueError("busy")
        dest = _publish(parent, fd, tmp, name)
        uploaded = os.fstat(fd)
    # The named fallback has dropped its temporary link. Only this inode is
    # eligible to skip the two-minute settling period for manual copies.
    info = os.stat(dest, dir_fd=parent, follow_symlinks=False)
    key = _identity(dest, info)
    if not key or not os.path.samestat(uploaded, info) or info.st_size != size:
        raise ValueError("busy")
    try:
        # Remember only completed identities during the settling window.
        # This is not a render manifest and cannot create an orphaned draft.
        marker = ROOT / "received.json"
        now = time.time()
        recent = {k: v for k, v in _load(marker).items() if v > now - 120}
        _save(marker, {**recent, key: now})
    except OSError:
        # The video is already safely present. Ordinary inbox settling applies.
        pass
    return {"id": key, "name": dest}


def receive(name, reader, length):
    """Stream one declared-length body into the owner's private video inbox."""
    if type(length) is not int or not 0 < length <= UPLOAD_MAX:
        raise ValueError("size")
    safe = _safe_name(name)
    if not safe:
        raise ValueError("name")
    folder = inbox()
    if not folder:
        raise ValueError("offline")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    parent = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return _store(parent, safe, length, reader)
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.EDQUOT):
            raise ValueError("space") from None
        raise
    finally:
        os.close(parent)
