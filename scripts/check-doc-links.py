#!/usr/bin/env python3
"""Check that Markdown links to other .md files inside this repository
actually resolve, across docs/, developer-kit/ and inventory/.

Only checks relative Markdown links ending in .md (`[text](path.md)`),
resolved relative to the linking file's own directory, then falling
back to the repository root -- covers both the wiki's relative
cross-links and the developer docs' root-relative references. External
(http/https) and same-page anchor (`#...`) links are ignored.

Usage: scripts/check-doc-links.py
Exit status: 0 if every link resolves, 1 otherwise (prints each break).
"""
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAN_DIRS = ["docs", "developer-kit", "inventory"]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+\.md[^)]*)\)")


def resolve(link: str, source: Path) -> Path | None:
    link = link.split("#", 1)[0].strip()
    if not link or link.startswith(("http://", "https://")):
        return None
    candidate = (source.parent / link).resolve()
    if candidate.exists():
        return None
    candidate = (REPO_ROOT / link.lstrip("/")).resolve()
    if candidate.exists():
        return None
    return candidate


def main() -> int:
    broken = []
    for scan_dir in SCAN_DIRS:
        for md_file in (REPO_ROOT / scan_dir).rglob("*.md"):
            text = md_file.read_text(encoding="utf-8")
            for match in LINK_RE.finditer(text):
                link = match.group(1)
                missing = resolve(link, md_file)
                if missing is not None:
                    broken.append((md_file.relative_to(REPO_ROOT), link))

    if broken:
        print(f"check-doc-links: {len(broken)} broken link(s) found:")
        for source, link in broken:
            print(f"  {source}: {link}")
        return 1

    print("check-doc-links: all relative .md links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
