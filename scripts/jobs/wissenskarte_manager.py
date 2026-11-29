"""Wissenskarte -- Aktionen je Wissensobjekt (ADR-0122).

Duenne Schicht fuer die Dashboard-Seite /wissenskarte.html. Drei Dinge:
  karte()                 die fertige Projektion generated/wissenskarte.json
                          ausliefern (die Seite rechnet nichts live).
  auffrischen(obj_id)     das zugehoerige Quellobjekt neu kuratieren lassen --
                          wie beim bekannten Weg: last_known_checksum der Quelle
                          leeren und die Knowledge-Pipeline anstossen. Nicht
                          blockierend; Rueckmeldung "angestossen".
  vergessen(obj_id)       das Wissensobjekt VOLLSTAENDIG entfernen: Qdrant-
                          Punkte (collection + Filter knowledge_object_id),
                          Objekt-Datei unter knowledge/<sammlung>/, und die
                          Quelle in der Registry auf inaktiv setzen, damit die
                          Pipeline/Nachtschicht sie nicht gleich wieder einliest.
                          Endgueltig. Nur Admin, in der Oberflaeche mit
                          Bestaetigungsdialog. Knapp protokolliert (ohne Inhalte).
  privat_setzen(obj_id, privat)
                          Objekt ausdruecklich privat oder oeffentlich markieren
                          (ADR-0127): Tag "privat" bzw. "oeffentlich" in Objekt,
                          Quelle und Qdrant-Payload -- dieselbe Regel wie
                          rag.core.is_private() und scripts/privat-sync.py.

Objekt <-> Qdrant <-> Quelle:
  - Wissensobjekt   knowledge/<sammlung>/<id>.json  (id, sammlung, chunks, ...)
  - Qdrant          Sammlung == <sammlung>; je Chunk ein Punkt; jeder Punkt
                    traegt die Payload knowledge_object_id == <id>.
  - Quelle          knowledge/sources/<source_id>.json; verknuepft ueber das
                    Feld last_wissensobjekt_id == <id> (real 1:1).

Die Job API (root) setzt per configure() den Pipeline-Ausloeser und den
Dienstnutzer -- genau wie bei wissen_manager, damit dieser Modul testbar und
unabhaengig von der HTTP-Schicht bleibt.
"""
from __future__ import annotations

# --- Abschnitt: Importe und Pfade --------------------------------------------
import json
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"
KARTE_JSON = REPO_ROOT / "generated" / "wissenskarte.json"
PROTOKOLL = REPO_ROOT / "generated" / "reports" / "wissenskarte-vergessen.log"

# rag.core ist die eine Quelle der Wahrheit fuer QDRANT_URL und die Liste der
# Sammlungen. scripts/ auf den Pfad legen, damit der Import auch aus scripts/jobs
# heraus funktioniert (die Job API ergaenzt den Pfad nicht selbst).
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
from rag import core  # noqa: E402

_trigger = None            # von der Job API gesetzt: () -> Path (Pipeline-Log)
_service_user = None


class WissenskarteError(Exception):
    """Fachlicher Fehler mit nutzerlesbarer Meldung (-> HTTP 400)."""


def configure(trigger, service_user) -> None:
    """Von der Job API beim Start aufgerufen (siehe wissen_manager.configure)."""
    global _trigger, _service_user
    _trigger, _service_user = trigger, service_user


# --- Abschnitt: Hilfen -------------------------------------------------------
def _objekt_datei(obj_id: str) -> Path | None:
    """Pfad der Objekt-Datei ueber alle Sammlungen suchen (oder None)."""
    for sammlung in core.SAMMLUNGEN:
        p = KNOWLEDGE_DIR / sammlung / f"{obj_id}.json"
        if p.is_file():
            return p
    return None


def _quelle_zu_objekt(obj_id: str) -> Path | None:
    """Quelle finden, deren last_wissensobjekt_id auf dieses Objekt zeigt."""
    if not SOURCES_DIR.is_dir():
        return None
    for f in SOURCES_DIR.glob("*.json"):
        try:
            s = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if s.get("last_wissensobjekt_id") == obj_id:
            return f
    return None


def _schreiben_atomar(pfad: Path, obj: dict) -> None:
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(pfad)


def _aus_karte_entfernen(obj_id: str) -> None:
    """Das vergessene Objekt sofort aus der ausgelieferten Karte nehmen, damit
    ein Neuladen der Seite es nicht mehr zeigt (die vollstaendige Neuberechnung
    macht ohnehin die Nachtschicht). Best effort -- fehlt die Karte, egal."""
    if not KARTE_JSON.exists():
        return
    try:
        karte = json.loads(KARTE_JSON.read_text())
    except (OSError, json.JSONDecodeError):
        return
    vorher = len(karte.get("objekte", []))
    karte["objekte"] = [o for o in karte.get("objekte", []) if o.get("id") != obj_id]
    if len(karte["objekte"]) != vorher:
        karte["anzahl"] = len(karte["objekte"])
        tmp = KARTE_JSON.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(karte, ensure_ascii=False, separators=(",", ":")))
        tmp.replace(KARTE_JSON)


def _karte_eintrag_aendern(obj_id: str, felder: dict) -> None:
    """Felder eines Objekts in der ausgelieferten Karte sofort nachziehen, damit
    die Liste nach dem Neuladen den neuen Stand zeigt (sonst erst nach der
    naechsten Nachtschicht). Best effort wie _aus_karte_entfernen()."""
    if not KARTE_JSON.exists():
        return
    try:
        karte = json.loads(KARTE_JSON.read_text())
    except (OSError, json.JSONDecodeError):
        return
    for o in karte.get("objekte", []):
        if o.get("id") == obj_id:
            o.update(felder)
            tmp = KARTE_JSON.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(karte, ensure_ascii=False, separators=(",", ":")))
            tmp.replace(KARTE_JSON)
            return


def _protokoll(eintrag: dict) -> None:
    """Knapp protokollieren -- bewusst OHNE Inhalte (keine Titel/Texte), nur IDs
    und Zahlen. Datei liegt unter generated/ (gitignored)."""
    try:
        PROTOKOLL.parent.mkdir(parents=True, exist_ok=True)
        with PROTOKOLL.open("a") as fh:
            fh.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    except OSError:
        pass


# --- Abschnitt: Karte ausliefern ---------------------------------------------
def karte() -> dict:
    """Die fertige Projektion zurueckgeben. Fehlt sie (Index/Projektion noch nie
    gelaufen), eine leere, gueltige Struktur mit Hinweis statt eines Fehlers."""
    if not KARTE_JSON.exists():
        return {"schema_version": 1, "erzeugt": None, "methode": None, "anzahl": 0,
                "themen": [], "objekte": [],
                "hinweis": "Karte noch nicht erzeugt -- laeuft naechste Nachtschicht."}
    try:
        return json.loads(KARTE_JSON.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise WissenskarteError(f"Karte nicht lesbar: {exc}") from exc


# --- Abschnitt: Auffrischen (Re-Kuratierung anstossen) -----------------------
def auffrischen(obj_id: str) -> dict:
    """Quellobjekt neu kuratieren lassen: last_known_checksum der verknuepften
    Quelle leeren -> die Pipeline sieht sie als "offen" an und arbeitet sie beim
    naechsten Lauf neu durch; danach zieht der Qdrant-Index nach. Nicht
    blockierend (Pipeline laeuft als eigene systemd-Unit)."""
    if not obj_id or not _objekt_datei(obj_id):
        raise WissenskarteError("unbekanntes Wissensobjekt")
    quelle_pfad = _quelle_zu_objekt(obj_id)
    if not quelle_pfad:
        raise WissenskarteError("keine verknuepfte Quelle -- dieses Objekt kann nicht neu kuratiert werden")

    quelle = json.loads(quelle_pfad.read_text())
    # Pruefsumme leeren (Standardweg, wie knowledge-pipeline-run.sh ihn erkennt)
    # und einen alten Fehler zuruecksetzen, damit die Quelle frisch versucht wird.
    quelle["last_known_checksum"] = None
    quelle["last_error"] = None
    if not quelle.get("active", True):
        quelle["active"] = True             # wieder aktiv, sonst wird sie nicht abgearbeitet
    _schreiben_atomar(quelle_pfad, quelle)

    log_pfad = None
    if _trigger is not None:
        log_pfad = _trigger()               # Knowledge Pipeline + Qdrant-Index im Hintergrund
    _protokoll({"aktion": "auffrischen", "wissensobjekt_id": obj_id,
                "quelle": quelle.get("id"), "zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return {
        "status": "angestossen",
        "wissensobjekt_id": obj_id,
        "quelle": quelle.get("id"),
        "meldung": "Neukuratierung angestossen -- laeuft im Hintergrund (Pipeline + Index).",
        "log_file": str(log_pfad.relative_to(REPO_ROOT)) if log_pfad else None,
    }


# --- Abschnitt: Vergessen (vollstaendig und endgueltig) ----------------------
def vergessen(obj_id: str) -> dict:
    """Wissensobjekt VOLLSTAENDIG entfernen. Reihenfolge bewusst:
       1. Qdrant-Punkte loeschen (Filter knowledge_object_id in der Sammlung),
       2. Objekt-Datei loeschen,
       3. Quelle auf inaktiv setzen (Pipeline/Nachtschicht liest sie nicht
          wieder ein -- 'offen' braucht active==true).
       Endgueltig; es gibt kein Wiederherstellen des geloeschten Objekts."""
    datei = _objekt_datei(obj_id)
    if not obj_id or not datei:
        raise WissenskarteError("unbekanntes Wissensobjekt")

    obj = json.loads(datei.read_text())
    sammlung = obj.get("sammlung") or datei.parent.name
    privat = core.is_private(obj)

    # 1) Qdrant-Punkte dieses Objekts loeschen (alle Chunks auf einmal).
    punkte_geloescht = False
    try:
        r = requests.post(
            f"{core.QDRANT_URL}/collections/{sammlung}/points/delete",
            json={"filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]}},
            timeout=30,
        )
        r.raise_for_status()
        punkte_geloescht = True
    except requests.exceptions.RequestException as exc:
        # Hart abbrechen: sonst bliebe der Index inkonsistent (Punkte ohne Datei).
        raise WissenskarteError(f"Qdrant-Punkte konnten nicht geloescht werden: {exc}") from exc

    # 2) Objekt-Datei loeschen.
    try:
        datei.unlink()
    except OSError as exc:
        raise WissenskarteError(f"Objekt-Datei konnte nicht geloescht werden: {exc}") from exc

    # 3) Quelle (falls vorhanden) auf inaktiv setzen.
    quelle_id = None
    quelle_pfad = _quelle_zu_objekt(obj_id)
    if quelle_pfad:
        quelle = json.loads(quelle_pfad.read_text())
        quelle_id = quelle.get("id")
        quelle["active"] = False
        quelle["last_error"] = "vergessen ueber Wissenskarte (ADR-0122)"
        _schreiben_atomar(quelle_pfad, quelle)

    # Sofort aus der ausgelieferten Karte nehmen + protokollieren (ohne Inhalte).
    _aus_karte_entfernen(obj_id)
    _protokoll({"aktion": "vergessen", "wissensobjekt_id": obj_id, "sammlung": sammlung,
                "privat": privat, "quelle": quelle_id, "qdrant_geloescht": punkte_geloescht,
                "zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return {
        "status": "vergessen",
        "wissensobjekt_id": obj_id,
        "sammlung": sammlung,
        "qdrant_geloescht": punkte_geloescht,
        "quelle_inaktiv": quelle_id,
        "meldung": "Wissensobjekt vollstaendig entfernt (Datei + Qdrant); Quelle inaktiv gesetzt.",
    }


# --- Abschnitt: Privat / oeffentlich markieren (ADR-0127) --------------------
def _tags_mit_merker(tags: list, privat: bool) -> list:
    """Beide Merker entfernen und genau einen setzen. Ausdruecklich
    "oeffentlich" statt nur "privat" wegzunehmen ist noetig, weil ein privates
    THEMA das Objekt sonst ueber privat-sync.py gleich wieder privat machen
    wuerde (ADR-0106: "oeffentlich" gewinnt gegen das Thema)."""
    rest = [t for t in (tags or []) if t not in (core.PRIVATE_TAG, core.PUBLIC_TAG)]
    return rest + [core.PRIVATE_TAG if privat else core.PUBLIC_TAG]


def privat_setzen(obj_id: str, privat: bool) -> dict:
    """Objekt privat oder oeffentlich markieren. Reihenfolge wie bei vergessen():
    zuerst Qdrant (sonst wuerde die Suche ein privat gemeintes Objekt weiter
    oeffentlich ausliefern), dann Objekt-Datei und Quelle (die Quelle, damit
    ein spaeteres Auffrischen den Merker behaelt)."""
    datei = _objekt_datei(obj_id)
    if not obj_id or not datei:
        raise WissenskarteError("unbekanntes Wissensobjekt")
    obj = json.loads(datei.read_text())
    sammlung = obj.get("sammlung") or datei.parent.name
    tags = _tags_mit_merker(obj.get("tags"), privat)

    # 1) Qdrant-Payload aller Chunks: "privat" ist die Grundlage des
    #    Suchfilters, "tags" die zweite Verteidigungslinie (core._hit_is_private).
    try:
        r = requests.post(
            f"{core.QDRANT_URL}/collections/{sammlung}/points/payload",
            json={"payload": {"privat": privat, "tags": tags},
                  "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]}},
            timeout=30,
        )
        r.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise WissenskarteError(f"Qdrant konnte nicht aktualisiert werden: {exc}") from exc

    # 2) Objekt-Datei und 3) verknuepfte Quelle.
    obj["tags"] = tags
    _schreiben_atomar(datei, obj)
    quelle_pfad = _quelle_zu_objekt(obj_id)
    if quelle_pfad:
        quelle = json.loads(quelle_pfad.read_text())
        quelle["tags"] = _tags_mit_merker(quelle.get("tags"), privat)
        _schreiben_atomar(quelle_pfad, quelle)

    _karte_eintrag_aendern(obj_id, {"privat": privat})
    _protokoll({"aktion": "privat" if privat else "oeffentlich", "wissensobjekt_id": obj_id,
                "sammlung": sammlung, "zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return {"status": "gesetzt", "wissensobjekt_id": obj_id, "privat": privat,
            "meldung": "Als privat markiert." if privat else "Als öffentlich markiert."}
