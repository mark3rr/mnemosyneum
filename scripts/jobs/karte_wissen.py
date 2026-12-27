#!/usr/bin/env python3
# =============================================================================
# karte_wissen.py -- put the map's places and routes into the knowledge base,
# as PRIVATE knowledge (ADR-0177, uses ADR-0106/0140)
# -----------------------------------------------------------------------------
# Triggered by the map's button "Ins Wissen übernehmen" (POST /v1/karte/wissen,
# which starts this as a transient unit). For every saved place/route it writes
# a short knowledge object + its document and indexes them, so the chat can find
# them ("Welche Orte habe ich in X gespeichert?").
#
# PRIVATE on purpose: the objects belong to the private topic "karte-orte" (tag
# "privat"), so core.is_private() marks them private, the chat shows them only to
# the owner, and privat-git.py keeps the objects AND their documents out of git
# and the installation package -- a home address never leaks.
#
# Idempotent: every run first removes the previously generated karte objects/docs
# (prefix "karte-") and regenerates from the current map data, then runs
# privat-sync.py, privat-git.py and the indexer. Push when done.
#
# Usage (root): karte_wissen.py
# =============================================================================
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KARTE_DATEI = REPO / "config" / "mnemo" / "karte" / "daten.json"
KNOWLEDGE = REPO / "knowledge"
SAMMLUNG = "general"
OBJ_DIR = KNOWLEDGE / SAMMLUNG
DOC_DIR = REPO / "docs" / "privat" / "karte"          # private; privat-git.py excludes it from git
TOPIC = "karte-orte"
PRAEFIX = "karte-"
STATUS = REPO / "generated" / "karte" / "wissen-status.json"

sys.path.insert(0, str(REPO / "scripts"))
from rag import core  # noqa: E402  -- shared chunk_text(), so the chunk count matches the indexer


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "x"


def _status(d: dict) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    d["aktualisiert"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    STATUS.write_text(json.dumps(d, ensure_ascii=False, indent=2))


def topic_sichern() -> None:
    """Create the private map topic once, preserving any later edits (ADR-0018)."""
    p = KNOWLEDGE / "topics" / (TOPIC + ".json")
    if not p.exists():
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        p.write_text(json.dumps({
            "id": TOPIC, "name": "Orte & Routen (Karte)",
            "description": "Gespeicherte Orte und Routen aus der Karte. PRIVAT -- nur für den Eigentümer.",
            "category": "Domain", "parent_topic": None, "child_topics": [], "active": True,
            "tags": ["karte", "privat"], "priority": "medium", "version": 1,
            "created": now, "modified": now, "owner": "admin",
            "default_sammlung": SAMMLUNG, "default_embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
            "default_prompt": None, "default_llm_model": None,
        }, ensure_ascii=False, indent=2))


def alte_entfernen() -> int:
    """Delete the previously generated karte objects, their documents AND their Qdrant points
    (index_all only adds/updates, so a removed place would otherwise linger in search)."""
    import requests
    n = 0
    for f in list(OBJ_DIR.glob(PRAEFIX + "*.json")):
        try:
            oid = json.loads(f.read_text()).get("id", f.stem)
        except (OSError, ValueError):
            oid = f.stem
        try:
            requests.post(f"{core.QDRANT_URL}/collections/{SAMMLUNG}/points/delete",
                          json={"filter": {"must": [{"key": "knowledge_object_id", "match": {"value": oid}}]}}, timeout=30)
        except Exception:  # noqa: BLE001 -- the file removal below still happens
            pass
        f.unlink(missing_ok=True); n += 1
    for f in DOC_DIR.glob("*.md"):
        f.unlink(missing_ok=True)
    return n


def _objekt(slug: str, titel: str, text: str, keywords: list) -> None:
    """Writes one document (one paragraph = one chunk) and its knowledge object."""
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    doc = DOC_DIR / (slug + ".md")
    doc.write_text(text.strip() + "\n")
    rel = doc.relative_to(REPO).as_posix()
    chunks = core.chunk_text(text.strip())          # mirrors the indexer; short text -> 1 chunk
    obj = {
        "id": slug, "title": titel, "summary": text.strip()[:400],
        "keywords": keywords[:8], "importance": "medium", "sammlung": SAMMLUNG,
        "topics": [TOPIC], "tags": ["karte", "privat"],
        "source": {"type": "markdown", "uri": rel, "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
        "document_ref": rel, "curator": {"name": "Karte", "version": "1"},
        "chunks": [{"id": f"{slug}-chunk-{i}", "sequence": i, "token_count": len(c.split())} for i, c in enumerate(chunks)],
        "version": 1, "status": "active", "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    (OBJ_DIR / (slug + ".json")).write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def _laenge_km(punkte: list) -> float:
    import math
    s = 0.0
    for a, b in zip(punkte, punkte[1:]):
        dlat = math.radians(b[0] - a[0]); dlng = math.radians(b[1] - a[1])
        la = math.radians((a[0] + b[0]) / 2)
        s += 6371 * math.sqrt(dlat * dlat + (math.cos(la) * dlng) ** 2)
    return round(s, 1)


def main() -> int:
    z = {"phase": "läuft", "start": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    _status(z)
    try:
        daten = json.loads(KARTE_DATEI.read_text())
    except (OSError, ValueError):
        daten = {"orte": [], "routen": []}
    topic_sichern()
    alte_entfernen()
    orte, routen = daten.get("orte", []), daten.get("routen", [])
    for o in orte:
        name = o.get("name") or "Ort"
        slug = f"{PRAEFIX}ort-{_slug(o.get('id', name))}"
        maps = f"https://www.google.com/maps/search/?api=1&query={o['lat']},{o['lng']}"
        text = (f"Gespeicherter Ort „{name}“. {o.get('notiz', '')}".strip() +
                f" Lage: {o['lat']}, {o['lng']}. In Google Maps: {maps}. "
                f"Dieser Ort stammt aus der Karte im Mnemosyneum.")
        _objekt(slug, f"Ort: {name}", text, [name, "Ort", "Karte", "Standort"])
    for r in routen:
        name = r.get("name") or "Route"
        pk = r.get("punkte") or []
        slug = f"{PRAEFIX}route-{_slug(r.get('id', name))}"
        extra = ""
        if len(pk) >= 2:
            extra = (f" Start: {pk[0][0]}, {pk[0][1]}. Ziel: {pk[-1][0]}, {pk[-1][1]}. "
                     f"Ungefähre Länge: {_laenge_km(pk)} km, {len(pk)} Punkte.")
        _objekt(slug, f"Route: {name}", f"Gespeicherte Route „{name}“.{extra} "
                f"Diese Route stammt aus der Karte im Mnemosyneum.", [name, "Route", "Karte", "Strecke"])

    # Mark private, keep out of git, then index.
    for skript in ("privat-sync.py", "privat-git.py"):
        subprocess.run(["python3", str(REPO / "scripts" / skript)], cwd=REPO, capture_output=True, text=True)
    r = subprocess.run(["python3", str(REPO / "scripts" / "rag" / "cli.py"), "index", "--sammlung", SAMMLUNG],
                       cwd=REPO, capture_output=True, text=True, timeout=1800)
    z = {"phase": "fertig", "orte": len(orte), "routen": len(routen),
         "index_ok": r.returncode == 0, "start": z["start"]}
    _status(z)
    try:
        import mitteilungen
        mitteilungen.senden("karte", "Karte: ins Wissen übernommen",
                             f"{len(orte)} Orte und {len(routen)} Routen sind jetzt im Chat auffindbar.",
                             url="/karte", tag="karte-wissen")
    except Exception:  # noqa: BLE001
        pass
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
