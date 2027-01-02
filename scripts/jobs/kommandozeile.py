# =============================================================================
# kommandozeile.py -- a command line in the dashboard (ADR-0232)
# -----------------------------------------------------------------------------
# The owner no longer needs an SSH app: the page /cli.html shows a shell of this server, in
# every place the dashboard opens (browser, iPhone and Mac app, at home and over the VPN).
#
# This is full access to the server, so it is locked twice:
#   - administrators only (the key or the signed-in browser), like every other admin page,
#   - and the dashboard password (ADR-0222) once more for every opening. Without a dashboard
#     password the command line stays closed. Wrong guesses wait longer and longer (anmeldung.py).
# The opening is valid for this page only, ends 30 minutes after the last use, and is kept in
# memory: a restart of the service locks it again. What is typed or shown is never logged.
#
# The shell itself runs in tmux, outside this service (systemd-run): it survives a locked phone,
# a lost connection and a restart of the Job API. The page only attaches to it.
#   "server"  own tmux server "dashboard" with cli-tmux.conf
#   "claude"  the session "mnemo" of this installation, if it has one (mnemo-rc.service)
#
# Used by: job_api.py (/v1/cli...). Needs: tmux, util-linux (setsid).
# State:   config/mnemo/anmeldung/kommandozeile.json -- when it was last opened, and from where
# Tests:   python3 -B scripts/jobs/test_kommandozeile.py
# =============================================================================
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pty
import re
import secrets
import select
import socket
import struct
import subprocess
import termios
import threading
import time
from pathlib import Path

import anmeldung
from sprache import t  # ADR-0149: German/English per request

TMUX_CONF = Path(__file__).resolve().parent / "static" / "cli-tmux.conf"
MNEMO_RC = Path("/usr/local/bin/mnemo-rc")
ZULETZT = anmeldung.ORDNER / "kommandozeile.json"
LEERLAUF_S = 30 * 60               # closed this long after the last use ...
HOECHSTENS_S = 12 * 3600           # ... and at the latest after this
MAX_VERBINDUNGEN = 6
MAX_EINGABE = 64 * 1024            # one paste
UMGEBUNG = {"HOME": "/root", "USER": "root", "LOGNAME": "root", "SHELL": "/bin/bash", "TERM": "xterm-256color", "COLORTERM": "truecolor",
            "LANG": "C.UTF-8", "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"}
_KENNUNG = re.compile(r"[0-9a-f]{16,32}")

_lock = threading.RLock()
_zugaenge: dict[str, dict] = {}        # hash of the token -> {"seit", "zuletzt"}
_verbindungen: dict[str, dict] = {}    # id chosen by the page -> {"fd", "prozess", "zugang"}


class CliFehler(ValueError):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- Opening and closing -----------------------------------------------------
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def oeffnen(passwort: str, absender: str, geraet: str) -> str:
    """The dashboard password opens the command line; returns the token for this page."""
    if not anmeldung.gesetzt():
        raise CliFehler(t("Lege zuerst ein Passwort fürs Dashboard fest.", "Set a password for the dashboard first."), 409)
    anmeldung.pruefen(passwort, absender)
    token, jetzt = secrets.token_urlsafe(32), time.time()
    with _lock:
        _zugaenge[_hash(token)] = {"seit": jetzt, "zuletzt": jetzt}
    anmeldung._schreiben(ZULETZT.name, {"zeit": int(jetzt), "geraet": str(geraet)[:60], "adresse": str(absender)[:60]})
    return token


def _zugang(token: str | None) -> str:
    """The valid opening behind this token; using it prolongs it."""
    h, jetzt = _hash(token or ""), time.time()
    with _lock:
        z = _zugaenge.get(h)
        if z and jetzt - z["zuletzt"] < LEERLAUF_S and jetzt - z["seit"] < HOECHSTENS_S:
            z["zuletzt"] = jetzt
            return h
        _zugaenge.pop(h, None)
    raise CliFehler(t("Bitte das Passwort noch einmal eingeben.", "Please enter the password again."), 401)


def schliessen(token: str | None = None) -> None:
    """Locks this page again, or all of them. The shell in tmux keeps running."""
    with _lock:
        weg = [_hash(token)] if token else list(_zugaenge)
        for h in weg:
            _zugaenge.pop(h, None)
        for v in [v for v in _verbindungen.values() if v["zugang"] in weg]:
            v["prozess"].terminate()


def stand() -> dict:
    try:
        zuletzt = json.loads(ZULETZT.read_text())
    except (OSError, ValueError):
        zuletzt = None
    return {"passwort_gesetzt": anmeldung.gesetzt(), "zuletzt": zuletzt, "fenster": ["server"] + (["claude"] if MNEMO_RC.exists() else [])}


# --- The shells ----------------------------------------------------------------
def _ruf(*cmd: str) -> int:
    return subprocess.run(cmd, env=UMGEBUNG, stdin=subprocess.DEVNULL, capture_output=True, timeout=20).returncode


def _anhaengen(fenster: str) -> list[str]:
    """Makes sure the shell exists; returns the command that attaches to it."""
    if fenster == "claude" and MNEMO_RC.exists():
        if _ruf("tmux", "has-session", "-t", "mnemo"):
            _ruf("systemctl", "restart", "mnemo-rc.service")
        return ["tmux", "-u", "attach", "-t", "mnemo"]
    if fenster != "server":
        raise CliFehler(t("Dieses Fenster gibt es nicht.", "There is no such window."), 404)
    tmux = ["tmux", "-u", "-L", "dashboard", "-f", str(TMUX_CONF)]
    if _ruf(*tmux, "has-session", "-t", "server"):
        # As a unit of its own: as a child of this service it would end with every restart of it.
        umgebung = [x for k, v in UMGEBUNG.items() for x in ("--setenv", f"{k}={v}")]
        if _ruf("systemd-run", "--quiet", "--collect", f"--unit=mnemo-kommandozeile-{secrets.token_hex(3)}", "-p", "Type=forking",
                "-p", "WorkingDirectory=/root", *umgebung, *tmux, "new-session", "-d", "-s", "server"):
            raise CliFehler(t("Die Kommandozeile ließ sich nicht starten.", "The command line could not be started."), 500)
    return [*tmux, "attach", "-t", "server"]


def _groesse_setzen(fd: int, spalten, zeilen) -> None:
    try:
        masse = struct.pack("HHHH", min(200, max(4, int(zeilen))), min(500, max(20, int(spalten))), 0, 0)
    except (TypeError, ValueError):
        raise CliFehler(t("Ungültige Größe.", "Invalid size.")) from None
    fcntl.ioctl(fd, termios.TIOCSWINSZ, masse)


# --- Connection of one page ------------------------------------------------------
def verbinden(token: str | None, kennung: str, fenster: str, spalten, zeilen) -> dict:
    """Attaches to the shell. The caller runs uebertragen() and then trennen()."""
    zugang = _zugang(token)
    if not _KENNUNG.fullmatch(kennung or ""):
        raise CliFehler(t("Ungültige Anfrage.", "Invalid request."))
    befehl = _anhaengen(fenster)
    master, slave = pty.openpty()
    try:
        _groesse_setzen(master, spalten, zeilen)
        with _lock:
            if kennung in _verbindungen or len(_verbindungen) >= MAX_VERBINDUNGEN:
                raise CliFehler(t("Zu viele offene Fenster.", "Too many open windows."), 429)
            # setsid --ctty: only with a controlling terminal does tmux hear that the window changed its size.
            prozess = subprocess.Popen(["setsid", "--ctty", *befehl], stdin=slave, stdout=slave, stderr=slave, env=UMGEBUNG, cwd="/")
            v = _verbindungen[kennung] = {"kennung": kennung, "fd": master, "prozess": prozess, "zugang": zugang, "sperre": threading.Lock(), "zu": False}
    except BaseException:
        os.close(master)
        raise
    finally:
        os.close(slave)
    return v


def uebertragen(v: dict, schreiben, leitung: socket.socket | None = None) -> None:
    """Passes on what the shell shows until it ends, the page is gone or the opening runs out."""
    while True:
        bereit = select.select([v["fd"]] + ([leitung] if leitung else []), [], [], 15)[0]
        if leitung in bereit and not leitung.recv(1, socket.MSG_PEEK):
            return                                     # the page was closed
        if v["fd"] in bereit:
            try:
                daten = os.read(v["fd"], 65536)
            except OSError:                            # Linux reports the end of the other side this way
                return
            if not daten:
                return
            schreiben(daten)
        with _lock:
            z = _zugaenge.get(v["zugang"])
            if not z or time.time() - z["seit"] > HOECHSTENS_S:
                return
            # Output alone is no use of it: a forgotten "top" would keep the door open for hours.
            if time.time() - z["zuletzt"] > LEERLAUF_S:
                return


def trennen(v: dict) -> None:
    with _lock:
        if _verbindungen.get(v["kennung"]) is v:
            del _verbindungen[v["kennung"]]
    v["prozess"].terminate()                           # only the attached client, the shell stays
    try:
        v["prozess"].wait(timeout=5)
    except subprocess.TimeoutExpired:
        v["prozess"].kill()
        v["prozess"].wait()
    with v["sperre"]:                                  # a key pressed right now must not reach a reused number
        v["zu"] = True
        os.close(v["fd"])


def _eigene(token: str | None, kennung: str) -> dict:
    zugang = _zugang(token)
    with _lock:
        v = _verbindungen.get(kennung or "")
    if not v or v["zugang"] != zugang:
        raise CliFehler(t("Das Fenster ist nicht mehr verbunden.", "The window is no longer connected."), 404)
    return v


def eingeben(token: str | None, kennung: str, text: str) -> None:
    daten = str(text).encode("utf-8", "surrogatepass")
    if len(daten) > MAX_EINGABE:
        raise CliFehler(t("Das ist zu viel Text auf einmal.", "That is too much text at once."), 413)
    v = _eigene(token, kennung)
    with v["sperre"]:
        while daten and not v["zu"]:
            daten = daten[os.write(v["fd"], daten[:4096]):]


def groesse(token: str | None, kennung: str, spalten, zeilen) -> None:
    v = _eigene(token, kennung)
    with v["sperre"]:
        if not v["zu"]:
            _groesse_setzen(v["fd"], spalten, zeilen)
