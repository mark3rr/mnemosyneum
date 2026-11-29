#!/usr/bin/env python3
"""
scripts/topic-relations.py

Computes and verifies the Topic <-> Source, Topic <-> Curator, Topic <->
Wissensobjekt and Topic <-> Topic (hierarchy) relationships (ADR-0018,
Aufgabe 2). None of these are dual-authored: a Source/Wissensobjekt
declares which Topic(s) it belongs to (its own "topics" field) and a
Topic declares its own parent_topic -- everything else here is a
computed reverse index, never hand-edited, to avoid the two sides
drifting out of sync.

Actions:
  1. Recomputes every Topic's child_topics from the other Topics'
     parent_topic fields and rewrites the file if it changed.
  2. Verifies referential integrity: every parent_topic points at a Topic
     that exists; no cycles; every source/object "topics" entry points at
     a Topic that exists (and, for sources, is active).
  3. Prints, per Topic: which sources, curators (derived from those
     sources' curator field) and Wissensobjekte reference it -- the
     "zugeordnete Wissensquellen / Curatoren / Wissensobjekte" this
     sprint asks the registry to manage, without storing them
     redundantly on the Topic itself.

Usage:
  scripts/topic-relations.py            # recompute + report + verify
  scripts/topic-relations.py --check    # verify only, no rewrites (exit
                                         # 1 if child_topics would change
                                         # or any reference is broken)

Exit code 0 if everything is referentially consistent, 1 otherwise.
"""
import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
TOPICS_DIR = KNOWLEDGE_DIR / "topics"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"


def load_json(path: Path):
    with open(path) as f:
        return json.load(f)


def write_json(path: Path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def load_all(directory: Path) -> dict:
    """id -> (path, parsed json)"""
    result = {}
    if not directory.is_dir():
        return result
    for path in sorted(directory.glob("*.json")):
        data = load_json(path)
        result[data.get("id", path.stem)] = (path, data)
    return result


def find_wissensobjekte() -> dict:
    result = {}
    if not KNOWLEDGE_DIR.is_dir():
        return result
    for d in sorted(KNOWLEDGE_DIR.iterdir()):
        if d.is_dir() and d.name not in ("sources", "topics"):
            for path in sorted(d.glob("*.json")):
                data = load_json(path)
                result[data.get("id", path.stem)] = (path, data)
    return result


def detect_cycle(topic_id: str, topics: dict) -> bool:
    seen = set()
    current = topic_id
    while current is not None:
        if current in seen:
            return True
        seen.add(current)
        entry = topics.get(current)
        if entry is None:
            return False  # broken reference, reported separately
        current = entry[1].get("parent_topic")
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify only, do not rewrite child_topics")
    args = parser.parse_args()

    topics = load_all(TOPICS_DIR)
    sources = load_all(SOURCES_DIR)
    objects = find_wissensobjekte()

    errors = []

    # --- Recompute child_topics -------------------------------------------
    computed_children = {tid: [] for tid in topics}
    for tid, (_, data) in topics.items():
        parent = data.get("parent_topic")
        if parent is not None:
            if parent not in topics:
                errors.append(f"topic '{tid}': parent_topic '{parent}' does not exist")
            else:
                computed_children[parent].append(tid)

    for tid, (path, data) in topics.items():
        expected = sorted(computed_children[tid])
        actual = sorted(data.get("child_topics", []))
        if expected != actual:
            if args.check:
                errors.append(
                    f"topic '{tid}': child_topics is {actual} but should be {expected} "
                    f"(run without --check to fix)"
                )
            else:
                data["child_topics"] = expected
                write_json(path, data)
                print(f"updated  {path}: child_topics -> {expected}")

    # --- Cycle detection -----------------------------------------------------
    for tid in topics:
        if detect_cycle(tid, topics):
            errors.append(f"topic '{tid}': cyclical parent_topic chain")

    # --- Referential integrity: sources -> topics -----------------------------
    source_topics = {}  # topic_id -> [source_id, ...]
    curators_by_topic = {}  # topic_id -> {(name, version), ...}
    for sid, (_, data) in sources.items():
        for tid in data.get("topics", []):
            if tid not in topics:
                errors.append(f"source '{sid}': references unknown topic '{tid}'")
                continue
            if not topics[tid][1].get("active", False):
                errors.append(f"source '{sid}': references inactive topic '{tid}'")
            source_topics.setdefault(tid, []).append(sid)
            curator = data.get("curator") or {}
            curators_by_topic.setdefault(tid, set()).add((curator.get("name"), curator.get("version")))

    # --- Referential integrity: Wissensobjekte -> topics ----------------------
    object_topics = {}
    for oid, (_, data) in objects.items():
        for tid in data.get("topics", []):
            if tid not in topics:
                errors.append(f"Wissensobjekt '{oid}': references unknown topic '{tid}'")
                continue
            object_topics.setdefault(tid, []).append(oid)

    # --- Report ----------------------------------------------------------------
    print()
    print("Topic relationship report")
    print("=" * 60)
    for tid in sorted(topics):
        data = topics[tid][1]
        print(f"\n{tid}  (active={data.get('active')}, parent={data.get('parent_topic')})")
        print(f"  child_topics:  {sorted(computed_children.get(tid, []))}")
        print(f"  sources:       {sorted(source_topics.get(tid, []))}")
        curators = curators_by_topic.get(tid, set())
        print(f"  curators:      {sorted(f'{n}/{v}' for n, v in curators if n)}")
        print(f"  wissensobjekte:{' ' if len(sorted(object_topics.get(tid, []))) else ''} {sorted(object_topics.get(tid, []))}")

    print()
    if errors:
        print(f"{len(errors)} referential integrity error(s):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("All Topic relationships are referentially consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
