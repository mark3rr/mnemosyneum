#!/usr/bin/env python3
"""Privat-Merker abgleichen (ADR-0082).

A topic with the tag "privat" (knowledge/topics/<id>.json) marks everything
that belongs to it as meant for the owner only. This script
carries the tag over to

  - alle Quellen (knowledge/sources/*.json), deren "topics" ein privates
    Thema enthalten, und
  - alle Wissensobjekte (knowledge/<sammlung>/*.json) mit einem privaten
    Thema.

Exception (ADR-0106): sources/knowledge objects with the tag "oeffentlich"
(e.g. general research in a private topic) stay
public and get no "privat". The same rule is evaluated by
scripts/rag/core.py:is_private() during indexing -- this script
only makes it visible in the files.

Idempotent, aendert nur fehlende Tags (Inhalte/Pruefsummen bleiben
unberuehrt, die Pipeline versioniert deshalb nichts neu). Entfernt nie
einen Tag -- ein Thema wieder oeffentlich zu machen ist eine bewusste
Handentscheidung.

Usage: scripts/privat-sync.py [--dry-run]
"""
import argparse
import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = REPO_ROOT / "knowledge"
TAG = "privat"
PUBLIC_TAG = "oeffentlich"  # ADR-0106
NON_OBJECT_DIRS = {"sources", "topics", "curators"}


def load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    private = {d["id"] for f in (KNOWLEDGE / "topics").glob("*.json")
               if (d := load(f)) and TAG in (d.get("tags") or [])}
    if not private:
        print("keine privaten Themen")
        return 0

    files = list((KNOWLEDGE / "sources").glob("*.json"))
    for d in KNOWLEDGE.iterdir():
        if d.is_dir() and d.name not in NON_OBJECT_DIRS:
            files.extend(d.glob("*.json"))

    changed = 0
    for f in files:
        d = load(f)
        if not d or not set(d.get("topics") or []) & private:
            continue
        tags = d.get("tags") or []
        if TAG in tags or PUBLIC_TAG in tags:
            continue
        d["tags"] = tags + [TAG]
        changed += 1
        print(("würde markieren: " if args.dry_run else "markiert: ") + str(f.relative_to(REPO_ROOT)))
        if not args.dry_run:
            # The pipeline container runs as uid 1000 and must still be able to write the file.
            st = f.stat()
            f.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
            subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(f)], check=False)

    print(f"private Themen: {', '.join(sorted(private))} -- {changed} Datei(en) {'zu markieren' if args.dry_run else 'markiert'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
