# =============================================================================
# anmeldung.py -- password for the dashboard in the browser (ADR-0222)
# -----------------------------------------------------------------------------
# The pages of the dashboard ask for a password, like the Mnemo-Terminal does. Apps and
# devices keep their own keys and never see this.
#
# How it fits together:
#   - Caddy asks GET /v1/anmeldung/pruefen before it serves a page (forward_auth), the
#     Job API checks its own pages the same way (job_api._seite_erlaubt).
#   - Logging in sets a cookie the page cannot read. The pages send the word MARKE where
#     they used to send the administrator key; it only counts together with that cookie.
#     So the key itself no longer lies in the browser's storage.
#   - Without a password everything stays open as before: the owner sets it, nobody is
#     locked out by an update. The administrator key always sets a new one.
#
# Guessing: from the third wrong attempt on 10, 20, 40 ... 300 s of waiting, like the
# terminal, per device and once more for all devices together.
#
# Storage: config/mnemo/anmeldung/ (passwort.json: scrypt hash; sitzungen.json: hashes of the
#          session tokens, never the tokens). 0600, gitignored.
# Used by: job_api.py
# =============================================================================
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from sprache import t  # ADR-0149: German/English per request

REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "anmeldung"
MARKE = "sitzung"                       # sent instead of a key, see above
COOKIE = "__Host-mnemo-sitzung"         # the prefix makes browsers insist on https and this host

MIN_LAENGE, MAX_LAENGE = 8, 200
KURZ_S = 12 * 3600                      # "stay signed in" not ticked: at most this long
LANG_S = 90 * 86400                     # ticked: this long after the last use
MAX_SITZUNGEN = 30
FEHLER_FREI = 2                         # wrong attempts without waiting
FEHLER_ALLE = 20                        # ... of all devices together within MERKEN_S
MERKEN_S = 1800
# About 60 ms and 32 MB per attempt; one at a time (_rechnen), so guessing cannot flood the memory.
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 2 ** 26, "dklen": 32}

_lock = threading.RLock()
_rechnen = threading.Lock()
_fehler: dict[str, list[float]] = {}    # device -> times of wrong attempts


class AnmeldeFehler(ValueError):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- Files -------------------------------------------------------------------
def _lesen(name: str) -> dict:
    try:
        d = json.loads((ORDNER / name).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}


def _schreiben(name: str, daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    neu = ORDNER / (name + ".tmp")
    with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(daten, f)
    os.replace(neu, ORDNER / name)


# --- Password ------------------------------------------------------------------
def _hash(passwort: str, salz: bytes) -> bytes:
    with _rechnen:
        return hashlib.scrypt(passwort.encode("utf-8"), salt=salz, **SCRYPT)


def gesetzt() -> bool:
    """Is the dashboard protected? A damaged file counts as yes: better locked than open."""
    try:
        return bool(_lesen("passwort.json").get("hash"))
    except (OSError, ValueError):
        return True


def _stimmt(passwort: str) -> bool:
    try:
        d = _lesen("passwort.json")
        return hmac.compare_digest(_hash(passwort[:MAX_LAENGE], bytes.fromhex(d["salz"])), bytes.fromhex(d["hash"]))
    except (OSError, ValueError, KeyError):
        return False


def setzen(neu: str) -> None:
    """A new password ends every session: whoever was signed in has to know it."""
    neu = str(neu or "")
    if not MIN_LAENGE <= len(neu) <= MAX_LAENGE:
        raise AnmeldeFehler(t(f"Das Passwort braucht mindestens {MIN_LAENGE} Zeichen.", f"The password needs at least {MIN_LAENGE} characters."))
    salz = os.urandom(16)
    with _lock:
        _schreiben("passwort.json", {"salz": salz.hex(), "hash": _hash(neu, salz).hex()})
        _schreiben("sitzungen.json", {})
        _fehler.clear()


def entfernen() -> None:
    with _lock:
        (ORDNER / "passwort.json").unlink(missing_ok=True)
        _schreiben("sitzungen.json", {})


# --- Guessing --------------------------------------------------------------------
def _wartezeit(geraet: str, jetzt: float) -> int:
    def rest(zeiten: list[float], frei: int) -> float:
        zuviel = len(zeiten) - frei
        return zeiten[-1] + min(300, 10 * 2 ** min(zuviel - 1, 5)) - jetzt if zuviel > 0 else 0
    for g in [g for g, z in _fehler.items() if z[-1] < jetzt - MERKEN_S]:
        del _fehler[g]
    alle = sorted(z for zeiten in _fehler.values() for z in zeiten if z > jetzt - MERKEN_S)
    return max(0, int(max(rest(_fehler.get(geraet, []), FEHLER_FREI), rest(alle, FEHLER_ALLE)) + 0.999))


def pruefen(passwort: str, geraet: str) -> None:
    """Raises unless the password is right. ``geraet``: the caller's address."""
    with _lock:
        warten = _wartezeit(geraet, time.time())
        if warten:
            raise AnmeldeFehler(t(f"Zu viele Versuche. Bitte {warten} Sekunden warten.", f"Too many attempts. Please wait {warten} seconds."), 429)
        # Counted before checking, so parallel attempts do not slip through.
        _fehler.setdefault(geraet, []).append(time.time())
    if not _stimmt(str(passwort or "")):
        raise AnmeldeFehler(t("Das Passwort stimmt nicht.", "Wrong password."), 401)
    with _lock:
        _fehler.pop(geraet, None)


# --- Sessions ----------------------------------------------------------------------
def _schluessel(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _gueltige(jetzt: float) -> dict:
    try:
        alle = _lesen("sitzungen.json")
    except (OSError, ValueError):
        return {}
    return {k: s for k, s in alle.items() if jetzt < (s["zuletzt"] + LANG_S if s["bleiben"] else s["seit"] + KURZ_S)}


def beginnen(bleiben: bool, geraet: str) -> str:
    """A new session; returns the token for the cookie. ``geraet``: a readable name for the list."""
    token, jetzt = secrets.token_urlsafe(32), time.time()
    with _lock:
        s = _gueltige(jetzt)
        s[_schluessel(token)] = {"id": secrets.token_hex(6), "seit": jetzt, "zuletzt": jetzt, "bleiben": bool(bleiben), "geraet": str(geraet)[:60]}
        _schreiben("sitzungen.json", dict(sorted(s.items(), key=lambda e: e[1]["zuletzt"])[-MAX_SITZUNGEN:]))
    return token


def gueltig(token: str | None) -> bool:
    if not token or len(token) > 100:
        return False
    jetzt = time.time()
    with _lock:
        s = _gueltige(jetzt)
        e = s.get(_schluessel(token))
        if e and jetzt - e["zuletzt"] > 600:      # one write in ten minutes is enough for the list
            e["zuletzt"] = jetzt
            _schreiben("sitzungen.json", s)
    return e is not None


def beenden(token: str | None = None, sitzung_id: str = "", ausser: str | None = None) -> None:
    """One session by its token or id; with neither all of them, except the one of ``ausser``."""
    with _lock:
        s = _gueltige(time.time())
        if token or sitzung_id:
            s = {k: e for k, e in s.items() if k != _schluessel(token or "") and e["id"] != sitzung_id}
        else:
            s = {k: e for k, e in s.items() if ausser and k == _schluessel(ausser)}
        _schreiben("sitzungen.json", s)


def liste(token: str | None) -> list[dict]:
    eigene = _schluessel(token or "")
    return [{"id": e["id"], "geraet": e["geraet"], "zuletzt": int(e["zuletzt"]), "bleiben": e["bleiben"], "diese": k == eigene}
            for k, e in sorted(_gueltige(time.time()).items(), key=lambda x: -x[1]["zuletzt"])]


# --- Helpers for the HTTP side ---------------------------------------------------------
def cookie_kopf(token: str, bleiben: bool) -> str:
    """Lax: a tapped link still opens the page. Changes need a header other sites cannot send."""
    dauer = f"; Max-Age={LANG_S}" if bleiben and token else "" if token else "; Max-Age=0"
    return f"{COOKIE}={token}; Path=/; Secure; HttpOnly; SameSite=Lax{dauer}"


def aus_cookie(kopf: str | None) -> str | None:
    for teil in (kopf or "").split(";"):
        name, _, wert = teil.strip().partition("=")
        if name == COOKIE:
            return wert
    return None


def geraetename(agent: str) -> str:
    """ "iPhone · Safari" from the browser's own description."""
    a = agent or ""
    g = next((n for s, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"), ("Windows", "Windows"), ("Linux", "Linux")) if s in a), "Gerät")
    b = next((n for s, n in (("Mnemo-App", "Mnemo-App"), ("Edg", "Edge"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari")) if s in a), "Browser")
    return f"{g} · {b}"


def ziel_erlaubt(ziel: str, host: str) -> str:
    """Where to go after signing in: a path here, or another port of the same host. Anything
    else (a link prepared by somebody) leads to the start page."""
    u = urlsplit(ziel or "")
    name = urlsplit("//" + (host or "")).hostname
    if "\\" in ziel or any(ord(c) < 33 for c in ziel):
        return "/"
    if not u.scheme and not u.netloc and u.path.startswith("/") and not ziel.startswith("//"):
        return ziel
    return ziel if u.scheme == "https" and name and u.hostname == name and "@" not in u.netloc else "/"
