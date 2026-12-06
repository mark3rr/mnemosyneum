#!/usr/bin/env python3
"""List code files that still contain German comments (ADR-0134).

Purpose:
  Code and comments in Mnemosyneum are English. Existing German comments are
  translated step by step; this tool shows how many remain and where, so the
  migration can be tracked and finished.

Heuristic:
  A comment line (Python/shell/YAML '#', JS/PHP/CSS '//' or block comments,
  docstring lines) counts as German if it contains umlauts/eszett or at least
  two common German function words. User-facing strings (UI texts) are not
  comments and are ignored -- the interface stays German until it is
  translatable.

Usage:
  scripts/find-german-comments.py            per-file counts, most first
  scripts/find-german-comments.py --short    one summary line
  scripts/find-german-comments.py FILE ...   only these files
Only files that are part of the installation package are checked by default
(git-tracked files under scripts/, services/, compose/, alexa/, apple-connector/).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CODE_SUFFIXES = {".py", ".sh", ".js", ".php", ".css", ".html", ".yml", ".yaml",
                 ".service", ".timer", ".conf", ".swift"}
ROOTS = ("scripts/", "services/", "compose/", "alexa/", "apple-connector/")

GERMAN_WORDS = re.compile(
    r"\b(der|die|das|und|nicht|wird|werden|für|fuer|ist|sind|mit|auf|beim|"
    r"wenn|dann|noch|auch|nur|oder|kein|keine|damit|weil|sonst|hier|dort|"
    r"eigene[nrs]?|ueber|über|muss|soll|kann|bleibt)\b", re.I)
UMLAUT = re.compile(r"[äöüÄÖÜß]")
COMMENT = re.compile(r"^\s*(#(?!!)|//|\*|/\*|<!--)|\s(#|//)\s")


def is_german(text: str) -> bool:
    return bool(UMLAUT.search(text)) or len(GERMAN_WORDS.findall(text)) >= 2


def comment_lines(path: Path) -> list[str]:
    """Rough comment extraction: comment lines, Python docstring lines and the
    inside of multi-line /* ... */ and <!-- ... --> blocks.

    Two gaps found in the revision of 2026-12-06: a one-line docstring (three
    quotes on both ends of one line) has an even number of quote groups and
    slipped through (81 German ones), and block-comment lines without a
    leading "*" were not seen."""
    lines, in_doc, in_block = [], False, False
    for line in path.read_text(errors="replace").splitlines():
        stripped = line.strip()
        if path.suffix == ".py":
            quotes = stripped.count('"""')
            if quotes % 2 == 1:
                in_doc = not in_doc
                lines.append(stripped)
                continue
            if quotes >= 2 and stripped.startswith('"""'):   # one-line docstring
                lines.append(stripped)
                continue
        elif path.suffix in (".js", ".php", ".css", ".html", ".swift"):
            # Only a line that STARTS a block counts -- "cache/**" in a UI text
            # is no comment.
            opened = stripped.startswith(("/*", "<!--"))
            closed = "*/" in stripped or "-->" in stripped
            if in_block or opened:
                lines.append(stripped)
                in_block = (in_block or opened) and not closed
                continue
        if in_doc or COMMENT.search(line):
            lines.append(stripped)
    return lines


def tracked_files() -> list[Path]:
    out = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True,
                         text=True, check=True).stdout.splitlines()
    return [REPO / f for f in out if f.startswith(ROOTS) and Path(f).suffix in CODE_SUFFIXES]


def main(argv: list[str]) -> int:
    short = "--short" in argv
    files = [Path(a).resolve() for a in argv if not a.startswith("--")] or tracked_files()
    counts = []
    for f in files:
        if f.is_file():
            n = sum(1 for line in comment_lines(f) if is_german(line))
            if n:
                counts.append((n, f.relative_to(REPO)))
    counts.sort(reverse=True)
    if short:
        print(f"{len(counts)} files with German comments, {sum(n for n, _ in counts)} lines")
    else:
        for n, f in counts:
            print(f"{n:5d}  {f}")
        print(f"\n{len(counts)} files, {sum(n for n, _ in counts)} German comment lines")
    return 1 if counts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
