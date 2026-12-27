# =============================================================================
# terminal_zustand.py -- lock and last contact of the Mnemo-Terminal (ADR-0217)
# -----------------------------------------------------------------------------
# The terminal is a device that can be lost. Its keys can be read from the flash
# chip, so the lock must sit on the server: it disables the API client with scope
# "terminal" (config/mnemo/job-api-clients.json). That stops every way in at once --
# at home, port 13443 and the webspace relay, whose poller uses the same client.
#
# The last contact helps to judge whether somebody uses a lost device. Only time and
# way are kept, never a question.
#
# Used by: job_api.py (/v1/geraete/terminal), terminal_relay_poller.py
# State:   generated/terminal/kontakt.json
# =============================================================================
from __future__ import annotations

import json
import os
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CLIENTS = REPO / "config" / "mnemo" / "job-api-clients.json"
RELAIS = REPO / "config" / "mnemo" / "service-webspace.json"
KONTAKT = REPO / "generated" / "terminal" / "kontakt.json"
KONTAKT_TAKT_S = 30            # the terminal asks often; one write per half minute is enough


def _lesen(pfad: Path) -> dict:
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def client() -> tuple[str, dict] | None:
    """(id, entry) of the terminal, found by its scope and not by its free-form name."""
    for cid, c in _lesen(CLIENTS).items():
        if isinstance(c, dict) and "terminal" in (c.get("scopes") or []):
            return cid, c
    return None


def gesperrt() -> bool:
    c = client()
    return bool(c) and not c[1].get("enabled", True)


def kontakt(weg: str) -> None:
    """Remember that the terminal was here: "direkt" or "relais". Never raises."""
    alt = _lesen(KONTAKT)
    if alt.get("weg") == weg and time.time() - alt.get("zeit", 0) < KONTAKT_TAKT_S:
        return
    try:
        KONTAKT.parent.mkdir(parents=True, exist_ok=True)
        neu = KONTAKT.with_name(f"kontakt.{os.getpid()}.tmp")    # Job API and poller are two processes
        neu.write_text(json.dumps({"zeit": int(time.time()), "weg": weg}))
        os.replace(neu, KONTAKT)
    except OSError:
        pass


def zustand() -> dict:
    """What the page shows."""
    return {"eingerichtet": client() is not None, "gesperrt": gesperrt(),
            "relais": bool(_lesen(RELAIS).get("terminal_enc_key")), "kontakt": _lesen(KONTAKT) or None}
