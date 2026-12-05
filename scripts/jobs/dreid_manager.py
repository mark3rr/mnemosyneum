# =============================================================================
# Mnemosyneum -- 3D from photos: accept and deliver jobs (ADR-0119)
# -----------------------------------------------------------------------------
# File    : scripts/jobs/dreid_manager.py
# Called by: scripts/jobs/job_api.py (endpoints /v1/3d…, page /3d)
# Counterpart: services/ki/3d-aus-fotos/worker/dreid_worker.py (container)
#
# Purpose: the Job API receives photos and creates a job from them in the
# isolated workspace; the containers (without network) compute and
# put the result next to it. This module only knows files -- it talks
# to the containers over no port.
#
#   ${MNEMO_3D_DIR:-/var/lib/mnemo-3d}/auftraege/<id>/
#       auftrag.json   mode, name, owner (Job API client), timestamp
#       status.json    hochladen -> wartend -> laeuft -> fertig|fehler|abgebrochen
#       fotos/         raw data (deleted by the container after computing)
#       ergebnis/      modell.glb, modell.obj.zip
#
# Third-party data rule (AGENTS.md): photos land ONLY here -- outside the repo,
# outside all backup jobs, not in knowledge base/search. Files belong to
# the unprivileged user mnemo-3d (UID 64030), folders 0700. Limits
# on size, count and format protect disk and containers. The only way
# out of the workspace: "Im Archiv ablegen" -- only the finished model,
# never the photos, administrators only, deliberately via button (see ADR-0119).
# =============================================================================
from __future__ import annotations

import glob
import json
import os
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from sprache import gespeichert_felder, t  # ADR-0149: messages German/English; stored steps on delivery

# --- Configuration -----------------------------------------------------------
BASIS = Path(os.environ.get("MNEMO_3D_DIR", "/var/lib/mnemo-3d"))
AUFTRAEGE = BASIS / "auftraege"
DIENST_UID = DIENST_GID = 64030          # = user: in compose/ki/3d-aus-fotos.yml

MAX_FOTO_BYTES = 25 * 1024 ** 2          # phone photos are 2-8 MB; 25 MB also covers PNG
MAX_FOTOS = {"schnell": 4, "genau": 80}
MIN_FOTOS = {"schnell": 1, "genau": 8}
MAX_OFFEN_JE_NUTZER = 6                  # jobs present at the same time per account
MIN_FREI_BYTES = 5 * 1024 ** 3           # never fill the disk to the brim
FRIST_TAGE = 7                           # like DREID_FRIST_TAGE in the container
LEBENSZEICHEN_S = 60                     # container counts as "running" if this fresh

# File signatures ("magic bytes") of the allowed formats. HEIC (iPhone) is
# not included: Safari converts to JPEG itself when uploading via
# <input accept="image/jpeg">; decoding HEIC would need more libraries.
_KENNUNGEN = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
)

_ID = re.compile(r"[0-9a-f]{32}")
_lock = threading.Lock()


class DreiDFehler(Exception):
    """Fehler mit Nutzertext; code = HTTP-Status für die Job-API."""

    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


def _jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _json(pfad: Path) -> dict:
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return {}


def _schreiben(pfad: Path, daten: dict) -> None:
    tmp = pfad.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1))
    os.chown(tmp, DIENST_UID, DIENST_GID)
    os.replace(tmp, pfad)


def _dem_dienst_geben(pfad: Path, modus: int) -> None:
    """Besitz an den Container-Benutzer übergeben (die Job-API läuft als root)."""
    os.chown(pfad, DIENST_UID, DIENST_GID)
    os.chmod(pfad, modus)


def eingerichtet() -> bool:
    return AUFTRAEGE.is_dir()


# --- Service state -----------------------------------------------------------
def dienst() -> dict:
    """Lebenszeichen beider Container (Datei .dienst-<modus>.json)."""
    out = {}
    for modus in ("schnell", "genau"):
        d = _json(AUFTRAEGE / f".dienst-{modus}.json")
        try:
            alter = time.time() - datetime.strptime(d.get("zeit", ""), "%Y-%m-%dT%H:%M:%SZ") \
                .replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            alter = 1e9
        out[modus] = {"laeuft": alter < LEBENSZEICHEN_S, "verfahren": d.get("verfahren"),
                      "gpu_sichtbar": d.get("gpu_sichtbar", False), "modelle_da": d.get("modelle_da", False)}
    out["eingerichtet"] = eingerichtet()
    out["grenzen"] = {"max_foto_mb": MAX_FOTO_BYTES // 1024 ** 2, "max_fotos": MAX_FOTOS,
                      "min_fotos": MIN_FOTOS, "frist_tage": FRIST_TAGE}
    out["archiv"] = str(archiv_ordner() or "")
    return out


# --- Jobs: access and list ---------------------------------------------------
def _ordner(auftrag_id: str, client_id: str, admin: bool) -> Path:
    """Job folder with ownership check (foreign jobs = 404, not 403,
    so nobody can find out whether an ID exists)."""
    if not _ID.fullmatch(auftrag_id or ""):
        raise DreiDFehler(t("unbekannter Auftrag", "unknown job"), 404)
    ordner = AUFTRAEGE / auftrag_id
    daten = _json(ordner / "auftrag.json")
    if not daten or (not admin and daten.get("besitzer") != client_id):
        raise DreiDFehler(t("unbekannter Auftrag", "unknown job"), 404)
    return ordner


def _zusammenfassung(ordner: Path) -> dict:
    daten, status = _json(ordner / "auftrag.json"), _json(ordner / "status.json")
    erg = ordner / "ergebnis"
    return {"id": ordner.name, "name": daten.get("name", ""), "modus": daten.get("modus"),
            "erstellt": daten.get("erstellt"), "fotos": daten.get("fotos", 0),
            "loeschen_am": daten.get("loeschen_am"),
            **{k: status.get(k) for k in ("status", "schritt", "fortschritt", "meldung", "geraet",
                                         "dauer_s", "hinweise", "eckpunkte", "flaechen", "glb_bytes",
                                         "fotos_genutzt", "verfahren")},
            "dateien": [n for n in ("modell.glb", "modell.obj.zip") if (erg / n).exists()],
            "archiviert": daten.get("archiviert")}


def liste(client_id: str, admin: bool) -> list[dict]:
    aufraeumen()
    out = []
    for ordner in AUFTRAEGE.iterdir() if AUFTRAEGE.is_dir() else []:
        if _ID.fullmatch(ordner.name):
            daten = _json(ordner / "auftrag.json")
            if daten and (admin or daten.get("besitzer") == client_id):
                out.append(gespeichert_felder(_zusammenfassung(ordner), "schritt", "meldung"))
    return sorted(out, key=lambda a: a.get("erstellt") or "", reverse=True)


def status(auftrag_id: str, client_id: str, admin: bool) -> dict:
    # Step and message are written by the worker (German); translated for the reader (ADR-0149).
    return gespeichert_felder(_zusammenfassung(_ordner(auftrag_id, client_id, admin)), "schritt", "meldung")


# --- Jobs: create, photos, start ---------------------------------------------
def anlegen(client_id: str, modus: str, name: str) -> dict:
    if not eingerichtet():
        raise DreiDFehler(t("3D aus Fotos ist nicht eingerichtet (scripts/3d-aus-fotos/einrichten.sh)", "3D from photos is not set up (scripts/3d-aus-fotos/einrichten.sh)"), 503)
    if modus not in MAX_FOTOS:
        raise DreiDFehler(t("Modus muss 'schnell' oder 'genau' sein", "mode must be 'schnell' or 'genau'"))
    if shutil.disk_usage(AUFTRAEGE).free < MIN_FREI_BYTES:
        raise DreiDFehler(t("Zu wenig freier Speicher auf dem Server", "not enough free space on the server"), 507)
    with _lock:
        eigene = [a for a in liste(client_id, False)]
        if len(eigene) >= MAX_OFFEN_JE_NUTZER:
            raise DreiDFehler(t(f"Höchstens {MAX_OFFEN_JE_NUTZER} Aufträge gleichzeitig -- bitte alte löschen", f"at most {MAX_OFFEN_JE_NUTZER} jobs at a time -- please delete old ones"), 429)
        auftrag_id = secrets.token_hex(16)
        ordner = AUFTRAEGE / auftrag_id
        ordner.mkdir(mode=0o700)
        _dem_dienst_geben(ordner, 0o700)
        (ordner / "fotos").mkdir(mode=0o700)
        _dem_dienst_geben(ordner / "fotos", 0o700)
        # Name only for display -- strip control characters/path parts, keep it short
        name = re.sub(r"[^\w äöüÄÖÜß.,()+-]", "", (name or "").strip())[:60] or "Objekt"
        loeschen_am = datetime.fromtimestamp(time.time() + FRIST_TAGE * 86400, timezone.utc).strftime("%Y-%m-%d")
        _schreiben(ordner / "auftrag.json", {"id": auftrag_id, "modus": modus, "name": name,
                                             "besitzer": client_id, "erstellt": _jetzt(), "fotos": 0,
                                             "loeschen_am": loeschen_am})
        _schreiben(ordner / "status.json", {"status": "hochladen", "schritt": "Fotos hochladen",
                                            "fortschritt": 0, "aktualisiert": _jetzt()})
    return status(auftrag_id, client_id, True)


def foto_hinzufuegen(auftrag_id: str, client_id: str, admin: bool, lesen, laenge: int) -> dict:
    """Ein Foto als Rohdaten-Body annehmen (gestreamt, ohne alles im Speicher)."""
    ordner = _ordner(auftrag_id, client_id, admin)
    if _json(ordner / "status.json").get("status") != "hochladen":
        raise DreiDFehler(t("Auftrag läuft schon -- keine weiteren Fotos möglich", "job is already running -- no more photos possible"), 409)
    daten = _json(ordner / "auftrag.json")
    if laenge <= 0:
        raise DreiDFehler(t("leere Datei", "empty file"), 411)
    if laenge > MAX_FOTO_BYTES:
        raise DreiDFehler(t(f"Foto größer als {MAX_FOTO_BYTES // 1024 ** 2} MB", f"photo larger than {MAX_FOTO_BYTES // 1024 ** 2} MB"), 413)
    if daten.get("fotos", 0) >= MAX_FOTOS[daten["modus"]]:
        raise DreiDFehler(t(f"Höchstens {MAX_FOTOS[daten['modus']]} Fotos für dieses Verfahren", f"at most {MAX_FOTOS[daten['modus']]} photos for this method"), 413)
    kopf = lesen(min(16, laenge))
    endung = next((e for k, e in _KENNUNGEN if kopf.startswith(k)), None)
    if kopf[:4] == b"RIFF" and kopf[8:12] == b"WEBP":
        endung = "webp"
    if not endung:
        # Still consume and discard the rest, otherwise the connection hangs (keep-alive)
        rest = laenge - len(kopf)
        while rest > 0:
            block = lesen(min(1024 * 1024, rest))
            if not block:
                break
            rest -= len(block)
        raise DreiDFehler(t("Nur JPEG, PNG oder WebP", "only JPEG, PNG or WebP"), 415)
    # Reserve the number only BRIEFLY under the lock, then write WITHOUT the lock.
    # Previously the whole (slow) upload ran under _lock -- a hanging or
    # aborting upload blocked all other 3D operations, including the page's
    # progress query (looked like "UI hangs", 2026-11-19).
    with _lock:
        d = _json(ordner / "auftrag.json")
        if d.get("fotos", 0) >= MAX_FOTOS[d["modus"]]:
            raise DreiDFehler(t(f"Höchstens {MAX_FOTOS[d['modus']]} Fotos für dieses Verfahren", f"at most {MAX_FOTOS[d['modus']]} photos for this method"), 413)
        nummer = d.get("fotos", 0) + 1
        d["fotos"] = nummer
        _schreiben(ordner / "auftrag.json", d)
    datei = ordner / "fotos" / f"{nummer:03d}.{endung}"
    try:
        with datei.open("wb") as f:
            f.write(kopf)
            rest = laenge - len(kopf)
            while rest > 0:
                block = lesen(min(1024 * 1024, rest))
                if not block:
                    break
                f.write(block)
                rest -= len(block)
        if rest > 0:
            raise DreiDFehler(t("Upload abgebrochen -- bitte erneut versuchen", "upload interrupted -- please try again"))
        _dem_dienst_geben(datei, 0o600)
    except Exception:
        # Undo the reservation, so the count is right and the space is freed
        datei.unlink(missing_ok=True)
        with _lock:
            d2 = _json(ordner / "auftrag.json")
            if d2.get("fotos", 0) == nummer:
                d2["fotos"] = nummer - 1
                _schreiben(ordner / "auftrag.json", d2)
        raise
    return {"fotos": nummer}


def starten(auftrag_id: str, client_id: str, admin: bool) -> dict:
    ordner = _ordner(auftrag_id, client_id, admin)
    daten, st = _json(ordner / "auftrag.json"), _json(ordner / "status.json")
    if st.get("status") != "hochladen":
        raise DreiDFehler(t("Auftrag wurde schon gestartet", "job was already started"), 409)
    if daten.get("fotos", 0) < MIN_FOTOS[daten["modus"]]:
        raise DreiDFehler(t(f"Mindestens {MIN_FOTOS[daten['modus']]} Fotos nötig", f"at least {MIN_FOTOS[daten['modus']]} photos needed"), 400)
    _schreiben(ordner / "status.json", {"status": "wartend", "schritt": "wartet auf den Dienst",
                                        "fortschritt": 0, "gestartet": _jetzt(), "aktualisiert": _jetzt()})
    return status(auftrag_id, client_id, admin)


# --- Results, deletion, archive ----------------------------------------------
DATEIEN = {"modell.glb": "model/gltf-binary", "modell.obj.zip": "application/zip"}


def datei(auftrag_id: str, name: str, client_id: str, admin: bool) -> tuple[Path, str]:
    if name not in DATEIEN:
        raise DreiDFehler(t("unbekannte Datei", "unknown file"), 404)
    pfad = _ordner(auftrag_id, client_id, admin) / "ergebnis" / name
    if not pfad.is_file():
        raise DreiDFehler(t("Ergebnis (noch) nicht vorhanden", "result not available (yet)"), 404)
    return pfad, DATEIEN[name]


def loeschen(auftrag_id: str, client_id: str, admin: bool) -> dict:
    """Delete immediately; if the job is running, the container aborts it and
    cleans up itself afterwards (file "abbrechen")."""
    ordner = _ordner(auftrag_id, client_id, admin)
    if _json(ordner / "status.json").get("status") == "laeuft":
        (ordner / "abbrechen").touch()
        return {"geloescht": False, "abbruch": True}
    shutil.rmtree(ordner, ignore_errors=True)
    return {"geloescht": True}


def aufraeumen() -> None:
    """Retention: delete jobs after FRIST_TAGE (the container does this too;
    here additionally, in case the containers aren't running). Aborted ones immediately."""
    grenze = time.time() - FRIST_TAGE * 86400
    for ordner in AUFTRAEGE.iterdir() if AUFTRAEGE.is_dir() else []:
        if not _ID.fullmatch(ordner.name):
            continue
        st = _json(ordner / "status.json").get("status")
        try:
            mtime = ordner.stat().st_mtime
        except OSError:
            continue
        # Upload aborted: no photo for 15 min (folder unchanged),
        # but still in state "hochladen" -> mark as error, so the
        # job doesn't hang forever (connection gone, page closed). The user
        # simply starts again. (2026-11-19)
        if st == "hochladen" and time.time() - mtime > 15 * 60:
            _schreiben(ordner / "status.json", {"status": "fehler", "schritt": "Upload abgebrochen",
                "fortschritt": 0, "meldung": "Upload wurde unterbrochen (Verbindung abgebrochen). Bitte neu starten.",
                "aktualisiert": _jetzt()})
            continue
        if (mtime < grenze and st != "laeuft") or ((ordner / "abbrechen").exists() and st not in ("laeuft", "wartend")):
            shutil.rmtree(ordner, ignore_errors=True)


def archiv_ordner() -> Path | None:
    """Storage for deliberately saved models: <Archive>/3d-modelle.
    Order: MNEMO_3D_ARCHIV, /srv/mnemo/archive (installer, ADR-0097),
    otherwise the first Archive folder of a data disk (reference system)."""
    if os.environ.get("MNEMO_3D_ARCHIV"):
        return Path(os.environ["MNEMO_3D_ARCHIV"])
    if Path("/srv/mnemo/archive").is_dir():
        return Path("/srv/mnemo/archive/3d-modelle")
    treffer = sorted(glob.glob("/srv/dev-disk-by-*/Archive"))
    return Path(treffer[0]) / "3d-modelle" if treffer else None


def archivieren(auftrag_id: str, client_id: str, admin: bool) -> dict:
    """Copy only the finished model (GLB + OBJ ZIP) to the archive -- never the
    photos. Administrators only: that makes it a deliberate decision of the
    owner that the object belongs to them (own belongings)."""
    if not admin:
        raise DreiDFehler(t("Nur Verwalter können ins Archiv speichern", "only administrators can save to the archive"), 403)
    ordner = _ordner(auftrag_id, client_id, admin)
    ziel_basis = archiv_ordner()
    if ziel_basis is None:
        raise DreiDFehler(t("Kein Archiv-Speicherort gefunden (MNEMO_3D_ARCHIV setzen)", "no archive location found (set MNEMO_3D_ARCHIV)"), 503)
    daten = _json(ordner / "auftrag.json")
    dateien = [ordner / "ergebnis" / n for n in DATEIEN if (ordner / "ergebnis" / n).is_file()]
    if not dateien:
        raise DreiDFehler(t("Kein Ergebnis zum Speichern", "no result to save"), 409)
    slug = re.sub(r"[^a-z0-9]+", "-", daten.get("name", "objekt").lower()
                  .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("-") or "objekt"
    ziel = ziel_basis / f"{datetime.now():%Y-%m-%d}-{slug}-{daten.get('modus')}-{auftrag_id[:6]}"
    ziel.mkdir(parents=True, exist_ok=True)
    for d in dateien:
        shutil.copy2(d, ziel / d.name)
    daten["archiviert"] = str(ziel)
    _schreiben(ordner / "auftrag.json", daten)
    return {"archiviert": str(ziel)}


# --- Short-lived tickets for <model-viewer>/downloads ------------------------
# As with the camera tile (ADR-0117): <model-viewer src=…> and a
# download link cannot send a key header. The page uses the
# key to fetch a ticket (10 min) bound to the owner.
_TICKET_TTL = 600
_tickets: dict[str, tuple[float, str, bool]] = {}


def ticket_neu(client_id: str, admin: bool) -> str:
    jetzt = time.time()
    t = secrets.token_urlsafe(24)
    with _lock:
        for alt in [k for k, v in _tickets.items() if v[0] < jetzt]:
            _tickets.pop(alt, None)
        _tickets[t] = (jetzt + _TICKET_TTL, client_id, admin)
    return t


def ticket_pruefen(t: str) -> tuple[str, bool] | None:
    with _lock:
        eintrag = _tickets.get(t or "")
    if eintrag and eintrag[0] > time.time():
        return eintrag[1], eintrag[2]
    return None
