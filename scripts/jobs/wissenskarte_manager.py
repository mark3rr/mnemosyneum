"""Knowledge map -- actions per knowledge object (ADR-0122).

Thin layer for the dashboard page /wissenskarte.html. Four things:
  karte()                 deliver the finished projection generated/wissenskarte.json
                          (the page computes nothing live).
  auffrischen(obj_id)     have the related source object re-curated --
                          the familiar way: clear the source's last_known_checksum
                          and trigger the knowledge pipeline. Non-
                          blocking; response "angestossen".
  vergessen(obj_id)       remove the knowledge object COMPLETELY: Qdrant
                          points (collection + filter knowledge_object_id),
                          the object file under knowledge/<sammlung>/, and set the
                          source in the registry to inactive, so the
                          pipeline/night shift doesn't ingest it again right away.
                          Permanent. Admin only, in the UI with a
                          confirmation dialog. Logged briefly (without content).
  privat_setzen(obj_id, privat)
                          explicitly mark the object private or public
                          (ADR-0127): tag "privat" or "oeffentlich" in object,
                          source and Qdrant payload -- the same rule as
                          rag.core.is_private() and scripts/privat-sync.py.

Object <-> Qdrant <-> source:
  - knowledge obj   knowledge/<sammlung>/<id>.json  (id, sammlung, chunks, ...)
  - Qdrant          collection == <sammlung>; one point per chunk; every point
                    carries the payload knowledge_object_id == <id>.
  - source          knowledge/sources/<source_id>.json; linked via the
                    field last_wissensobjekt_id == <id> (in practice 1:1).

The Job API (root) sets the pipeline trigger and the service user via
configure() -- just like for wissen_manager, so this module stays testable and
independent of the HTTP layer.
"""
from __future__ import annotations

# --- Section: imports and paths ----------------------------------------------
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"
KARTE_JSON = REPO_ROOT / "generated" / "wissenskarte.json"
PROTOKOLL = REPO_ROOT / "generated" / "reports" / "wissenskarte-vergessen.log"

# rag.core is the single source of truth for QDRANT_URL and the list of
# collections. Put scripts/ on the path so the import also works from
# scripts/jobs (the Job API doesn't extend the path itself).
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
from rag import core  # noqa: E402

from sprache import t  # ADR-0149: messages German/English per request

_trigger = None            # set by the Job API: () -> Path (pipeline log)
_service_user = None


class WissenskarteError(Exception):
    """Fachlicher Fehler mit nutzerlesbarer Meldung (-> HTTP 400)."""


def configure(trigger, service_user) -> None:
    """Called by the Job API at start (see wissen_manager.configure)."""
    global _trigger, _service_user
    _trigger, _service_user = trigger, service_user


# --- Section: helpers --------------------------------------------------------
def _objekt_datei(obj_id: str) -> Path | None:
    """Find the object file's path across all collections (or None)."""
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
    """Remove the forgotten object from the delivered map immediately, so
    reloading the page no longer shows it (the night shift does the full
    recomputation anyway). Best effort -- if the map is missing, never mind."""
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
    """Update an object's fields in the delivered map immediately, so
    the list shows the new state after reloading (otherwise only after the
    next night shift). Best effort like _aus_karte_entfernen()."""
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
    """Log briefly -- deliberately WITHOUT content (no titles/texts), only IDs
    and numbers. The file lives under generated/ (gitignored)."""
    try:
        PROTOKOLL.parent.mkdir(parents=True, exist_ok=True)
        with PROTOKOLL.open("a") as fh:
            fh.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    except OSError:
        pass


# --- Section: deliver the map ------------------------------------------------
def karte() -> dict:
    """Return the finished projection. If it is missing (index/projection never
    ran), an empty, valid structure with a hint instead of an error."""
    if not KARTE_JSON.exists():
        return {"schema_version": 1, "erzeugt": None, "methode": None, "anzahl": 0,
                "themen": [], "objekte": [],
                "hinweis": t("Karte noch nicht erzeugt -- laeuft naechste Nachtschicht.", "map not created yet -- runs in the next night shift.")}
    try:
        return json.loads(KARTE_JSON.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise WissenskarteError(t(f"Karte nicht lesbar: {exc}", f"map not readable: {exc}")) from exc


# --- Section: refresh (trigger re-curation) ----------------------------------
def auffrischen(obj_id: str) -> dict:
    """Have the source object re-curated: clear the linked source's
    last_known_checksum -> the pipeline sees it as "open" and processes it again
    on the next run; the Qdrant index follows afterwards. Non-
    blocking (the pipeline runs as its own systemd unit)."""
    if not obj_id or not _objekt_datei(obj_id):
        raise WissenskarteError(t("unbekanntes Wissensobjekt", "unknown knowledge object"))
    quelle_pfad = _quelle_zu_objekt(obj_id)
    if not quelle_pfad:
        raise WissenskarteError(t("keine verknuepfte Quelle -- dieses Objekt kann nicht neu kuratiert werden", "no linked source -- this object can't be curated again"))

    quelle = json.loads(quelle_pfad.read_text())
    # Clear the checksum (the standard way, as knowledge-pipeline-run.sh detects it)
    # and reset an old error, so the source is tried afresh.
    quelle["last_known_checksum"] = None
    quelle["last_error"] = None
    if not quelle.get("active", True):
        quelle["active"] = True             # active again, otherwise it isn't processed
    _schreiben_atomar(quelle_pfad, quelle)

    log_pfad = None
    if _trigger is not None:
        log_pfad = _trigger()               # knowledge pipeline + Qdrant index in the background
    _protokoll({"aktion": "auffrischen", "wissensobjekt_id": obj_id,
                "quelle": quelle.get("id"), "zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return {
        "status": "angestossen",
        "wissensobjekt_id": obj_id,
        "quelle": quelle.get("id"),
        "meldung": t("Neukuratierung angestossen -- laeuft im Hintergrund (Pipeline + Index).", "re-curation started -- runs in the background (pipeline + index)."),
        "log_file": str(log_pfad.relative_to(REPO_ROOT)) if log_pfad else None,
    }


# --- Section: forget (complete and permanent) --------------------------------
def vergessen(obj_id: str) -> dict:
    """Remove the knowledge object COMPLETELY. Order is deliberate:
       1. delete Qdrant points (filter knowledge_object_id in the collection),
       2. delete the object file,
       3. set the source to inactive (pipeline/night shift doesn't ingest it
          again -- 'offen' needs active==true).
       Permanent; the deleted object cannot be restored."""
    datei = _objekt_datei(obj_id)
    if not obj_id or not datei:
        raise WissenskarteError(t("unbekanntes Wissensobjekt", "unknown knowledge object"))

    obj = json.loads(datei.read_text())
    sammlung = obj.get("sammlung") or datei.parent.name
    privat = core.is_private(obj)

    # 1) Delete this object's Qdrant points (all chunks at once).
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
        # Abort hard: otherwise the index would be inconsistent (points without a file).
        raise WissenskarteError(t(f"Qdrant-Punkte konnten nicht geloescht werden: {exc}", f"Qdrant points could not be deleted: {exc}")) from exc

    # 2) Delete the object file.
    try:
        datei.unlink()
    except OSError as exc:
        raise WissenskarteError(t(f"Objekt-Datei konnte nicht geloescht werden: {exc}", f"object file could not be deleted: {exc}")) from exc

    # 3) Keep the source inactive. Use the same event time for the registry
    # record (ADR-0016) and the content-free action log (ADR-0122).
    forgotten_at = datetime.now().astimezone().isoformat(timespec="seconds")
    quelle_id = None
    quelle_pfad = _quelle_zu_objekt(obj_id)
    if quelle_pfad:
        quelle = json.loads(quelle_pfad.read_text())
        quelle_id = quelle.get("id")
        quelle["active"] = False
        quelle["last_error"] = {"message": "vergessen ueber Wissenskarte (ADR-0122)",
                                "occurred_at": forgotten_at}
        _schreiben_atomar(quelle_pfad, quelle)

    # Remove from the delivered map immediately + log (without content).
    _aus_karte_entfernen(obj_id)
    _protokoll({"aktion": "vergessen", "wissensobjekt_id": obj_id, "sammlung": sammlung,
                "privat": privat, "quelle": quelle_id, "qdrant_geloescht": punkte_geloescht,
                "zeit": forgotten_at})
    return {
        "status": "vergessen",
        "wissensobjekt_id": obj_id,
        "sammlung": sammlung,
        "qdrant_geloescht": punkte_geloescht,
        "quelle_inaktiv": quelle_id,
        "meldung": t("Wissensobjekt vollstaendig entfernt (Datei + Qdrant); Quelle inaktiv gesetzt.", "knowledge object removed completely (file + Qdrant); source set inactive."),
    }


# --- Section: mark private / public (ADR-0127) -------------------------------
def _tags_mit_merker(tags: list, privat: bool) -> list:
    """Remove both markers and set exactly one. Explicitly setting
    "oeffentlich" instead of just removing "privat" is needed, because a private
    TOPIC would otherwise make the object private again via privat-sync.py
    (ADR-0106: "oeffentlich" wins over the topic)."""
    rest = [t for t in (tags or []) if t not in (core.PRIVATE_TAG, core.PUBLIC_TAG)]
    return rest + [core.PRIVATE_TAG if privat else core.PUBLIC_TAG]


def privat_setzen(obj_id: str, privat: bool) -> dict:
    """Mark an object private or public. Same order as vergessen():
    Qdrant first (otherwise search would keep delivering an object meant to be private
    publicly), then the object file and the source (the source, so that
    a later refresh keeps the marker)."""
    datei = _objekt_datei(obj_id)
    if not obj_id or not datei:
        raise WissenskarteError(t("unbekanntes Wissensobjekt", "unknown knowledge object"))
    obj = json.loads(datei.read_text())
    sammlung = obj.get("sammlung") or datei.parent.name
    tags = _tags_mit_merker(obj.get("tags"), privat)

    # 1) Qdrant payload of all chunks: "privat" is the basis of the
    #    search filter, "tags" the second line of defense (core._hit_is_private).
    try:
        r = requests.post(
            f"{core.QDRANT_URL}/collections/{sammlung}/points/payload",
            json={"payload": {"privat": privat, "tags": tags},
                  "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]}},
            timeout=30,
        )
        r.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise WissenskarteError(t(f"Qdrant konnte nicht aktualisiert werden: {exc}", f"Qdrant could not be updated: {exc}")) from exc

    # 2) Object file and 3) linked source.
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
            "meldung": t("Als privat markiert.", "marked as private.") if privat else t("Als öffentlich markiert.", "marked as public.")}
