# =============================================================================
# Mnemosyneum -- dashboard tile groups: named, collapsible, freely chosen (ADR-0156)
# -----------------------------------------------------------------------------
# File     : scripts/jobs/dashboard_gruppen.py
# Called by: scripts/jobs/job_api.py
#              GET  /v1/dashboard/gruppen  -> groups (no key: the dashboard is a
#                                             static page without one; the file
#                                             holds only group and tile names)
#              POST /v1/dashboard/gruppen  -> save (administrators only)
#              GET  /v1/dashboard/kacheln  -> tiles already sorted into the groups
#                                             (no key; for native apps, ADR-0163)
# Used by  : services/system/mnemo-tools/dashboard/dashboard-gruppen.js
#
# Stored centrally in config/mnemo/dashboard-gruppen.json, so phone, tablet and
# PC show the same groups. Tiles are referenced by their German name (the
# stable key the icons use as well). Tiles in no group appear under "Weitere";
# without a file the dashboard stays a flat grid as before. Which group is
# open or closed is remembered per device (browser), not here.
# =============================================================================
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from sprache import t  # ADR-0149

DATEI = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "dashboard-gruppen.json"
MAX_GRUPPEN = 30
MAX_NAME = 40           # group name
MAX_KACHELNAME = 80     # tile names are short; anything longer is not a tile
MAX_KACHELN = 300


class GruppenFehler(ValueError):
    pass


def laden() -> dict:
    try:
        daten = json.loads(DATEI.read_text())
    except (OSError, json.JSONDecodeError):
        return {"gruppen": []}
    return {"gruppen": daten.get("gruppen") or []}


def _sauber(text, laenge: int) -> str:
    return " ".join(str(text or "").split())[:laenge]


def speichern(eingabe: dict) -> dict:
    """Check and store; returns what was stored."""
    gruppen = eingabe.get("gruppen")
    if not isinstance(gruppen, list) or len(gruppen) > MAX_GRUPPEN:
        raise GruppenFehler(t(f"Höchstens {MAX_GRUPPEN} Gruppen.", f"At most {MAX_GRUPPEN} groups."))
    gesehen: set[str] = set()     # a tile belongs to at most one group
    ergebnis = []
    for g in gruppen:
        if not isinstance(g, dict):
            raise GruppenFehler(t("Ungültige Gruppe.", "Invalid group."))
        name = _sauber(g.get("name"), MAX_NAME)
        if not name:
            raise GruppenFehler(t("Jede Gruppe braucht einen Namen.", "Every group needs a name."))
        kacheln = []
        for k in (g.get("kacheln") or [])[:MAX_KACHELN]:
            k = _sauber(k, MAX_KACHELNAME)
            if k and k not in gesehen:
                gesehen.add(k)
                kacheln.append(k)
        ergebnis.append({"name": name, "offen": bool(g.get("offen", True)), "kacheln": kacheln})
    daten = {"gruppen": ergebnis}
    DATEI.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n")
    os.chmod(tmp, 0o644)
    tmp.replace(DATEI)
    return daten


# --- Tiles sorted into groups, for native apps (ADR-0163) ------------------------
# The tiles are defined as JavaScript (dashboard-config.js + the installation's
# dashboard-custom.js). Instead of re-implementing a JS parser, node evaluates
# both files in an empty sandbox (vm, no require/process) and prints the list --
# exactly what the dashboard itself sees. Cached until one of the files changes.
DASHBOARD = Path(__file__).resolve().parents[2] / "services" / "system" / "mnemo-tools" / "dashboard"
_KONFIG = [DASHBOARD / "dashboard-config.js", DASHBOARD / "dashboard-custom.js"]
_NODE = r"""
const vm = require("vm"), fs = require("fs");
const sandbox = { window: {} };
for (const f of process.argv.slice(1)) { if (fs.existsSync(f)) vm.runInNewContext(fs.readFileSync(f, "utf8"), sandbox, { timeout: 1000 }); }
process.stdout.write(JSON.stringify(((sandbox.window.DASHBOARD_CONFIG || {}).services) || []));
"""
_FELDER = ("name", "name_en", "description", "description_en", "icon", "app", "url", "local", "vpn", "port")
_cache: dict = {}


def _kachel_liste() -> list[dict]:
    stand = tuple(f.stat().st_mtime if f.exists() else 0 for f in _KONFIG)
    if _cache.get("stand") != stand:
        r = subprocess.run(["node", "-e", _NODE, *map(str, _KONFIG)], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            # Not cached: a syntax error in dashboard-custom.js would otherwise leave
            # the apps without tiles until the file changes again.
            return _cache.get("liste", [])
        roh = json.loads(r.stdout or "[]")
        _cache.update(stand=stand, liste=[{k: s[k] for k in _FELDER if s.get(k)} for s in roh if s.get("name")])
    return _cache["liste"]


def kacheln() -> dict:
    """{"gruppen": [{name, offen, kacheln: [tile, ...]}], "weitere": [tile, ...]} --
    same order and "Weitere" rule as the dashboard (dashboard-gruppen.js)."""
    alle = _kachel_liste()
    nach_name = {k["name"]: k for k in alle}
    vergeben: set[str] = set()
    gruppen = []
    for g in laden()["gruppen"]:
        drin = [nach_name[n] for n in g.get("kacheln", []) if n in nach_name]
        if drin:
            vergeben.update(k["name"] for k in drin)
            gruppen.append({"name": g["name"], "offen": g.get("offen", True), "kacheln": drin})
    return {"gruppen": gruppen, "weitere": [k for k in alle if k["name"] not in vergeben]}
