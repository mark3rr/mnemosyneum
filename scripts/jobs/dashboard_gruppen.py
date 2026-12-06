# =============================================================================
# Mnemosyneum -- dashboard tile groups: named, collapsible, freely chosen (ADR-0156)
# -----------------------------------------------------------------------------
# File     : scripts/jobs/dashboard_gruppen.py
# Called by: scripts/jobs/job_api.py
#              GET  /v1/dashboard/gruppen  -> groups (no key: the dashboard is a
#                                             static page without one; the file
#                                             holds only group and tile names)
#              POST /v1/dashboard/gruppen  -> save (administrators only)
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
