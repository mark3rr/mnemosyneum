# =============================================================================
# Mnemosyneum -- camera tile: view your own cameras in the dashboard (ADR-0117)
# -----------------------------------------------------------------------------
# File    : scripts/jobs/kamera_manager.py
# Called by: scripts/jobs/job_api.py (endpoints /v1/kameras[/<id>/bild])
# Related : ADR-0117
#
# Purpose: fetch still images of your OWN cameras integrated in Home Assistant
# (Ring, OctoPrint …) server-side from Home Assistant and pass them on to the
# camera page. Deliberately only your own devices -- there is
# no way to add foreign cameras here.
#
# Why server-side: the Home Assistant token stays on the server
# (readable by root only, config/mnemo/zugaenge/ha-kameras.secret). The
# page in the browser only gets the finished images, never the token.
#
# Why still images instead of a live stream: Ring only provides a live view
# on demand (WebRTC); a still image refreshed every few seconds is robust and
# simple for an overview tile. For a real live view the button
# to the respective camera in Home Assistant remains.
# =============================================================================
from __future__ import annotations

import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# Home Assistant shares the server's network namespace
# (network_mode: host), so it is reachable via localhost.
HA_URL = "http://127.0.0.1:8123"
TOKEN_FILE = Path("/Mnemosyneum/config/mnemo/zugaenge/ha-kameras.secret")

# Only valid camera.* entity IDs -- protects against addressing another
# path/host at Home Assistant via the ID (SSRF/path injection).
_ENTITY = re.compile(r"camera\.[a-z0-9_]+")

_token_cache: dict[str, object] = {"wert": None, "mtime": None}
_lock = threading.Lock()


class KameraFehler(Exception):
    """Kamera-/Home-Assistant-Zugriff fehlgeschlagen (vom Aufrufer in HTTP-Codes übersetzt)."""


def _token() -> str:
    """Token aus der Datei lesen und zwischenspeichern; bei Änderung neu laden."""
    try:
        mtime = TOKEN_FILE.stat().st_mtime
    except OSError as exc:
        raise KameraFehler("kein Home-Assistant-Token hinterlegt "
                            "(config/mnemo/zugaenge/ha-kameras.secret)") from exc
    with _lock:
        if _token_cache["mtime"] != mtime:
            _token_cache["wert"] = TOKEN_FILE.read_text().strip()
            _token_cache["mtime"] = mtime
        return _token_cache["wert"]  # type: ignore[return-value]


def _ha(pfad: str, *, binaer: bool = False, timeout: int = 20):
    """GET gegen die Home-Assistant-API mit dem Kamera-Token."""
    anfrage = urllib.request.Request(HA_URL + pfad, headers={"Authorization": f"Bearer {_token()}"})
    try:
        with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
            roh = antwort.read()
            return (roh, antwort.headers.get("Content-Type", "application/octet-stream")) if binaer \
                else json.loads(roh)
    except urllib.error.HTTPError as exc:
        # Make 401/404 from Home Assistant cleanly distinguishable
        raise KameraFehler(f"Home Assistant antwortete {exc.code} für {pfad}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise KameraFehler(f"Home Assistant nicht erreichbar: {exc}") from exc


def liste() -> list[dict]:
    """Alle eingebundenen Kameras mit sprechendem Namen, alphabetisch."""
    zustaende = _ha("/api/states")
    kameras = []
    for s in zustaende:
        eid = s.get("entity_id", "")
        if eid.startswith("camera.") and _ENTITY.fullmatch(eid):
            attr = s.get("attributes", {})
            # Live-capable? Ring delivers NO live video through this integration
            # ("does not support streaming", checked 2026-11-15), only still images
            # and recordings -- recognizable by the attribute video_url (download of a
            # recording). Cameras without video_url (e.g. OctoPrint MJPEG) are
            # live-capable.
            kameras.append({"id": eid,
                            "name": attr.get("friendly_name") or eid.split(".", 1)[1].replace("_", " "),
                            "verfuegbar": s.get("state") not in ("unavailable", "unknown"),
                            "live": "video_url" not in attr})
    return sorted(kameras, key=lambda k: k["name"].lower())


def bild(entity_id: str) -> tuple[bytes, str]:
    """Current still image of a camera (bytes, content type).
    For Ring this is an economical poster image (last motion image);
    only the stream delivers a real live image (see stream_oeffnen)."""
    if not _ENTITY.fullmatch(entity_id or ""):
        raise KameraFehler("ungültige Kamera-Kennung")
    return _ha(f"/api/camera_proxy/{entity_id}", binaer=True, timeout=25)


def stream_oeffnen(entity_id: str):
    """Open response of the live stream (MJPEG) from Home Assistant.
    The caller passes the bytes on and closes it at the end. Deliberately
    only on demand ("Live" button): for Ring the continuous stream costs battery and
    cloud requests."""
    if not _ENTITY.fullmatch(entity_id or ""):
        raise KameraFehler("ungültige Kamera-Kennung")
    anfrage = urllib.request.Request(HA_URL + f"/api/camera_proxy_stream/{entity_id}",
                                     headers={"Authorization": f"Bearer {_token()}"})
    try:
        return urllib.request.urlopen(anfrage, timeout=30)
    except urllib.error.HTTPError as exc:
        raise KameraFehler(f"Home Assistant antwortete {exc.code} für den Stream") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise KameraFehler(f"Stream nicht verfügbar: {exc}") from exc


# --- Short-lived tickets for <img> requests ----------------------------------
# An <img src=…> cannot send an API key header. So the page
# (with key) fetches a short-lived ticket and appends it to the image/
# stream URL. The ticket is not the key and expires after minutes.
_TICKET_TTL = 180  # seconds
_tickets: dict[str, float] = {}


def ticket_neu() -> str:
    jetzt = time.time()
    t = secrets.token_urlsafe(24)
    with _lock:
        for alt in [k for k, v in _tickets.items() if v < jetzt]:  # clean up expired ones
            _tickets.pop(alt, None)
        _tickets[t] = jetzt + _TICKET_TTL
    return t


def ticket_gueltig(t: str) -> bool:
    with _lock:
        ablauf = _tickets.get(t or "")
    return bool(ablauf and ablauf > time.time())
