#!/usr/bin/env python3
"""Wissensobjekte in die Sammlung ihres Themas einsortieren (ADR-0106).

Die Sammlung eines Wissensobjekts (Verzeichnis knowledge/<sammlung>/ und
gleichnamige Qdrant-Collection) ergibt sich aus dem ersten Thema und
dessen default_sammlung (ADR-0018). Aendert sich default_sammlung (z. B.
"gesundheit": it -> health) oder das Thema einer Quelle, liegen die alten
Objekte in der falschen Sammlung. Dieses Skript zieht sie um:

  1. optional --retopic QUELLE=THEMA: Thema einer Quelle und aller ihrer
     Wissensobjekte (aktiv + superseded, gleicher document_ref) aendern;
  2. optional --public-for TAG: Quellen/Objekte mit diesem Tag bekommen
     zusaetzlich "oeffentlich" (bleiben trotz privatem Thema oeffentlich);
  3. jedes Objekt, dessen Sammlung nicht zur default_sammlung seines
     ersten Themas passt: Datei nach knowledge/<neu>/ verschieben,
     "sammlung" setzen, Qdrant-Punkte MIT Vektoren in die neue Collection
     kopieren und aus der alten loeschen (kein Neu-Einbetten -- ein
     langer Chat kostet sonst bis zu 45 min CPU, ADR-0089).

Danach `scripts/privat-sync.py` und `scripts/rag/cli.py index` laufen
lassen: setzt Tags/Payload ("privat") nach (nur Payload, kein Embedding).

Reihenfolge je Objekt: kopieren -> pruefen (Anzahl) -> alte loeschen ->
Datei verschieben. Idempotent; --dry-run zeigt nur an.

Usage: sudo scripts/sammlung-sync.py [--dry-run] [--retopic Q=T ...] [--public-for TAG ...]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from rag import core  # noqa: E402

KNOWLEDGE = REPO_ROOT / "knowledge"
SOURCES = KNOWLEDGE / "sources"
NON_OBJECT_DIRS = {"sources", "topics", "curators"}
Q = core.QDRANT_URL


def load(p: Path):
    return json.loads(p.read_text())


def save(p: Path, d: dict, dry: bool) -> None:
    if dry:
        return
    st = p.stat() if p.exists() else None
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    # Pipeline-Container laeuft als uid 1000 und muss weiter schreiben koennen.
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}" if st else "1000:1000", str(p)], check=False)


def object_files():
    for d in sorted(KNOWLEDGE.iterdir()):
        if d.is_dir() and d.name not in NON_OBJECT_DIRS:
            yield from sorted(d.glob("*.json"))


def retopic(pairs: list[str], dry: bool) -> None:
    for pair in pairs:
        sid, topic = pair.split("=", 1)
        sp = SOURCES / f"{sid}.json"
        src = load(sp)
        if not (KNOWLEDGE / "topics" / f"{topic}.json").exists():
            raise SystemExit(f"unbekanntes Thema: {topic}")
        if src.get("topics") != [topic]:
            print(f"Thema {sid}: {src.get('topics')} -> [{topic}]")
            src["topics"] = [topic]
            save(sp, src, dry)
        for f in object_files():
            o = load(f)
            if o.get("document_ref") == src["uri"] and o.get("topics") != [topic]:
                print(f"  Objekt {o['id']} ({o['status']}): {o.get('topics')} -> [{topic}]")
                o["topics"] = [topic]
                save(f, o, dry)


def public_for(tags: list[str], dry: bool) -> None:
    files = list(SOURCES.glob("*.json")) + list(object_files())
    n = 0
    for f in files:
        d = load(f)
        t = d.get("tags") or []
        if set(t) & set(tags) and core.PUBLIC_TAG not in t:
            d["tags"] = t + [core.PUBLIC_TAG]
            save(f, d, dry)
            n += 1
    print(f"'{core.PUBLIC_TAG}' ergaenzt: {n} Datei(en) mit Tag {', '.join(tags)}")


def scroll_points(coll: str, obj_id: str) -> list[dict]:
    pts, offset = [], None
    while True:
        body = {"filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]},
                "limit": 256, "with_payload": True, "with_vector": True}
        if offset is not None:
            body["offset"] = offset
        r = requests.post(f"{Q}/collections/{coll}/points/scroll", json=body, timeout=120)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        res = r.json()["result"]
        pts.extend(res["points"])
        offset = res.get("next_page_offset")
        if offset is None:
            return pts


def count_points(coll: str, obj_id: str) -> int:
    r = requests.post(f"{Q}/collections/{coll}/points/count", json={
        "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]}, "exact": True}, timeout=60)
    r.raise_for_status()
    return r.json()["result"]["count"]


def move_points(old: str, new: str, obj_id: str, dry: bool) -> int:
    pts = scroll_points(old, obj_id)
    if dry or not pts:
        return len(pts)
    for p in pts:
        p["payload"]["sammlung"] = new
    for i in range(0, len(pts), core.UPSERT_BATCH):
        batch = [{"id": p["id"], "vector": p["vector"], "payload": p["payload"]} for p in pts[i:i + core.UPSERT_BATCH]]
        requests.put(f"{Q}/collections/{new}/points?wait=true", json={"points": batch}, timeout=300).raise_for_status()
    if count_points(new, obj_id) < len(pts):
        raise RuntimeError(f"{obj_id}: Kopie nach {new} unvollstaendig -- alte Punkte bleiben")
    requests.post(f"{Q}/collections/{old}/points/delete?wait=true", json={
        "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}]}}, timeout=120).raise_for_status()
    return len(pts)


def resort(dry: bool) -> None:
    topics = {f.stem: load(f) for f in (KNOWLEDGE / "topics").glob("*.json")}
    if not dry:
        core.ensure_collections()
    moved = points = 0
    for f in list(object_files()):
        o = load(f)
        primary = (o.get("topics") or [None])[0]
        target = (topics.get(primary) or {}).get("default_sammlung")
        if not target or target == o["sammlung"] or target not in core.SAMMLUNGEN:
            continue
        old = o["sammlung"]
        dest = KNOWLEDGE / target / f.name
        if dest.exists():
            print(f"KONFLIKT: {dest} existiert schon -- {f} bleibt")
            continue
        n = move_points(old, target, o["id"], dry)
        print(f"{'würde verschieben' if dry else 'verschoben'}: {o['id']} ({o['status']}) {old} -> {target}, {n} Punkte")
        if not dry:
            o["sammlung"] = target
            dest.parent.mkdir(exist_ok=True)
            subprocess.run(["chown", "1000:1000", str(dest.parent)], check=False)
            save(f, o, dry)
            f.rename(dest)
        moved += 1
        points += n
    print(f"{moved} Wissensobjekt(e), {points} Qdrant-Punkte {'zu verschieben' if dry else 'verschoben'}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--retopic", action="append", default=[], metavar="QUELLE=THEMA")
    ap.add_argument("--public-for", action="append", default=[], metavar="TAG")
    a = ap.parse_args()
    retopic(a.retopic, a.dry_run)
    if a.public_for:
        public_for(a.public_for, a.dry_run)
    resort(a.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
