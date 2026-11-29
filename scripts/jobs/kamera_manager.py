# =============================================================================
# Mnemosyneum -- Kamera-Kachel: eigene Kameras im Dashboard ansehen (ADR-0117)
# -----------------------------------------------------------------------------
# Datei   : scripts/jobs/kamera_manager.py
# Aufruf  : von scripts/jobs/job_api.py (Endpunkte /v1/kameras[/<id>/bild])
# Bezug   : ADR-0117
#
# Zweck: Standbilder der EIGENEN, in Home Assistant eingebundenen Kameras
# (Ring, OctoPrint …) serverseitig von Home Assistant holen und an die
# Kamera-Seite weiterreichen. Bewusst nur die eigenen Geräte -- es gibt
# keinen Weg, hier fremde Kameras einzutragen.
#
# Warum serverseitig: Das Home-Assistant-Token bleibt auf dem Server
# (nur für root lesbar, config/mnemo/zugaenge/ha-kameras.secret). Die
# Seite im Browser bekommt nur die fertigen Bilder, nie das Token.
#
# Warum Standbilder statt Live-Stream: Ring liefert eine Live-Ansicht nur
# auf Abruf (WebRTC); ein alle paar Sekunden erneuertes Standbild ist für
# eine Übersichts-Kachel robust und einfach. Für eine echte Live-Ansicht
# bleibt der Knopf zur jeweiligen Kamera in Home Assistant.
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

# Home Assistant teilt sich den Netzwerk-Namensraum des Servers
# (network_mode: host), erreichbar also über localhost.
HA_URL = "http://127.0.0.1:8123"
TOKEN_FILE = Path("/Mnemosyneum/config/mnemo/zugaenge/ha-kameras.secret")

# Nur gültige camera.*-Entitäts-IDs -- schützt davor, über die ID einen
# anderen Pfad/Host bei Home Assistant anzusprechen (SSRF/Pfad-Injektion).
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
        # 401/404 von Home Assistant sauber unterscheidbar machen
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
            # Live-fähig? Ring liefert über diese Integration KEIN Live-Video
            # ("does not support streaming", geprüft 15.11.2026), nur Standbild
            # und Aufnahmen -- erkennbar am Attribut video_url (Download einer
            # Aufzeichnung). Kameras ohne video_url (z. B. OctoPrint-MJPEG) sind
            # live-fähig.
            kameras.append({"id": eid,
                            "name": attr.get("friendly_name") or eid.split(".", 1)[1].replace("_", " "),
                            "verfuegbar": s.get("state") not in ("unavailable", "unknown"),
                            "live": "video_url" not in attr})
    return sorted(kameras, key=lambda k: k["name"].lower())


def bild(entity_id: str) -> tuple[bytes, str]:
    """Aktuelles Standbild einer Kamera (Bytes, Content-Type).
    Bei Ring ist das ein sparsames Poster-Bild (letztes Bewegungsbild);
    ein echtes Live-Bild liefert nur der Stream (siehe stream_oeffnen)."""
    if not _ENTITY.fullmatch(entity_id or ""):
        raise KameraFehler("ungültige Kamera-Kennung")
    return _ha(f"/api/camera_proxy/{entity_id}", binaer=True, timeout=25)


def stream_oeffnen(entity_id: str):
    """Offene Antwort des Live-Streams (MJPEG) von Home Assistant.
    Der Aufrufer reicht die Bytes weiter und schließt sie am Ende. Bewusst
    nur auf Abruf ("Live"-Knopf): bei Ring kostet der Dauerstream Akku und
    Cloud-Zugriffe."""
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


# --- Kurzlebige Tickets für <img>-Abrufe -------------------------------------
# Ein <img src=…> kann keinen API-Schlüssel-Header mitschicken. Darum holt
# die Seite (mit Schlüssel) ein kurzlebiges Ticket und hängt es an die Bild-/
# Stream-URL. Das Ticket ist nicht der Schlüssel und läuft nach Minuten ab.
_TICKET_TTL = 180  # Sekunden
_tickets: dict[str, float] = {}


def ticket_neu() -> str:
    jetzt = time.time()
    t = secrets.token_urlsafe(24)
    with _lock:
        for alt in [k for k, v in _tickets.items() if v < jetzt]:  # abgelaufene wegräumen
            _tickets.pop(alt, None)
        _tickets[t] = jetzt + _TICKET_TTL
    return t


def ticket_gueltig(t: str) -> bool:
    with _lock:
        ablauf = _tickets.get(t or "")
    return bool(ablauf and ablauf > time.time())
