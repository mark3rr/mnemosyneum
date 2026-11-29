#!/usr/bin/env python3
"""Registers every docs/wiki/ article as a Knowledge Source (ADR-0027).

One Source Registry entry per article (source_type: markdown, topic:
mnemosyneum-wiki) so the existing Knowledge Processing Pipeline (ADR-0020/
ADR-0021) picks each one up exactly like any other markdown source --
no pipeline change needed, this is purely a Source Registry population
step. VORLAGE.md is excluded (a template, not wiki content), matching the
Wiki Publisher's own exclusion (config/mnemo/wiki-publisher.yml).

Usage: scripts/register-wiki-sources.py [--dry-run]

Idempotent: re-running with existing entries present leaves them
untouched (does not overwrite last_successful_run/version/etc of an
already-registered source).
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO_ROOT / "docs" / "wiki"
SOURCES_DIR = REPO_ROOT / "knowledge" / "sources"
EXCLUDED = {"VORLAGE.md"}


def slugify(rel_path: Path) -> str:
    raw = str(rel_path.with_suffix(""))
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return f"wiki-{slug}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    created, skipped = [], []
    for f in sorted(WIKI_DIR.rglob("*.md")):
        rel = f.relative_to(WIKI_DIR)
        if rel.name in EXCLUDED:
            continue
        source_id = slugify(rel)
        target = SOURCES_DIR / f"{source_id}.json"
        if target.exists():
            skipped.append(source_id)
            continue

        entry = {
            "id": source_id,
            "name": f"Wiki: {rel}",
            "description": f"Mnemosyneum User Wiki article ({rel}), registered as a Knowledge Source per ADR-0027.",
            "source_type": "markdown",
            "uri": f"docs/wiki/{rel.as_posix()}",
            "active": True,
            "topics": ["mnemosyneum-wiki"],
            "tags": ["wiki", "mnemosyneum"],
            "priority": "low",
            "update_interval": "P30D",
            "schedule": None,
            "last_successful_run": None,
            "last_error": None,
            "last_wissensobjekt_id": None,
            "version": 1,
            "last_known_checksum": None,
            "owner": "admin",
            "config": {"encoding": "utf-8"},
        }

        if args.dry_run:
            print(f"[dry-run] would create {target}")
        else:
            target.write_text(json.dumps(entry, indent=2) + "\n")
            print(f"created {target}")
        created.append(source_id)

    print(f"\n{len(created)} created, {len(skipped)} already registered (untouched).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
