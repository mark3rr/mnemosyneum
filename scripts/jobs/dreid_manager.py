# =============================================================================
# Mnemosyneum -- 3D aus Fotos: Aufträge annehmen und ausliefern (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : scripts/jobs/dreid_manager.py
# Aufruf  : von scripts/jobs/job_api.py (Endpunkte /v1/3d…, Seite /3d)
# Gegenstück: services/ki/3d-aus-fotos/worker/dreid_worker.py (Container)
#
# Zweck: Die Job-API nimmt Fotos entgegen und legt daraus einen Auftrag im
# abgekapselten Arbeitsbereich an; die Container (ohne Netz) rechnen und
# legen das Ergebnis daneben. Dieses Modul kennt nur Dateien -- es spricht
# mit den Containern über keinen Port.
#
#   ${MNEMO_3D_DIR:-/var/lib/mnemo-3d}/auftraege/<id>/
#       auftrag.json   Modus, Name, Besitzer (Job-API-Client), Zeitpunkt
#       status.json    hochladen -> wartend -> laeuft -> fertig|fehler|abgebrochen
#       fotos/         Rohdaten (löscht der Container nach der Berechnung)
#       ergebnis/      modell.glb, modell.obj.zip
#
# Fremddaten-Regel (AGENTS.md): Fotos landen NUR hier -- außerhalb des Repos,
# außerhalb aller Backup-Jobs, nicht in Wissensbasis/Suche. Dateien gehören
# dem unprivilegierten Benutzer mnemo-3d (UID 64030), Ordner 0700. Grenzen
# für Größe, Anzahl und Format schützen Platte und Container. Einziger Weg
# aus dem Arbeitsbereich: "Im Archiv ablegen" -- nur das fertige Modell,
# nie die Fotos, nur für Verwalter, bewusst per Knopf (siehe ADR-0119).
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

# --- Konfiguration -----------------------------------------------------------
BASIS = Path(os.environ.get("MNEMO_3D_DIR", "/var/lib/mnemo-3d"))
AUFTRAEGE = BASIS / "auftraege"
DIENST_UID = DIENST_GID = 64030          # = user: in compose/ki/3d-aus-fotos.yml

MAX_FOTO_BYTES = 25 * 1024 ** 2          # Handyfotos sind 2-8 MB; 25 MB deckt auch PNG ab
MAX_FOTOS = {"schnell": 4, "genau": 80}
MIN_FOTOS = {"schnell": 1, "genau": 8}
MAX_OFFEN_JE_NUTZER = 6                  # gleichzeitig vorhandene Aufträge je Zugang
MIN_FREI_BYTES = 5 * 1024 ** 3           # Platte nie randvoll schreiben
FRIST_TAGE = 7                           # wie DREID_FRIST_TAGE im Container
LEBENSZEICHEN_S = 60                     # Container gilt als "läuft", wenn so frisch

# Dateikennungen ("magic bytes") der erlaubten Formate. HEIC (iPhone) ist
# nicht dabei: Safari wandelt beim Hochladen über <input accept="image/jpeg">
# selbst in JPEG um; HEIC zu dekodieren bräuchte weitere Bibliotheken.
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


# --- Dienstzustand -----------------------------------------------------------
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


# --- Aufträge: Zugriff und Liste ---------------------------------------------
def _ordner(auftrag_id: str, client_id: str, admin: bool) -> Path:
    """Auftragsordner mit Besitzprüfung (fremde Aufträge = 404, nicht 403,
    damit man nicht herausfinden kann, ob eine Kennung existiert)."""
    if not _ID.fullmatch(auftrag_id or ""):
        raise DreiDFehler("unbekannter Auftrag", 404)
    ordner = AUFTRAEGE / auftrag_id
    daten = _json(ordner / "auftrag.json")
    if not daten or (not admin and daten.get("besitzer") != client_id):
        raise DreiDFehler("unbekannter Auftrag", 404)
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
                out.append(_zusammenfassung(ordner))
    return sorted(out, key=lambda a: a.get("erstellt") or "", reverse=True)


def status(auftrag_id: str, client_id: str, admin: bool) -> dict:
    return _zusammenfassung(_ordner(auftrag_id, client_id, admin))


# --- Aufträge: anlegen, Fotos, starten ---------------------------------------
def anlegen(client_id: str, modus: str, name: str) -> dict:
    if not eingerichtet():
        raise DreiDFehler("3D aus Fotos ist nicht eingerichtet (scripts/3d-aus-fotos/einrichten.sh)", 503)
    if modus not in MAX_FOTOS:
        raise DreiDFehler("Modus muss 'schnell' oder 'genau' sein")
    if shutil.disk_usage(AUFTRAEGE).free < MIN_FREI_BYTES:
        raise DreiDFehler("Zu wenig freier Speicher auf dem Server", 507)
    with _lock:
        eigene = [a for a in liste(client_id, False)]
        if len(eigene) >= MAX_OFFEN_JE_NUTZER:
            raise DreiDFehler(f"Höchstens {MAX_OFFEN_JE_NUTZER} Aufträge gleichzeitig -- bitte alte löschen", 429)
        auftrag_id = secrets.token_hex(16)
        ordner = AUFTRAEGE / auftrag_id
        ordner.mkdir(mode=0o700)
        _dem_dienst_geben(ordner, 0o700)
        (ordner / "fotos").mkdir(mode=0o700)
        _dem_dienst_geben(ordner / "fotos", 0o700)
        # Name nur als Anzeige -- Steuerzeichen/Pfadteile raus, kurz halten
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
        raise DreiDFehler("Auftrag läuft schon -- keine weiteren Fotos möglich", 409)
    daten = _json(ordner / "auftrag.json")
    if laenge <= 0:
        raise DreiDFehler("leere Datei", 411)
    if laenge > MAX_FOTO_BYTES:
        raise DreiDFehler(f"Foto größer als {MAX_FOTO_BYTES // 1024 ** 2} MB", 413)
    if daten.get("fotos", 0) >= MAX_FOTOS[daten["modus"]]:
        raise DreiDFehler(f"Höchstens {MAX_FOTOS[daten['modus']]} Fotos für dieses Verfahren", 413)
    kopf = lesen(min(16, laenge))
    endung = next((e for k, e in _KENNUNGEN if kopf.startswith(k)), None)
    if kopf[:4] == b"RIFF" and kopf[8:12] == b"WEBP":
        endung = "webp"
    if not endung:
        # Rest trotzdem abnehmen und verwerfen, sonst hängt die Verbindung (Keep-Alive)
        rest = laenge - len(kopf)
        while rest > 0:
            block = lesen(min(1024 * 1024, rest))
            if not block:
                break
            rest -= len(block)
        raise DreiDFehler("Nur JPEG, PNG oder WebP", 415)
    # Nummer nur KURZ unter der Sperre reservieren, dann OHNE Sperre schreiben.
    # Früher lief der ganze (langsame) Upload unter _lock -- ein hängender oder
    # abbrechender Upload blockierte damit alle anderen 3D-Vorgänge, auch die
    # Fortschritts-Abfrage der Seite (sah aus wie "Oberfläche hängt", 19.11.2026).
    with _lock:
        d = _json(ordner / "auftrag.json")
        if d.get("fotos", 0) >= MAX_FOTOS[d["modus"]]:
            raise DreiDFehler(f"Höchstens {MAX_FOTOS[d['modus']]} Fotos für dieses Verfahren", 413)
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
            raise DreiDFehler("Upload abgebrochen -- bitte erneut versuchen")
        _dem_dienst_geben(datei, 0o600)
    except Exception:
        # Reservierung zurücknehmen, damit die Zählung stimmt und der Platz frei wird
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
        raise DreiDFehler("Auftrag wurde schon gestartet", 409)
    if daten.get("fotos", 0) < MIN_FOTOS[daten["modus"]]:
        raise DreiDFehler(f"Mindestens {MIN_FOTOS[daten['modus']]} Fotos nötig", 400)
    _schreiben(ordner / "status.json", {"status": "wartend", "schritt": "wartet auf den Dienst",
                                        "fortschritt": 0, "gestartet": _jetzt(), "aktualisiert": _jetzt()})
    return status(auftrag_id, client_id, admin)


# --- Ergebnisse, Löschen, Archiv ---------------------------------------------
DATEIEN = {"modell.glb": "model/gltf-binary", "modell.obj.zip": "application/zip"}


def datei(auftrag_id: str, name: str, client_id: str, admin: bool) -> tuple[Path, str]:
    if name not in DATEIEN:
        raise DreiDFehler("unbekannte Datei", 404)
    pfad = _ordner(auftrag_id, client_id, admin) / "ergebnis" / name
    if not pfad.is_file():
        raise DreiDFehler("Ergebnis (noch) nicht vorhanden", 404)
    return pfad, DATEIEN[name]


def loeschen(auftrag_id: str, client_id: str, admin: bool) -> dict:
    """Sofort löschen; läuft der Auftrag, bricht der Container ihn ab und
    räumt danach selbst auf (Datei "abbrechen")."""
    ordner = _ordner(auftrag_id, client_id, admin)
    if _json(ordner / "status.json").get("status") == "laeuft":
        (ordner / "abbrechen").touch()
        return {"geloescht": False, "abbruch": True}
    shutil.rmtree(ordner, ignore_errors=True)
    return {"geloescht": True}


def aufraeumen() -> None:
    """Frist: Aufträge nach FRIST_TAGE löschen (macht auch der Container;
    hier zusätzlich, falls die Container nicht laufen). Abgebrochene sofort."""
    grenze = time.time() - FRIST_TAGE * 86400
    for ordner in AUFTRAEGE.iterdir() if AUFTRAEGE.is_dir() else []:
        if not _ID.fullmatch(ordner.name):
            continue
        st = _json(ordner / "status.json").get("status")
        try:
            mtime = ordner.stat().st_mtime
        except OSError:
            continue
        # Upload abgebrochen: seit 15 min kein Foto mehr (Ordner unverändert),
        # aber noch im Zustand "hochladen" -> als Fehler markieren, damit der
        # Auftrag nicht ewig hängt (Verbindung weg, Seite zu). Der Nutzer
        # startet dann einfach neu. (19.11.2026)
        if st == "hochladen" and time.time() - mtime > 15 * 60:
            _schreiben(ordner / "status.json", {"status": "fehler", "schritt": "Upload abgebrochen",
                "fortschritt": 0, "meldung": "Upload wurde unterbrochen (Verbindung abgebrochen). Bitte neu starten.",
                "aktualisiert": _jetzt()})
            continue
        if (mtime < grenze and st != "laeuft") or ((ordner / "abbrechen").exists() and st not in ("laeuft", "wartend")):
            shutil.rmtree(ordner, ignore_errors=True)


def archiv_ordner() -> Path | None:
    """Ablage für bewusst gespeicherte Modelle: <Archive>/3d-modelle.
    Reihenfolge: MNEMO_3D_ARCHIV, /srv/mnemo/archive (Installer, ADR-0097),
    sonst der erste Archive-Ordner einer Datenplatte (Referenzsystem)."""
    if os.environ.get("MNEMO_3D_ARCHIV"):
        return Path(os.environ["MNEMO_3D_ARCHIV"])
    if Path("/srv/mnemo/archive").is_dir():
        return Path("/srv/mnemo/archive/3d-modelle")
    treffer = sorted(glob.glob("/srv/dev-disk-by-*/Archive"))
    return Path(treffer[0]) / "3d-modelle" if treffer else None


def archivieren(auftrag_id: str, client_id: str, admin: bool) -> dict:
    """Nur das fertige Modell (GLB + OBJ-ZIP) ins Archiv kopieren -- nie die
    Fotos. Nur Verwalter: damit ist es eine bewusste Entscheidung des
    Eigentümers, dass das Objekt ihm gehört (eigene Gegenstände)."""
    if not admin:
        raise DreiDFehler("Nur Verwalter können ins Archiv speichern", 403)
    ordner = _ordner(auftrag_id, client_id, admin)
    ziel_basis = archiv_ordner()
    if ziel_basis is None:
        raise DreiDFehler("Kein Archiv-Speicherort gefunden (MNEMO_3D_ARCHIV setzen)", 503)
    daten = _json(ordner / "auftrag.json")
    dateien = [ordner / "ergebnis" / n for n in DATEIEN if (ordner / "ergebnis" / n).is_file()]
    if not dateien:
        raise DreiDFehler("Kein Ergebnis zum Speichern", 409)
    slug = re.sub(r"[^a-z0-9]+", "-", daten.get("name", "objekt").lower()
                  .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("-") or "objekt"
    ziel = ziel_basis / f"{datetime.now():%Y-%m-%d}-{slug}-{daten.get('modus')}-{auftrag_id[:6]}"
    ziel.mkdir(parents=True, exist_ok=True)
    for d in dateien:
        shutil.copy2(d, ziel / d.name)
    daten["archiviert"] = str(ziel)
    _schreiben(ordner / "auftrag.json", daten)
    return {"archiviert": str(ziel)}


# --- Kurzlebige Tickets für <model-viewer>/Downloads -------------------------
# Wie bei der Kamera-Kachel (ADR-0117): <model-viewer src=…> und ein
# Download-Link können keinen Schlüssel-Header senden. Die Seite holt mit dem
# Schlüssel ein Ticket (10 min), das an den Besitzer gebunden ist.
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
