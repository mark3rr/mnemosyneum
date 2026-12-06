#!/usr/bin/env python3
"""Crawls docs/wiki/ and knowledge/ for gaps between the three layers
that should always be in sync (MediaWiki, Knowledge Source Registry,
Knowledge Base) -- the exact class of problem found by hand on
2026-10-23 (26 wiki articles published but never indexed, see
ADR-0076/DECISIONS.md and docs/architecture/KNOWLEDGE-INTEGRATION.md).

Checks, for every docs/wiki/*.md article (excluding VORLAGE.md):
  1. Is it registered as a Knowledge Source at all
     (knowledge/sources/wiki-<slug>.json)?
  2. Is that source active (active: true)?
  3. Has it ever actually run (last_successful_run is set)?
  4. Does the Wissensobjekt it points to (last_wissensobjekt_id) exist
     on disk in any Sammlung directory (knowledge/<sammlung>/)?
  5. Do this article's own relative markdown links
     ([text](other-page.md) / ../chapter/page.md) resolve to a real
     file? (A different kind of gap: broken navigation, not missing
     knowledge indexing -- caught by the same crawl.)

Also separately audits every knowledge/sources/*.json entry the other
direction (an orphaned/dangling source: registered but its uri doesn't
exist on disk, or it's active with a last_error instead of a
last_successful_run).

Usage: scripts/knowledge-audit.py [--json] [--out <path>]
Exit code: 0 if no gaps found, 1 if any gap found (so this is usable
as a cron/CI-style check, not just an interactive report).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO_ROOT / "docs" / "wiki"
SOURCES_DIR = REPO_ROOT / "knowledge" / "sources"
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
NON_OBJECT_DIRS = {"sources", "topics", "curators"}  # ADR-0106: objects no longer live only in it/
EXCLUDED = {"VORLAGE.md"}

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
# Code blocks and `inline code` show Markdown syntax ("`[Link](adresse)`" in
# website-cms.md) -- examples, not links. They are blanked out before searching.
CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)


def slugify(rel_path: Path) -> str:
    raw = str(rel_path.with_suffix(""))
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return f"wiki-{slug}"


def load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def check_internal_links(md_path: Path, rel: Path) -> list[str]:
    """Returns a list of broken relative link targets found in this file."""
    problems = []
    try:
        text = md_path.read_text()
    except OSError:
        return [f"Datei konnte nicht gelesen werden: {md_path}"]
    for target in LINK_RE.findall(CODE_RE.sub("", text)):
        target = target.split("#", 1)[0].strip()  # drop #anchor
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (md_path.parent / target).resolve()
        if not resolved.exists():
            problems.append(f"{rel}: toter Link -> {target}")
    return problems


def audit() -> dict:
    findings = {
        "nicht_registriert": [],      # wiki article, no source entry at all
        "inaktiv": [],                # source exists but active: false
        "nie_gelaufen": [],           # active, but last_successful_run is null
        "fehlgeschlagen": [],         # last_error is set (not cleared by a later success)
        "wissensobjekt_fehlt": [],    # last_wissensobjekt_id points at a file that doesn't exist
        "tote_links": [],             # broken relative markdown links
        "verwaiste_quelle": [],       # knowledge/sources/*.json whose uri doesn't exist on disk
    }

    wiki_source_ids = set()
    for f in sorted(WIKI_DIR.rglob("*.md")):
        rel = f.relative_to(WIKI_DIR)
        if rel.name in EXCLUDED:
            continue
        source_id = slugify(rel)
        wiki_source_ids.add(source_id)
        source_file = SOURCES_DIR / f"{source_id}.json"

        if not source_file.exists():
            findings["nicht_registriert"].append(str(rel))
        else:
            entry = load_json(source_file)
            if entry is None:
                findings["nicht_registriert"].append(f"{rel} (Registrierung defekt: {source_file.name})")
            else:
                if not entry.get("active", True):
                    findings["inaktiv"].append(str(rel))
                elif not entry.get("last_successful_run"):
                    findings["nie_gelaufen"].append(str(rel))
                if entry.get("last_error"):
                    findings["fehlgeschlagen"].append(f"{rel}: {entry['last_error']}")
                wid = entry.get("last_wissensobjekt_id")
                if wid and not any((d / f"{wid}.json").exists() for d in KNOWLEDGE_DIR.iterdir()
                                   if d.is_dir() and d.name not in NON_OBJECT_DIRS):
                    findings["wissensobjekt_fehlt"].append(f"{rel}: {wid}")

        findings["tote_links"].extend(check_internal_links(f, rel))

    # Orphan check: every registered *wiki-* source should map back to a
    # real file on disk (catches a source left behind after a page was
    # renamed/deleted, or a uri typo).
    if SOURCES_DIR.exists():
        for sf in sorted(SOURCES_DIR.glob("wiki-*.json")):
            entry = load_json(sf)
            if entry is None:
                continue
            uri = entry.get("uri", "")
            if uri and not (REPO_ROOT / uri).exists():
                findings["verwaiste_quelle"].append(f"{sf.name}: uri={uri}")

    return findings


def report(findings: dict) -> int:
    labels = {
        "nicht_registriert": "Wiki-Seiten ohne Knowledge-Source-Eintrag",
        "inaktiv": "Registriert, aber active: false",
        "nie_gelaufen": "Registriert + aktiv, aber noch nie durch die Pipeline gelaufen",
        "fehlgeschlagen": "Letzter Lauf fehlgeschlagen (last_error gesetzt)",
        "wissensobjekt_fehlt": "last_wissensobjekt_id zeigt auf eine fehlende Datei",
        "tote_links": "Kaputte interne Wiki-Links",
        "verwaiste_quelle": "Registrierte Quelle, deren Datei nicht mehr existiert",
    }
    total = sum(len(v) for v in findings.values())
    print(f"=== Wissens-Lücken-Audit ({total} Befund(e)) ===\n")
    for key, label in labels.items():
        items = findings[key]
        if not items:
            continue
        print(f"-- {label} ({len(items)}) --")
        for item in items:
            print(f"  - {item}")
        print()
    if total == 0:
        print("Keine Lücken gefunden -- alle Wiki-Seiten sind registriert, gelaufen und verlinkt.")
    return 1 if total else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="Als JSON statt als lesbaren Bericht ausgeben")
    parser.add_argument("--out", type=Path, help="Bericht zusätzlich in diese Datei schreiben")
    args = parser.parse_args()

    findings = audit()

    if args.json:
        output = json.dumps(findings, indent=2, ensure_ascii=False)
        print(output)
        if args.out:
            args.out.write_text(output + "\n")
        return 1 if any(findings.values()) else 0

    import io
    buf = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = buf
    try:
        rc = report(findings)
    finally:
        sys.stdout = old_stdout
    text = buf.getvalue()
    print(text, end="")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    return rc


if __name__ == "__main__":
    sys.exit(main())
