#!/usr/bin/env python3
"""Checks whether the private marker is really enforced (ADR-0106).

  1. Rule: core.is_private() for the defined cases.
  2. Files: every knowledge object lies in its topic's collection;
     every private object carries the tag "privat" (after privat-sync.py).
  3. Qdrant: every point has the field "privat"; the value matches the
     rule (sample per object); no health points in "it".
  4. Search: for test questions core.search() never returns a private hit
     without permission, but does with include_private=True.
  5. Open WebUI filter: the owner gets private context, another
     account/no account doesn't.
  6. Wiki publisher: an article with <!-- privat --> is not published.
  7. Git (ADR-0140): no private/personal file is tracked in the index, and
     all of them are covered by the local exclude list of privat-git.py.

Usage: scripts/privat-check.py [--skip-search]   (Exit 1 bei Fehlern)
"""
import argparse
import json
import sys
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "rag"))
from rag import core  # noqa: E402

KNOWLEDGE = REPO_ROOT / "knowledge"
NON_OBJECT_DIRS = {"sources", "topics", "curators"}
# Testfragen werden zur Laufzeit aus den Titeln privater Wissensobjekte
# gebildet -- so stehen keine privaten Inhalte in diesem (versionierten) Skript.
N_QUERIES = 5
fails: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("OK    " if ok else "FEHLER ") + msg)
    if not ok:
        fails.append(msg)


def objects():
    for d in sorted(KNOWLEDGE.iterdir()):
        if d.is_dir() and d.name not in NON_OBJECT_DIRS:
            for f in sorted(d.glob("*.json")):
                yield d.name, json.loads(f.read_text())


def test_rule() -> None:
    pt = {"gesundheit"}
    cases = [
        ({"tags": ["privat"], "topics": ["it"]}, True, "Tag privat"),
        ({"tags": [], "topics": ["gesundheit"]}, True, "privates Thema"),
        ({"tags": ["oeffentlich"], "topics": ["gesundheit"]}, False, "oeffentlich schlaegt Thema"),
        ({"tags": ["privat", "oeffentlich"], "topics": ["gesundheit"]}, True, "privat schlaegt oeffentlich"),
        ({"tags": [], "topics": ["it"]}, False, "oeffentliches Thema"),
    ]
    for obj, want, label in cases:
        check(core.is_private(obj, pt) is want, f"Regel: {label}")
    check("gesundheit" in core.private_topic_ids(), "Thema gesundheit ist privat")


def test_files() -> dict:
    topics = {f.stem: json.loads(f.read_text()) for f in (KNOWLEDGE / "topics").glob("*.json")}
    pt = core.private_topic_ids()
    wrong_dir, untagged, expect = [], [], {}
    for dirname, o in objects():
        target = topics.get((o.get("topics") or [""])[0], {}).get("default_sammlung")
        if target and target != dirname or o.get("sammlung") != dirname:
            wrong_dir.append(f"{dirname}/{o['id']}")
        priv = core.is_private(o, pt)
        if priv and core.PRIVATE_TAG not in (o.get("tags") or []):
            untagged.append(o["id"])
        if o.get("status") == "active":
            expect[o["id"]] = (dirname, priv)
    check(not wrong_dir, f"alle Objekte in der Sammlung ihres Themas ({len(wrong_dir)} falsch: {wrong_dir[:5]})")
    check(not untagged, f"private Objekte tragen Tag privat ({len(untagged)} ohne: {untagged[:5]})")
    check(topics["gesundheit"].get("default_sammlung") == "health", "gesundheit -> Sammlung health")
    return expect


def test_qdrant(expect: dict) -> None:
    for coll in core.SAMMLUNGEN:
        r = requests.post(f"{core.QDRANT_URL}/collections/{coll}/points/count", json={
            "filter": {"must": [{"is_empty": {"key": "privat"}}]}, "exact": True}, timeout=60)
        if r.status_code == 404:
            continue
        n = r.json()["result"]["count"]
        check(n == 0, f"Qdrant {coll}: alle Punkte haben Feld privat ({n} ohne)")
    # je aktives Objekt ein Punkt: Wert + Collection
    mismatch, wrong_coll = [], []
    for oid, (coll, priv) in expect.items():
        r = requests.post(f"{core.QDRANT_URL}/collections/{coll}/points/scroll", json={
            "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": oid}}]},
            "limit": 1, "with_payload": ["privat"], "with_vector": False}, timeout=30)
        pts = r.json().get("result", {}).get("points", []) if r.ok else []
        if pts and pts[0]["payload"].get("privat") is not priv:
            mismatch.append(oid)
        if coll == "health":
            r = requests.post(f"{core.QDRANT_URL}/collections/it/points/count", json={
                "filter": {"must": [{"key": "knowledge_object_id", "match": {"value": oid}}]}, "exact": True}, timeout=30)
            if r.ok and r.json()["result"]["count"]:
                wrong_coll.append(oid)
    check(not mismatch, f"Payload privat == Regel ({len(mismatch)} abweichend: {mismatch[:5]})")
    check(not wrong_coll, f"keine Gesundheits-Punkte mehr in 'it' ({len(wrong_coll)}: {wrong_coll[:5]})")


def private_titles(n: int) -> list[str]:
    pt = core.private_topic_ids()
    titles = [o["title"] for _, o in objects()
              if o.get("status") == "active" and core.is_private(o, pt) and o.get("title")]
    step = max(1, len(titles) // n)
    return titles[::step][:n]


def test_search() -> None:
    for i, q in enumerate(private_titles(N_QUERIES), 1):
        pub = core.search(q, top_k=10, min_score=0.0)
        own = core.search(q, top_k=10, min_score=0.0, include_private=True)
        leaked = [h.knowledge_object_id for h in pub if _obj_private(h.knowledge_object_id)]
        check(not leaked, f"Suche ohne Freigabe (privater Titel #{i}): kein privater Treffer ({len(leaked)})")
        check(any(_obj_private(h.knowledge_object_id) for h in own),
              f"Suche mit Freigabe (privater Titel #{i}): privater Treffer vorhanden")


_PRIV_CACHE: dict = {}


def _private_uris() -> set:
    pt = core.private_topic_ids()
    return {o.get("document_ref") for _, o in objects() if core.is_private(o, pt) and o.get("document_ref")}


def _obj_private(oid: str) -> bool:
    if not _PRIV_CACHE:
        pt = core.private_topic_ids()
        for _, o in objects():
            _PRIV_CACHE[o["id"]] = core.is_private(o, pt)
    return _PRIV_CACHE.get(oid, False)


def test_filter() -> None:
    # openwebui_filter importiert rag_core + pydantic (im Container vorhanden)
    sys.modules.setdefault("rag_core", core)
    try:
        import openwebui_filter  # noqa: E402
    except ImportError as exc:
        print(f"SKIP  Open-WebUI-Filter (pydantic fehlt auf dem Host: {exc})")
        return
    f = openwebui_filter.Filter()
    f.valves.owner_emails = "owner@example.org"
    q = private_titles(1)[0]
    for user, want in (({"email": "owner@example.org"}, True), ({"email": "gast@example.org"}, False), (None, False)):
        body = f.inlet({"messages": [{"role": "user", "content": q}]}, __user__=user)
        ctx = body["messages"][0]["content"]
        has = any(uri in ctx for uri in _private_uris())
        check(has is want, f"Filter, Nutzer {user and user['email']}: privater Kontext {'ja' if want else 'nein'}")


def test_wiki() -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("wp", REPO_ROOT / "scripts" / "wiki-publish.py")
    wp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wp)
    check(wp.is_private_article(Path("x/test.md"), "# T\n<!-- privat -->\n"), "Wiki: Marker privat wird übersprungen")
    check(not wp.is_private_article(Path("x/test.md"), "# T\n"), "Wiki: normaler Artikel wird veröffentlicht")


def test_git() -> None:
    import importlib.util
    import subprocess
    spec = importlib.util.spec_from_file_location("pg", REPO_ROOT / "scripts" / "privat-git.py")
    pg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)
    paths = pg.private_paths()
    still = pg.tracked(paths)
    check(not still, f"Git: kein privates/persönliches File versioniert ({len(still)} noch im Index)")
    # check-ignore answers per path whether .gitignore/.git/info/exclude cover it.
    r = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "--no-index", "--stdin"],
                       input="\n".join(sorted(paths)), capture_output=True, text=True)
    uncovered = paths - set(r.stdout.split())
    check(not uncovered, f"Git: alle {len(paths)} privaten Files ignoriert ({len(uncovered)} nicht: {sorted(uncovered)[:3]})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-search", action="store_true")
    a = ap.parse_args()
    test_rule()
    expect = test_files()
    test_qdrant(expect)
    test_wiki()
    test_git()
    if not a.skip_search:
        test_search()
        test_filter()
    print(f"\n{len(fails)} Fehler")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
