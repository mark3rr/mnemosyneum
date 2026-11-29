#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D aus Fotos: Arbeitsprozess im Container (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/dreid_worker.py
# Aufruf  : als CMD der Container mnemo-3d-schnell / mnemo-3d-genau
#           (compose/ki/3d-aus-fotos.yml); Umgebung DREID_MODUS=schnell|genau
# Abhängig: schnell.py bzw. genau.py (gleiches Verzeichnis), Pillow
#
# Zweck: Arbeitet die Aufträge aus dem abgekapselten Arbeitsbereich ab
# (/arbeit = /var/lib/mnemo-3d/auftraege auf dem Server). Die Job-API legt
# einen Auftrag an (auftrag.json, fotos/, status.json = "wartend"); dieser
# Prozess holt ihn, rechnet, legt ergebnis/modell.glb und modell.obj.zip ab
# und LÖSCHT DIE FOTOS sofort danach -- egal ob erfolgreich oder nicht.
#
# Warum eine Datei-Warteschlange statt eines HTTP-Servers: Der Container
# braucht so überhaupt kein Netzwerk (network_mode: none). Hochgeladene
# Fotos sind Fremddaten (AGENTS.md "Fremde Daten strikt abkapseln") -- ohne
# Netz kann nichts davon den Container verlassen, und es gibt keinen
# zusätzlichen offenen Port. Die HTTP-Schnittstelle bleibt die Job-API mit
# ihrem Schlüssel.
#
# Ein Auftrag zur Zeit je Verfahren: Speicher (GPU/RAM) ist knapp, und so
# bleiben Prozessor und Grafikkarte für den Rest des Systems berechenbar.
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

# --- Einstellungen (aus der Umgebung, Werte in compose/ki/3d-aus-fotos.yml) --
MODUS = os.environ.get("DREID_MODUS", "")
ARBEIT = Path(os.environ.get("DREID_ARBEIT", "/arbeit"))
FRIST_TAGE = float(os.environ.get("DREID_FRIST_TAGE", "7"))
TAKT_S = 3                       # so oft nach neuen Aufträgen sehen
ID_ZEICHEN = set("0123456789abcdef")


class Abgebrochen(Exception):
    """Der Nutzer hat den laufenden Auftrag abgebrochen (Datei "abbrechen")."""


# --- Kleine Helfer -----------------------------------------------------------
def jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_schreiben(pfad: Path, daten: dict) -> None:
    """Atomar schreiben (tmp + rename): die Job-API liest status.json
    jederzeit mit und darf nie eine halbe Datei sehen."""
    tmp = pfad.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1))
    os.replace(tmp, pfad)


def json_lesen(pfad: Path) -> dict:
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return {}


def log(text: str) -> None:
    # Nur Kürzel und Schritte ins Protokoll, nie Bildinhalte oder Dateinamen
    # der Nutzer (Fremddaten-Regel: keine Protokolle mit Inhalt)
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


# --- Aufräumen: Frist und Abbrüche -------------------------------------------
def aufraeumen() -> None:
    """Abgebrochene Aufträge sofort und alle Aufträge nach Ablauf der Frist
    löschen. Arbeitet auch, wenn die Job-API nicht läuft."""
    grenze = time.time() - FRIST_TAGE * 86400
    for ordner in ARBEIT.iterdir() if ARBEIT.is_dir() else []:
        if not ordner.is_dir() or not set(ordner.name) <= ID_ZEICHEN:
            continue
        daten = json_lesen(ordner / "auftrag.json")
        if daten.get("modus") != MODUS:
            continue                       # das andere Verfahren räumt selbst
        status = json_lesen(ordner / "status.json").get("status")
        try:
            alt = ordner.stat().st_mtime < grenze
        except OSError:
            continue
        if alt or ((ordner / "abbrechen").exists() and status != "laeuft"):
            shutil.rmtree(ordner, ignore_errors=True)
            log(f"{ordner.name[:8]} gelöscht ({'Frist' if alt else 'abgebrochen'})")


def verwaiste_auftraege() -> None:
    """Nach einem Neustart: Aufträge, die beim Absturz liefen, sauber als
    Fehler beenden und ihre Fotos löschen (keine Rohdaten liegen lassen)."""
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


# --- Bearbeitung eines Auftrags ----------------------------------------------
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
    except Exception as exc:  # noqa: BLE001 -- jeder Fehler soll beim Nutzer ankommen
        meldung = getattr(exc, "nutzer_meldung", None) or f"Berechnung fehlgeschlagen: {exc}"
        a.melden("fehler", schritt="fehler", meldung=str(meldung)[:400])
        log(f"{a.id[:8]} Fehler: {type(exc).__name__}")
        traceback.print_exc(limit=3)
    finally:
        # Rohdaten weg -- unabhängig vom Ausgang (ADR-0119, Datensparsamkeit)
        a.fotos_loeschen()


# --- Hauptschleife -----------------------------------------------------------
def main() -> int:
    if MODUS not in ("schnell", "genau"):
        print("DREID_MODUS muss 'schnell' oder 'genau' sein", file=sys.stderr)
        return 2
    # Niedrige Priorität: Chat, Sprache und Medien gehen vor (ADR-0119)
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
        # Lebenszeichen für Job-API/Seite ("Dienst läuft") und Verfahrensinfo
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
