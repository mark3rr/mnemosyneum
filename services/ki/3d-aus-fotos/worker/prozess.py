# =============================================================================
# Mnemosyneum -- 3D aus Fotos: Teilprogramme abbrechbar ausführen (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/prozess.py
# Aufruf  : von schnell.py (TripoSR-Kindprozess) und genau.py (COLMAP, OpenMVS)
#
# Warum ein eigener Helfer: Jeder Rechenschritt läuft als eigener Prozess.
# So lässt er sich auf Wunsch des Nutzers sofort beenden (Datei
# "abbrechen"), er gibt seinen Speicher -- auch den der Grafikkarte -- beim
# Ende vollständig zurück, und seine Ausgabe wird zeilenweise gelesen, um
# den Fortschritt zu melden. Die vollständige Ausgabe landet nur in der
# Datei arbeit/protokoll.txt im Auftragsordner und verschwindet mit ihm.
# =============================================================================
from __future__ import annotations

import os
import selectors
import signal
import subprocess
import time
from pathlib import Path


class SchrittFehler(Exception):
    def __init__(self, text: str):
        super().__init__(text)
        self.nutzer_meldung = text


def ausfuehren(befehl: list[str], auftrag, *, cwd: Path, zeile=None,
               zeitlimit_s: int = 3600, umgebung: dict | None = None,
               erfolg_wenn=None) -> None:
    """Befehl ausführen; jede Ausgabezeile an zeile(text) geben. Bricht ab,
    wenn der Nutzer abbricht oder das Zeitlimit überschritten ist.

    erfolg_wenn: optionale Funktion ohne Argumente. Endet der Befehl mit einem
    Fehlercode, aber erfolg_wenn() liefert True, gilt der Schritt trotzdem als
    erfolgreich. Nötig für OpenMVS TextureMesh: es texturiert und schreibt die
    Ausgabe fertig, stürzt dann aber beim Aufräumen mit Signal 11 ab (bekannter
    Bug, getestet 18.11.2026) -- ist die PLY da, ist das Ergebnis gültig."""
    protokoll = cwd / "protokoll.txt"
    env = {**os.environ, **(umgebung or {})}
    with protokoll.open("a") as log:
        log.write(f"\n$ {' '.join(map(str, befehl))}\n")
        log.flush()
        proc = subprocess.Popen([str(b) for b in befehl], cwd=cwd, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", start_new_session=True)
        sel = selectors.DefaultSelector()
        sel.register(proc.stdout, selectors.EVENT_READ)
        ende = time.time() + zeitlimit_s
        letzte = []
        try:
            while True:
                if sel.select(timeout=1.0):
                    text = proc.stdout.readline()
                    if text == "" and proc.poll() is not None:
                        break
                    if text:
                        log.write(text)
                        letzte = (letzte + [text.rstrip()])[-6:]
                        if zeile:
                            zeile(text.rstrip())
                elif proc.poll() is not None:
                    break
                auftrag.pruefe_abbruch()        # wirft Abgebrochen
                if time.time() > ende:
                    raise SchrittFehler(f"Zeitlimit überschritten ({zeitlimit_s // 60} min).")
        except BaseException:
            # ganze Prozessgruppe beenden (OpenMVS/COLMAP starten Threads/Kinder)
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        rc = proc.wait()
    if rc != 0:
        name = Path(str(befehl[0])).name
        if erfolg_wenn is not None and erfolg_wenn():
            with protokoll.open("a") as log:
                log.write(f"[hinweis] {name} endete mit Code {rc}, aber die Ausgabe ist fertig -- akzeptiert.\n")
            return
        raise SchrittFehler(f"Schritt {name} fehlgeschlagen (Code {rc}): " + " | ".join(letzte[-2:])[:300])
