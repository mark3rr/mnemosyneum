"""ADR-0201. Convert a bounded STL in an offline, disposable PrusaSlicer unit."""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import subprocess
import tempfile
import threading

from sprache import t


_ENGINE = Path("/usr/bin/prusa-slicer")
_PROFILES = {
    "marlin-220": (220, 220, 250),
    "marlin-180": (180, 180, 180),
}
_MAX_OUTPUT = 32 * 1024**2
_BUSY = threading.Lock()
_TRIANGLE = struct.Struct("<12fH")


class SliceError(ValueError):
    """Only localized, user-safe errors cross the HTTP boundary."""
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def catalog():
    available = (os.access(_ENGINE, os.X_OK) and os.access("/usr/bin/systemd-run", os.X_OK)
                 and Path("/run/systemd/system").is_dir())
    return {"available": available, "profiles": [
        {"id": key, "label": f"Marlin · PLA · {x} × {y} × {z} mm",
         "width": x, "depth": y, "height": z, "nozzle": 0.4}
        for key, (x, y, z) in _PROFILES.items()
    ]}


def _settings(options):
    required = {"profile", "layer", "infill", "scale", "brim", "supports"}
    if (not isinstance(options, dict) or set(options) != required
            or not isinstance(options["profile"], str) or options["profile"] not in _PROFILES
            or type(options["scale"]) not in (int, float) or not 0.1 <= options["scale"] <= 3
            or type(options["layer"]) not in (int, float) or options["layer"] not in (0.12, 0.2, 0.28)
            or type(options["infill"]) is not int or not 0 <= options["infill"] <= 100
            or any(type(options[k]) is not bool for k in ("brim", "supports"))):
        raise SliceError(t("Ungültiges Druckprofil oder ungültige Werte.", "Invalid print profile or settings."))
    return dict(options)


def _invalid():
    return SliceError(t("STL prüfen. Erwartet wird ein dreidimensionaler Körper.",
                        "Check the STL. A three-dimensional solid is required."), 422)


def _ascii_mesh(data):
    """Parse complete facets, discarding names and all free text before slicing."""
    if not data.isascii() or b"\0" in data:
        raise _invalid()
    lines = (line.strip().split() for line in data.splitlines() if line.strip())
    mesh = bytearray(84)
    try:
        if next(lines)[:1] != [b"solid"]:
            raise _invalid()
        while True:
            row = next(lines)
            if row[:1] == [b"endsolid"]:
                break
            if row[:2] != [b"facet", b"normal"] or len(row) != 5 or next(lines) != [b"outer", b"loop"]:
                raise _invalid()
            values = list(map(float, row[2:]))
            for _ in range(3):
                vertex = next(lines)
                if len(vertex) != 4 or vertex[0] != b"vertex":
                    raise _invalid()
                values.extend(map(float, vertex[1:]))
            if next(lines) != [b"endloop"] or next(lines) != [b"endfacet"]:
                raise _invalid()
            mesh.extend(_TRIANGLE.pack(*values, 0))
        if next(lines, None) is not None:
            raise _invalid()
    except (StopIteration, ValueError, OverflowError, struct.error):
        raise _invalid() from None
    struct.pack_into("<I", mesh, 80, (len(mesh) - 84) // 50)
    return bytes(mesh)


def _binary(data):
    if not isinstance(data, bytes) or not 0 < len(data) <= 16 * 1024**2:
        raise _invalid()
    # A binary STL can also start with "solid". Prefer its exact record count.
    if len(data) >= 84 and 84 + 50 * struct.unpack_from("<I", data, 80)[0] == len(data):
        return data
    if data.lstrip().startswith(b"solid"):
        return _ascii_mesh(data)
    raise _invalid()


def _bounds(data):
    mesh = _binary(data)
    low, high = [math.inf] * 3, [-math.inf] * 3
    for face in _TRIANGLE.iter_unpack(memoryview(mesh)[84:]):
        if any(not math.isfinite(x) or abs(x) > 100000 for x in face[:-1]):
            raise _invalid()
        for i in range(3):
            low[i] = min(low[i], face[i+3], face[i+6], face[i+9])
            high[i] = max(high[i], face[i+3], face[i+6], face[i+9])
    sides = tuple(b - a for a, b in zip(low, high))
    if min(sides) <= 0:
        raise _invalid()
    return sides


def _prepare_stl(data):
    """Drop the original header. Supply missing normals on the leading facets.

    Some binary meshes contain only low bytes in the first few records. A
    reader may misidentify them as text when the exporter used zero normals.
    Winding and positions stay exactly as supplied by the modeller.
    """
    mesh = bytearray(data)
    mesh[:80] = b"Mnemosyneum STL".ljust(80, b" ")
    for offset in range(84, min(len(mesh), 84 + 50 * 12), 50):
        face = _TRIANGLE.unpack_from(mesh, offset)
        if any(face[:3]):
            continue
        u = [face[i+6] - face[i+3] for i in range(3)]
        v = [face[i+9] - face[i+3] for i in range(3)]
        normal = [u[j]*v[k] - u[k]*v[j] for j, k in ((1, 2), (2, 0), (0, 1))]
        length = math.hypot(*normal)
        if length:
            struct.pack_into("<3f", mesh, offset, *(value / length for value in normal))
    return mesh


def _run(data, settings):
    if not catalog()["available"]:
        raise SliceError(t("PrusaSlicer oder systemd ist nicht verfügbar.",
                           "PrusaSlicer or systemd is unavailable."), 503)
    x, y, z = _PROFILES[settings["profile"]]
    unit = "mnemo-slicer-" + secrets.token_hex(8)
    # As in the studio renderer, the private 0700 parent protects the exchange
    # directory. Only system binaries, one model and an empty output are visible.
    with tempfile.TemporaryDirectory(prefix="mnemo-slice-") as temp:
        jail = Path(temp) / "root"
        jail.mkdir()
        jail.chmod(0o755)
        for name in ("usr", "etc", "tmp", "dev", "proc", "out"):
            (jail / name).mkdir()
        for name in ("bin", "lib", "lib64"):
            (jail / name).symlink_to("usr/" + name)
        out = jail / "out"
        out.chmod(0o1777)
        source = jail / "model.stl"
        source.write_bytes(_prepare_stl(data))
        source.chmod(0o444)
        props = [f"RootDirectory={jail}", "DynamicUser=yes", "PrivateNetwork=yes",
                 "BindReadOnlyPaths=/usr -/etc/fonts -/etc/ld.so.cache -/etc/alternatives",
                 "MountAPIVFS=yes", "PrivateDevices=yes", "ProtectSystem=strict",
                 "ReadWritePaths=+/out", "WorkingDirectory=/out", "NoNewPrivileges=yes",
                 "MemoryMax=2G", "CPUQuota=200%", "TasksMax=96", "LimitFSIZE=32M",
                 "RuntimeMaxSec=160", "TimeoutStopSec=5", "LimitCORE=0"]
        cmd = ["/usr/bin/systemd-run", "--quiet", "--wait", "--collect", "--unit=" + unit,
               *["--property=" + p for p in props], "--setenv=HOME=/out", "--setenv=LC_ALL=C",
               str(_ENGINE), "--datadir", "/out/config", "--export-gcode", "--output", "/out/result.gcode",
               "--bed-shape", f"0x0,{x}x0,{x}x{y},0x{y}", "--max-print-height", str(z),
               "--center", f"{x//2},{y//2}", "--scale", str(settings["scale"]),
               "--gcode-flavor", "marlin", "--nozzle-diameter", "0.4", "--filament-diameter", "1.75",
               "--layer-height", str(settings["layer"]), "--first-layer-height", "0.2",
               "--fill-density", str(settings["infill"]) + "%", "--fill-pattern", "rectilinear",
               "--temperature", "205", "--first-layer-temperature", "210",
               "--bed-temperature", "60", "--first-layer-bed-temperature", "60",
               "--skirts", "0", "--brim-width", "4" if settings["brim"] else "0"]
        if settings["supports"]:
            cmd.append("--support-material")
        cmd.append("/model.stl")
        try:
            result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        except subprocess.TimeoutExpired:
            subprocess.run(["/usr/bin/systemctl", "stop", unit], capture_output=True, timeout=15)
            raise SliceError(t("Zeitlimit überschritten.", "Slicing timed out."), 504) from None
        output = out / "result.gcode"
        if result.returncode or not output.exists():
            raise SliceError(t("Slicing fehlgeschlagen. Prüfe Modell und Druckprofil.",
                               "Slicing failed. Check the model and print profile."), 422)
        # Read only one regular file after the entire worker unit has stopped.
        with os.fdopen(os.open(output, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= _MAX_OUTPUT:
                raise _invalid()
            payload = stream.read(_MAX_OUTPUT + 1)
        if b"\0" in payload or b";LAYER_CHANGE" not in payload or b"G1 X" not in payload:
            raise _invalid()
        return payload


def slice_model(data, options):
    settings = _settings(options)
    if not _BUSY.acquire(blocking=False):
        raise SliceError(t("Der Slicer ist belegt. Bitte kurz warten.", "Slicer busy. Please try again."), 409)
    try:
        data = _binary(data)
        width, depth, height = _bounds(data)
        x, y, z = _PROFILES[settings["profile"]]
        scale = settings["scale"]
        margin = 10 if settings["brim"] else 2
        if width * scale + margin > x or depth * scale + margin > y or height * scale > z:
            raise SliceError(t("Das Modell passt nicht in den Bauraum. Maßstab verkleinern.",
                               "Model exceeds the print volume. Reduce scale."), 422)
        return _run(data, settings)
    finally:
        _BUSY.release()
