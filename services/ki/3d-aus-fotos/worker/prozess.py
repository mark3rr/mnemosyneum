# =============================================================================
# Mnemosyneum -- 3D from photos: run sub-programs abortably (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/prozess.py
# Called by: schnell.py (TripoSR child process) and genau.py (COLMAP, OpenMVS)
#
# Why a helper of its own: every computation step runs as its own process.
# So it can be ended immediately at the user's request (file
# "abbrechen"), it returns its memory -- including GPU memory -- completely
# when it ends, and its output is read line by line to
# report progress. The complete output only lands in the
# file arbeit/protokoll.txt in the job folder and disappears with it.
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
    """Run a command; pass every output line to zeile(text). Aborts
    when the user aborts or the time limit is exceeded.

    erfolg_wenn: optional function without arguments. If the command ends with an
    error code but erfolg_wenn() returns True, the step still counts as
    successful. Needed for OpenMVS TextureMesh: it textures and finishes writing the
    output, but then crashes with signal 11 while cleaning up (known
    bug, tested 2026-11-18) -- if the PLY is there, the result is valid."""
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
                auftrag.pruefe_abbruch()        # raises Abgebrochen
                if time.time() > ende:
                    raise SchrittFehler(f"Zeitlimit überschritten ({zeitlimit_s // 60} min).")
        except BaseException:
            # end the whole process group (OpenMVS/COLMAP start threads/children)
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
