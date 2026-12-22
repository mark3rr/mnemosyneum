"""ADR-0201/ADR-0205. Convert a bounded STL in an offline, disposable PrusaSlicer unit.

What this module is
-------------------
A security-hardened wrapper around PrusaSlicer's CLI. One STL in, one G-code out,
in a throw-away systemd unit with no network, a private root and tight resource
limits (see _run). Nothing the caller sends ever reaches the command line as a
free string: every print setting is validated to a number or a fixed choice and
only then formatted into a flag. That property is the whole point of the module
and must survive every change here.

What ADR-0205 added
-------------------
Freely configurable print profiles instead of two fixed bed sizes:
  * printers      -- bed size + nozzle (was the only "profile")
  * materials     -- PLA/PETG/ABS/TPU with safe default temperatures
  * a full set of bounded settings: layer height (range), perimeters, solid
    top/bottom layers, infill density + pattern, print speed, brim width,
    and SUPPORTS as angle/density/pattern/buildplate-only -- not just on/off.
  * built-in presets (quality x material) the UI offers as starting points.
  * user profiles saved centrally (config/mnemo/slicer-profile.json), and an
    import that maps a Cura profile's keys onto this bounded schema.

Sections (in reading order)
  1. Engine, printers, materials, choices  -- the fixed, safe vocabulary
  2. Presets                               -- built-in starting points
  3. Settings validation                   -- the security boundary
  4. STL parsing / bounds / preparation    -- unchanged from ADR-0201
  5. Slicing (the hardened worker unit)     -- builds the CLI from settings
  6. Profile store + Cura import           -- central, validated profiles
"""
from __future__ import annotations

import json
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
import zipfile
import io

from sprache import t


# =============================================================================
# 1. Engine, printers, materials, choices -- the fixed, safe vocabulary
# =============================================================================
_ENGINE = Path("/usr/bin/prusa-slicer")

# Printers: bed width x depth x height (mm) and nozzle diameter. "profile" is kept
# as the JSON key for backward compatibility with older clients/tests.
_PRINTERS = {
    "marlin-220":   {"bed": (220, 220, 250), "nozzle": 0.4, "label": "Marlin · 220 × 220 × 250 mm · 0,4 mm"},
    "marlin-180":   {"bed": (180, 180, 180), "nozzle": 0.4, "label": "Marlin · 180 × 180 × 180 mm · 0,4 mm"},
    # The owner's printer (ADR-0205): Anet ET5 X, 300 x 300 x 400 mm bed; both the
    # stock 0.4 mm and the 0.8 mm nozzle the owner actually runs.
    "anet-et5x":    {"bed": (300, 300, 400), "nozzle": 0.4, "label": "Anet ET5 X · 300 × 300 × 400 mm · 0,4 mm"},
    "anet-et5x-08": {"bed": (300, 300, 400), "nozzle": 0.8, "label": "Anet ET5 X · 300 × 300 × 400 mm · 0,8 mm"},
}

# Materials: safe default temperatures and fan. Printing hotter/cooler is allowed
# only within the bounds in _settings (nozzle_temp/bed_temp), never unbounded.
_MATERIALS = {
    "pla":  {"label": "PLA",  "nozzle": 205, "bed": 60,  "fan": 100},
    "petg": {"label": "PETG", "nozzle": 235, "bed": 80,  "fan": 50},
    "abs":  {"label": "ABS",  "nozzle": 245, "bed": 100, "fan": 0},
    "tpu":  {"label": "TPU",  "nozzle": 225, "bed": 50,  "fan": 60},
}

# PrusaSlicer fill and support patterns we allow (exact CLI tokens).
_FILL_PATTERNS = ("rectilinear", "grid", "gyroid", "honeycomb", "triangles", "cubic", "stars")
_SUPPORT_PATTERNS = ("rectilinear", "honeycomb")

# Bounds for the numeric settings (min, max). Centralised so the UI, the
# validator and the docs cannot drift apart.
_BOUNDS = {
    "layer":           (0.06, 0.60),   # per-nozzle cap (0.75 x diameter) enforced in _settings
    "infill":          (0, 100),
    "perimeters":      (1, 6),
    "top_bottom":      (0, 8),
    "scale":           (0.1, 3.0),
    "brim":            (0, 10),         # mm; 0 = off
    "speed":           (10, 150),       # mm/s (perimeter speed; others derived)
    "support_angle":   (0, 90),         # overhang threshold in degrees
    "support_density": (0, 100),        # %
    "nozzle_temp":     (150, 300),      # optional override
    "bed_temp":        (0, 120),        # optional override
}

# Defaults applied for every setting the caller leaves out, so a minimal request
# still slices and the header stays small. Material/printer have no default --
# they must be chosen (or validated against the fixed set).
_DEFAULTS = {
    "layer": 0.2, "infill": 15, "pattern": "grid", "perimeters": 2, "top_bottom": 3,
    "scale": 1.0, "brim": 0, "speed": 50, "supports": False, "support_angle": 55,
    "support_density": 15, "support_pattern": "rectilinear", "support_buildplate_only": False,
}

_MAX_OUTPUT = 32 * 1024**2
_BUSY = threading.Lock()
_TRIANGLE = struct.Struct("<12fH")

# Profile store (ADR-0205): central so phone, tablet and desktop share profiles.
_PROFILE_FILE = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "slicer-profile.json"
_MAX_PROFILES = 24
_profile_lock = threading.Lock()


class SliceError(ValueError):
    """Only localized, user-safe errors cross the HTTP boundary."""
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


# =============================================================================
# 2. Presets -- built-in starting points (quality x material)
# =============================================================================
def _preset(label, material, layer, infill, perimeters, speed, **extra):
    """A full, valid settings dict the UI can load into the form unchanged."""
    s = dict(_DEFAULTS)
    s.update(printer="marlin-220", material=material, layer=layer, infill=infill,
             perimeters=perimeters, speed=speed)
    s.update(extra)
    return {"id": re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-"), "label": label, "settings": s}


def _builtin_presets():
    return [
        _preset("PLA · Entwurf (schnell)", "pla", 0.28, 10, 2, 70, top_bottom=3),
        _preset("PLA · Standard",          "pla", 0.20, 15, 3, 55),
        _preset("PLA · Fein",              "pla", 0.12, 20, 3, 45, top_bottom=4),
        _preset("PETG · Standard",         "petg", 0.20, 20, 3, 45),
        _preset("ABS · Standard",          "abs", 0.20, 25, 3, 50, brim=5),
        _preset("TPU · Flexibel (langsam)", "tpu", 0.20, 15, 2, 25),
        _preset("Stützen · Überhänge",     "pla", 0.20, 15, 3, 50,
                supports=True, support_angle=50, support_density=18),
    ]


# =============================================================================
# 3. Settings validation -- the security boundary
# =============================================================================
def _num(options, key, as_int=False):
    """A numeric setting within its bound, or its default. Rejects bool/NaN."""
    lo, hi = _BOUNDS[key]
    value = options.get(key, _DEFAULTS.get(key))
    if value is None:
        raise SliceError(t("Ungültige Druckoptionen.", "Invalid print settings."))
    if type(value) is bool or type(value) not in (int, float):
        raise SliceError(t("Ungültige Druckoptionen.", "Invalid print settings."))
    if not math.isfinite(value) or not lo <= value <= hi:
        raise SliceError(t("Ein Wert liegt außerhalb des erlaubten Bereichs.",
                           "A value is outside the allowed range."))
    return int(value) if as_int else float(value)


def _settings(options):
    """Validate an untrusted options dict into a fully-known settings dict.

    Unknown keys are rejected outright; every known key is coerced to a number
    or a fixed choice within bounds. Nothing here may ever return a free string
    that later reaches the command line.
    """
    allowed = {"printer", "profile", "material", "layer", "infill", "pattern",
               "perimeters", "top_bottom", "scale", "brim", "speed", "supports",
               "support_angle", "support_density", "support_pattern",
               "support_buildplate_only", "nozzle_temp", "bed_temp"}
    if not isinstance(options, dict) or set(options) - allowed:
        raise SliceError(t("Ungültiges Druckprofil oder ungültige Werte.",
                           "Invalid print profile or settings."))

    # Printer: accept the historical key "profile" as an alias for "printer".
    printer = options.get("printer", options.get("profile"))
    if not isinstance(printer, str) or printer not in _PRINTERS:
        raise SliceError(t("Unbekannter Drucker.", "Unknown printer."))
    material = options.get("material", "pla")
    if not isinstance(material, str) or material not in _MATERIALS:
        raise SliceError(t("Unbekanntes Material.", "Unknown material."))
    pattern = options.get("pattern", _DEFAULTS["pattern"])
    if pattern not in _FILL_PATTERNS:
        raise SliceError(t("Unbekanntes Füllmuster.", "Unknown infill pattern."))
    sup_pattern = options.get("support_pattern", _DEFAULTS["support_pattern"])
    if sup_pattern not in _SUPPORT_PATTERNS:
        raise SliceError(t("Unbekanntes Stützmuster.", "Unknown support pattern."))
    for flag in ("supports", "support_buildplate_only"):
        if type(options.get(flag, False)) is not bool:
            raise SliceError(t("Ungültige Druckoptionen.", "Invalid print settings."))

    settings = {
        "printer": printer,
        "material": material,
        "layer": _num(options, "layer"),
        "infill": _num(options, "infill", as_int=True),
        "pattern": pattern,
        "perimeters": _num(options, "perimeters", as_int=True),
        "top_bottom": _num(options, "top_bottom", as_int=True),
        "scale": _num(options, "scale"),
        "brim": _num(options, "brim", as_int=True),
        "speed": _num(options, "speed", as_int=True),
        "supports": bool(options.get("supports", False)),
        "support_angle": _num(options, "support_angle", as_int=True),
        "support_density": _num(options, "support_density", as_int=True),
        "support_pattern": sup_pattern,
        "support_buildplate_only": bool(options.get("support_buildplate_only", False)),
        # Temperatures: material default unless an explicit, bounded override is given.
        "nozzle_temp": _num(options, "nozzle_temp", as_int=True) if "nozzle_temp" in options
                       else _MATERIALS[material]["nozzle"],
        "bed_temp": _num(options, "bed_temp", as_int=True) if "bed_temp" in options
                    else _MATERIALS[material]["bed"],
    }
    # Layer height must fit the nozzle (0.75 x diameter is the usual safe maximum).
    if settings["layer"] > 0.75 * _PRINTERS[printer]["nozzle"] + 1e-9:
        raise SliceError(t("Schichthöhe zu groß für die Düse.", "Layer height too large for the nozzle."))
    return settings


def catalog():
    """Everything the UI needs to render the form: capabilities + choices + profiles."""
    available = (os.access(_ENGINE, os.X_OK) and os.access("/usr/bin/systemd-run", os.X_OK)
                 and Path("/run/systemd/system").is_dir())
    return {
        "available": available,
        # "profiles" kept (old clients) = printers; new clients read "printers".
        "profiles": [{"id": key, "label": f"Marlin · {p['label']}",
                      "width": p["bed"][0], "depth": p["bed"][1], "height": p["bed"][2],
                      "nozzle": p["nozzle"]} for key, p in _PRINTERS.items()],
        "printers": [{"id": key, "label": p["label"], "width": p["bed"][0],
                      "depth": p["bed"][1], "height": p["bed"][2], "nozzle": p["nozzle"]}
                     for key, p in _PRINTERS.items()],
        "materials": [{"id": key, "label": m["label"], "nozzle_temp": m["nozzle"], "bed_temp": m["bed"]}
                      for key, m in _MATERIALS.items()],
        "fill_patterns": list(_FILL_PATTERNS),
        "support_patterns": list(_SUPPORT_PATTERNS),
        "bounds": _BOUNDS,
        "defaults": _DEFAULTS,
        "presets": _builtin_presets(),
        "profiles_saved": _load_profiles(),
    }


# =============================================================================
# 4. STL parsing / bounds / preparation -- unchanged from ADR-0201
# =============================================================================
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


# =============================================================================
# 5. Slicing -- the hardened worker unit; builds the CLI from validated settings
# =============================================================================
def _command(settings, bed, nozzle):
    """Build the PrusaSlicer flags. Every argument is a number we formatted or a
    token from a fixed set -- never a value taken verbatim from the request."""
    x, y, z = bed
    speed = settings["speed"]
    # Derived speeds stay in sensible, bounded proportions of the perimeter speed.
    infill_speed = min(150, round(speed * 1.2))
    travel_speed = min(200, round(speed * 1.6))
    outer_speed = max(10, round(speed * 0.6))
    first_layer = min(0.30, max(settings["layer"], 0.20))
    fan = _MATERIALS[settings["material"]]["fan"]
    cmd = [
        "--bed-shape", f"0x0,{x}x0,{x}x{y},0x{y}", "--max-print-height", str(z),
        "--center", f"{x//2},{y//2}", "--scale", str(settings["scale"]),
        "--gcode-flavor", "marlin",
        "--nozzle-diameter", str(nozzle), "--filament-diameter", "1.75",
        "--layer-height", str(settings["layer"]), "--first-layer-height", str(first_layer),
        "--perimeters", str(settings["perimeters"]),
        "--top-solid-layers", str(settings["top_bottom"]),
        "--bottom-solid-layers", str(settings["top_bottom"]),
        "--fill-density", f"{settings['infill']}%", "--fill-pattern", settings["pattern"],
        "--temperature", str(settings["nozzle_temp"]),
        "--first-layer-temperature", str(min(300, settings["nozzle_temp"] + 5)),
        "--bed-temperature", str(settings["bed_temp"]),
        "--first-layer-bed-temperature", str(min(120, settings["bed_temp"] + (5 if settings["bed_temp"] else 0))),
        "--perimeter-speed", str(speed), "--external-perimeter-speed", str(outer_speed),
        "--infill-speed", str(infill_speed), "--solid-infill-speed", str(infill_speed),
        "--travel-speed", str(travel_speed), "--first-layer-speed", str(max(10, round(speed * 0.5))),
        "--skirts", "0", "--brim-width", str(settings["brim"]),
        "--max-fan-speed", str(fan), "--min-fan-speed", str(fan), "--disable-fan-first-layers", "1",
    ]
    if settings["supports"]:
        # density -> line spacing (mm): denser supports print closer together.
        spacing = round(1.0 + (100 - settings["support_density"]) / 100 * 4.0, 1)
        cmd += ["--support-material",
                "--support-material-threshold", str(settings["support_angle"]),
                "--support-material-spacing", str(spacing),
                "--support-material-pattern", settings["support_pattern"]]
        if settings["support_buildplate_only"]:
            cmd.append("--support-material-buildplate-only")
    return cmd


def _run(data, settings):
    if not catalog()["available"]:
        raise SliceError(t("PrusaSlicer oder systemd ist nicht verfügbar.",
                           "PrusaSlicer or systemd is unavailable."), 503)
    bed = _PRINTERS[settings["printer"]]["bed"]
    nozzle = _PRINTERS[settings["printer"]]["nozzle"]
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
               *_command(settings, bed, nozzle), "/model.stl"]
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
        x, y, z = _PRINTERS[settings["printer"]]["bed"]
        scale = settings["scale"]
        margin = 2 + 2 * settings["brim"]
        if width * scale + margin > x or depth * scale + margin > y or height * scale > z:
            raise SliceError(t("Das Modell passt nicht in den Bauraum. Maßstab verkleinern.",
                               "Model exceeds the print volume. Reduce scale."), 422)
        return _run(data, settings)
    finally:
        _BUSY.release()


# =============================================================================
# 6. Profile store + Cura import -- central, validated profiles
# =============================================================================
def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:48] or secrets.token_hex(4)


def _load_profiles():
    """Saved user profiles, each re-validated on read so a hand-edited or stale
    file can never feed an invalid setting into the form or the slicer."""
    try:
        raw = json.loads(_PROFILE_FILE.read_text())
        items = raw.get("profile") if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return []
    out = []
    for p in items or []:
        if not isinstance(p, dict):
            continue
        try:
            settings = _settings(p.get("settings") or {})
        except SliceError:
            continue
        label = str(p.get("label") or "")[:48].strip()
        out.append({"id": _slug(p.get("id") or label), "label": label or "Profil", "settings": settings})
        if len(out) >= _MAX_PROFILES:
            break
    return out


def _store_profiles(profiles):
    _PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(_PROFILE_FILE.parent))
    with os.fdopen(fd, "w") as f:
        json.dump({"profile": profiles}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _PROFILE_FILE)
    os.chmod(_PROFILE_FILE, 0o644)


def save_profile(label, options):
    """Validate and store one profile under a label. Returns the saved profile."""
    settings = _settings(options or {})
    label = str(label or "").strip()[:48]
    if not label:
        raise SliceError(t("Name fehlt.", "Name missing."))
    with _profile_lock:
        profiles = [p for p in _load_profiles() if p["label"].lower() != label.lower()]
        if len(profiles) >= _MAX_PROFILES:
            raise SliceError(t("Zu viele gespeicherte Profile.", "Too many saved profiles."), 409)
        entry = {"id": _slug(label), "label": label, "settings": settings}
        profiles.append(entry)
        _store_profiles(profiles)
    return entry


def delete_profile(profile_id):
    pid = _slug(profile_id)
    with _profile_lock:
        profiles = [p for p in _load_profiles() if p["id"] != pid]
        _store_profiles(profiles)
    return {"profiles_saved": profiles}


# --- Cura import -------------------------------------------------------------
# A Cura profile is a small INI/CFG (often zipped as .curaprofile). We read only
# the key/value pairs we understand and clamp each onto this module's bounds, so
# an imported profile is exactly as safe as one built in the form.
_CURA_FILL = {"grid": "grid", "lines": "rectilinear", "triangles": "triangles",
              "cubic": "cubic", "gyroid": "gyroid", "concentric": "honeycomb",
              "zigzag": "rectilinear", "trihexagon": "triangles"}


def _clamp(value, key):
    lo, hi = _BOUNDS[key]
    return max(lo, min(hi, value))


def _cura_pairs(data):
    """key -> value strings from a Cura .curaprofile (zip) or raw .cfg/.ini text."""
    if not isinstance(data, (bytes, bytearray)) or not 0 < len(data) <= 512 * 1024:
        raise SliceError(t("Ungültige Cura-Datei.", "Invalid Cura file."), 422)
    text = None
    if data[:2] == b"PK":                       # a .curaprofile is a zip archive
        try:
            with zipfile.ZipFile(io.BytesIO(bytes(data))) as zf:
                name = next((n for n in zf.namelist() if not n.endswith("/")), None)
                if name and zf.getinfo(name).file_size <= 512 * 1024:
                    text = zf.read(name).decode("utf-8", "replace")
        except (zipfile.BadZipFile, OSError):
            text = None
    if text is None:
        text = bytes(data).decode("utf-8", "replace")
    pairs = {}
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.+?)\s*$", line)
        if m:
            pairs[m.group(1)] = m.group(2)
    return pairs


def import_cura(data):
    """Map a Cura profile onto this module's settings. Unknown keys are ignored."""
    pairs = _cura_pairs(data)

    def number(key, cast=float):
        try:
            return cast(float(pairs[key]))
        except (KeyError, ValueError):
            return None

    settings = dict(_DEFAULTS)
    settings.update(printer="marlin-220", material="pla")
    layer = number("layer_height")
    if layer is not None:
        settings["layer"] = round(_clamp(layer, "layer"), 2)
    infill = number("infill_sparse_density", int)
    if infill is not None:
        settings["infill"] = int(_clamp(infill, "infill"))
    walls = number("wall_line_count", int)
    if walls is not None:
        settings["perimeters"] = int(_clamp(walls, "perimeters"))
    top = number("top_layers", int)
    bottom = number("bottom_layers", int)
    if top is not None or bottom is not None:
        settings["top_bottom"] = int(_clamp(max(v for v in (top, bottom) if v is not None), "top_bottom"))
    speed = number("speed_print", int)
    if speed is not None:
        settings["speed"] = int(_clamp(speed, "speed"))
    settings["pattern"] = _CURA_FILL.get(str(pairs.get("infill_pattern", "")).lower(), settings["pattern"])
    nozzle_temp = number("material_print_temperature", int)
    if nozzle_temp is not None:
        settings["nozzle_temp"] = int(_clamp(nozzle_temp, "nozzle_temp"))
    bed_temp = number("material_bed_temperature", int)
    if bed_temp is not None:
        settings["bed_temp"] = int(_clamp(bed_temp, "bed_temp"))
    if str(pairs.get("support_enable", "")).lower() in ("true", "1", "yes"):
        settings["supports"] = True
        angle = number("support_angle", int)
        if angle is not None:
            settings["support_angle"] = int(_clamp(angle, "support_angle"))
        dens = number("support_infill_rate", int)
        if dens is not None:
            settings["support_density"] = int(_clamp(dens, "support_density"))
    if str(pairs.get("adhesion_type", "")).lower() == "brim":
        settings["brim"] = max(settings["brim"], 5)
    # Choose the material whose default nozzle temperature is closest, as a hint.
    if nozzle_temp is not None:
        settings["material"] = min(_MATERIALS, key=lambda k: abs(_MATERIALS[k]["nozzle"] - settings["nozzle_temp"]))
    return _settings(settings)        # final guarantee: a fully valid settings dict
