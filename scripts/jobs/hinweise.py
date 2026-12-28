# =============================================================================
# hinweise.py -- short notices for the Mnemo-Terminal (ADR-0207)
# -----------------------------------------------------------------------------
# What waits for the owner or needs a look: open proposals and server warnings.
# Read only. The terminal is a device that can be lost and its key may only read,
# so nothing private goes out here: a note or a message appears as its KIND only,
# without title, recipient or text (their titles are built from the content).
# Exception: timed reminders (ADR-0218) keep their text, they were set to be read here.
# Items for the list "Einkaufen" are named, the terminal shows that list anyway.
# Answering stays in the iPhone app behind Face ID (ADR-0213).
#
# Used by: job_api.py (GET /v1/terminal/hinweise); away from home through the
#          relay's "status" operation (terminal_relay_poller.py).
# =============================================================================
from __future__ import annotations

import hashlib
import threading
import time
from datetime import datetime

# The terminal can remove entries from its list (firmware 1.0.56). With only a few sent, older
# ones stayed counted but invisible. 20 full entries are about 4 KB, the relay takes 16 KB.
HOECHSTENS = 20
TEXT_MAX = 120
PLATTE_VOLL_PROZENT = 90
# A container that is only restarting is no warning (OmniVoice does so on purpose).
CONTAINER_NACH_S = 180

ARTEN = {"notiz_anlegen": "Eine Notiz wartet auf dein Ja",
         "nachricht_senden": "Eine iMessage wartet auf dein Ja"}

_seit: dict[str, float] = {}               # warning -> first seen; kept in RAM only
_lock = threading.Lock()


def _vorschlaege(werkzeuge: list[dict], erinnerungen: list[dict]) -> list[dict]:
    aus = [(v["id"], ARTEN.get(v.get("werkzeug"), "Ein Vorschlag wartet auf dein Ja"), v.get("zeit")) for v in werkzeuge]
    for v in erinnerungen:
        einkauf = str(v.get("liste", "")).strip().lower() == "einkaufen"
        aus.append((v["id"], f"Einkaufsliste: {v.get('titel', '')}" if einkauf
                    else "Eine Erinnerung wartet auf dein Ja", v.get("zeit")))
    return [{"id": i, "art": "vorschlag", "text": text[:TEXT_MAX], "zeit": int(zeit or 0)} for i, text, zeit in aus]


def _warnungen(stand: dict, backups: dict, jetzt: float) -> list[dict]:
    """Current faults as (key, text, wait, since)."""
    funde = []
    for c in (stand.get("containers") or {}).get("items") or []:
        if not c.get("healthy"):
            funde.append((f"container:{c.get('name')}", f"Dienst gestört: {c.get('name')}", CONTAINER_NACH_S, None))
    for p in stand.get("disks") or []:
        if (p.get("pct") or 0) >= PLATTE_VOLL_PROZENT:
            funde.append((f"platte:{p.get('name')}", f"Festplatte {p.get('name')} zu {p['pct']:.0f} % voll", 0, None))
    if (stand.get("icloud") or {}).get("needs_auth"):
        funde.append(("icloud", "iCloud braucht eine neue Anmeldung", 0, None))
    for kennung, lauf in (backups or {}).items():
        if isinstance(lauf, dict) and lauf.get("status") == "failed":
            try:
                seit = datetime.fromisoformat(str(lauf.get("finished"))).timestamp()
            except ValueError:
                seit = None
            funde.append((f"backup:{kennung}@{lauf.get('finished')}", "Ein Backup ist fehlgeschlagen", 0, seit))
    with _lock:
        for weg in set(_seit) - {f[0] for f in funde}:
            del _seit[weg]
        return [{"id": hashlib.sha256(k.encode()).hexdigest()[:12], "art": "warnung", "text": text[:TEXT_MAX],
                 "zeit": int(seit or _seit[k])}
                for k, text, warten, seit in funde if jetzt - _seit.setdefault(k, jetzt) >= warten]


def sammeln(werkzeuge: list[dict], erinnerungen: list[dict], stand: dict, backups: dict,
            jetzt: float | None = None, mitteilungen: tuple | list = ()) -> dict:
    """{"anzahl", "neueste", "eintraege"}: newest first, at most HOECHSTENS entries.
    ``mitteilungen``: other services the owner sends here (mitteilungen.terminal_eintraege,
    zeit_erinnerungen.fuer_terminal).
    What the owner switched off for the terminal is passed in empty (job_api.py)."""
    alle = [*_vorschlaege(werkzeuge, erinnerungen), *mitteilungen] + _warnungen(stand, backups, jetzt or time.time())
    alle.sort(key=lambda e: e["zeit"], reverse=True)
    return {"anzahl": len(alle), "neueste": alle[0]["id"] if alle else None, "eintraege": alle[:HOECHSTENS]}
