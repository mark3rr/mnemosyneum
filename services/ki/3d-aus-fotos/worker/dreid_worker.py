#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D from photos: worker process in the container (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/dreid_worker.py
# Called  : as CMD of the containers mnemo-3d-schnell / mnemo-3d-genau
#           (compose/ki/3d-aus-fotos.yml); environment DREID_MODUS=schnell|genau
# Requires: schnell.py or genau.py (same directory), Pillow
#
# Purpose: processes the jobs from the isolated workspace
# (/arbeit = /var/lib/mnemo-3d/auftraege on the server). The Job API creates
# a job (auftrag.json, fotos/, status.json = "wartend"); this
# process picks it up, computes, stores ergebnis/modell.glb and modell.obj.zip
# and DELETES THE PHOTOS right afterwards -- whether successful or not.
#
# Why a file queue instead of an HTTP server: this way the container
# needs no network at all (network_mode: none). Uploaded
# photos are third-party data (AGENTS.md "isolate third-party data strictly") -- without
# network none of it can leave the container, and there is no
# additional open port. The HTTP interface stays the Job API with
# its key.
#
# One job at a time per method: memory (GPU/RAM) is scarce, and this way
# CPU and GPU stay predictable for the rest of the system.
# =============================================================================
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

# --- Settings (from the environment, values in compose/ki/3d-aus-fotos.yml) --
MODUS = os.environ.get("DREID_MODUS", "")
ARBEIT = Path(os.environ.get("DREID_ARBEIT", "/arbeit"))
FRIST_TAGE = float(os.environ.get("DREID_FRIST_TAGE", "7"))
TAKT_S = 3                       # how often to look for new jobs
ID_ZEICHEN = set("0123456789abcdef")


class Abgebrochen(Exception):
    """Der Nutzer hat den laufenden Auftrag abgebrochen (Datei "abbrechen")."""


# --- Small helpers -----------------------------------------------------------
def jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_schreiben(pfad: Path, daten: dict) -> None:
    """Write atomically (tmp + rename): the Job API reads status.json
    at any time and must never see half a file."""
    tmp = pfad.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1))
    os.replace(tmp, pfad)


def json_lesen(pfad: Path) -> dict:
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return {}


def log(text: str) -> None:
    # Only short IDs and steps go into the log, never image content or users'
    # file names (third-party data rule: no logs with content)
    print(f"{jetzt()} [3d-{MODUS}] {text}", flush=True)


class Auftrag:
    """Ein Auftragsordner mit Status-Datei und Fortschrittsmeldungen."""

    def __init__(self, ordner: Path):
        self.ordner = ordner
        self.id = ordner.name
        self.daten = json_lesen(ordner / "auftrag.json")
        self.status = json_lesen(ordner / "status.json")

    def melden(self, status: str | None = None, *, schritt: str | None = None,
               fortschritt: float | None = None, **mehr) -> None:
        """Status fortschreiben (Fortschritt 0..100, Schritt = Klartext)."""
        if status:
            self.status["status"] = status
        if schritt is not None:
            self.status["schritt"] = schritt
        if fortschritt is not None:
            self.status["fortschritt"] = round(max(0.0, min(100.0, fortschritt)), 1)
        self.status.update(mehr)
        self.status["aktualisiert"] = jetzt()
        json_schreiben(self.ordner / "status.json", self.status)

    def pruefe_abbruch(self) -> None:
        if (self.ordner / "abbrechen").exists():
            raise Abgebrochen()

    def fotos_loeschen(self) -> None:
        """Rohdaten (Fotos + Zwischenstände) sofort entfernen."""
        for unter in ("fotos", "arbeit"):
            shutil.rmtree(self.ordner / unter, ignore_errors=True)


# --- Cleanup: retention and aborts -------------------------------------------
def aufraeumen() -> None:
    """Delete aborted jobs immediately and all jobs after the retention
    period. Works even when the Job API isn't running."""
    grenze = time.time() - FRIST_TAGE * 86400
    for ordner in ARBEIT.iterdir() if ARBEIT.is_dir() else []:
        if not ordner.is_dir() or not set(ordner.name) <= ID_ZEICHEN:
            continue
        daten = json_lesen(ordner / "auftrag.json")
        if daten.get("modus") != MODUS:
            continue                       # the other method cleans up itself
        status = json_lesen(ordner / "status.json").get("status")
        try:
            alt = ordner.stat().st_mtime < grenze
        except OSError:
            continue
        if alt or ((ordner / "abbrechen").exists() and status != "laeuft"):
            shutil.rmtree(ordner, ignore_errors=True)
            log(f"{ordner.name[:8]} gelöscht ({'Frist' if alt else 'abgebrochen'})")


def verwaiste_auftraege() -> None:
    """After a restart: cleanly finish jobs that were running during the crash as
    errors and delete their photos (leave no raw data behind)."""
    for ordner in ARBEIT.iterdir() if ARBEIT.is_dir() else []:
        if (ordner / "auftrag.json").exists():
            a = Auftrag(ordner)
            if a.daten.get("modus") == MODUS and a.status.get("status") == "laeuft":
                a.fotos_loeschen()
                a.melden("fehler", schritt="abgebrochen", meldung="Der Dienst wurde während der Berechnung neu gestartet.")


def naechster_auftrag() -> Auftrag | None:
    """Ältesten wartenden Auftrag dieses Verfahrens wählen."""
    kandidaten = []
    for ordner in ARBEIT.iterdir() if ARBEIT.is_dir() else []:
        if not ordner.is_dir() or not set(ordner.name) <= ID_ZEICHEN:
            continue
        a = Auftrag(ordner)
        if a.daten.get("modus") == MODUS and a.status.get("status") == "wartend":
            kandidaten.append((a.status.get("gestartet", ""), a))
    return min(kandidaten, key=lambda k: k[0])[1] if kandidaten else None


# --- Processing a job --------------------------------------------------------
def bearbeiten(a: Auftrag, verfahren) -> None:
    beginn = time.time()
    a.melden("laeuft", schritt="Fotos prüfen", fortschritt=1, begonnen=jetzt())
    log(f"{a.id[:8]} beginnt")
    try:
        fotos = sorted(p for p in (a.ordner / "fotos").iterdir() if p.is_file())
        arbeit = a.ordner / "arbeit"
        ergebnis = a.ordner / "ergebnis"
        arbeit.mkdir(exist_ok=True)
        ergebnis.mkdir(exist_ok=True)
        info = verfahren.laufen(fotos, arbeit, ergebnis, a)
        a.melden("fertig", schritt="fertig", fortschritt=100, fertig=jetzt(),
                 dauer_s=round(time.time() - beginn, 1), **(info or {}))
        log(f"{a.id[:8]} fertig nach {time.time() - beginn:.0f} s")
    except Abgebrochen:
        a.melden("abgebrochen", schritt="abgebrochen", meldung="vom Nutzer abgebrochen")
        log(f"{a.id[:8]} abgebrochen")
    except Exception as exc:  # noqa: BLE001 -- every error should reach the user
        meldung = getattr(exc, "nutzer_meldung", None) or f"Berechnung fehlgeschlagen: {exc}"
        a.melden("fehler", schritt="fehler", meldung=str(meldung)[:400])
        log(f"{a.id[:8]} Fehler: {type(exc).__name__}")
        traceback.print_exc(limit=3)
    finally:
        # Raw data gone -- regardless of the outcome (ADR-0119, data minimization)
        a.fotos_loeschen()


# --- Main loop ---------------------------------------------------------------
def main() -> int:
    if MODUS not in ("schnell", "genau"):
        print("DREID_MODUS muss 'schnell' oder 'genau' sein", file=sys.stderr)
        return 2
    # Low priority: chat, voice and media come first (ADR-0119)
    try:
        os.nice(int(os.environ.get("DREID_NICE", "15")))
    except OSError:
        pass
    if MODUS == "schnell":
        import schnell as verfahren
    else:
        import genau as verfahren
    log(f"bereit (Frist {FRIST_TAGE:g} Tage)")
    verwaiste_auftraege()
    letzte_pflege = 0.0
    while True:
        # Heartbeat for the Job API/page ("Dienst läuft") and method info
        json_schreiben(ARBEIT / f".dienst-{MODUS}.json",
                       {"zeit": jetzt(), "modus": MODUS, **verfahren.dienst_info()})
        if time.time() - letzte_pflege > 300:
            aufraeumen()
            letzte_pflege = time.time()
        a = naechster_auftrag()
        if a:
            bearbeiten(a, verfahren)
            continue
        time.sleep(TAKT_S)


if __name__ == "__main__":
    sys.exit(main())
