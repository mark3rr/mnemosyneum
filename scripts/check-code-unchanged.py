#!/usr/bin/env python3
"""Verify that a comment-only edit did not change any code (ADR-0134).

Purpose:
  Translating comments from German to English touches many files. This tool
  compares each changed file with its version in a Git revision (default:
  HEAD) after removing comments, and reports every file whose *code* differs.
  Only comments, docstrings and blank lines may change.

How it compares:
  - Python: abstract syntax trees with docstrings removed (exact).
  - Shell, YAML, Dockerfile, conf: lines with '#' comments removed.
  - JavaScript, PHP, CSS: '//' line comments and '/* */' blocks removed.
  - HTML and PHP: '<!-- -->' comments, plus '//' and '/* */' comments.
  The non-Python rules are heuristics (a '#' inside a string is treated like a
  comment on both sides, so it cancels out). Help texts printed by a program
  (usage strings, heredocs) count as code here -- such differences are listed
  so a human can confirm they are intended.

Usage:
  scripts/check-code-unchanged.py [--rev HEAD] [FILE ...]
  Without FILE arguments, all files changed against the revision are checked.
Exit code: 0 = only comments changed, 1 = code differences found.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# --- Comment stripping per language --------------------------------------------
HASH_SUFFIXES = {".sh", ".bash", ".yml", ".yaml", ".conf", ".service", ".timer",
                 ".toml", ".ini", ".env", ".txt", ""}
SLASH_SUFFIXES = {".js", ".php", ".css", ".ts", ".swift", ".c", ".h", ".cpp"}


def strip_python(src: str) -> str:
    """AST dump without docstrings -- independent of comments and formatting."""
    tree = ast.parse(src)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            body.pop(0)
            if not body:                 # keep the tree valid for an emptied body
                body.append(ast.Pass())
    return ast.dump(tree, include_attributes=False)


def strip_hash(src: str) -> str:
    out = []
    for line in src.splitlines():
        if line.lstrip().startswith("#!"):          # shebang is code
            out.append(line.strip())
            continue
        code = re.sub(r"(^|\s)#.*$", "", line).rstrip()
        if code.strip():
            out.append(code.strip())
    return "\n".join(out)


def strip_slash(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    out = []
    for line in src.splitlines():
        code = re.sub(r"(^|\s)//.*$", "", line).rstrip()
        if code.strip():
            out.append(code.strip())
    return "\n".join(out)


def strip_html(src: str) -> str:
    src = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    return strip_slash(src)


def normalize(path: str, src: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".py" or src.startswith("#!/usr/bin/env python"):
        return strip_python(src)
    # PHP templates mix PHP and HTML, so '<!-- -->' comments count as comments too.
    if suffix == ".php":
        # PHP also allows '#' line comments (used in MediaWiki settings files).
        src = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    if suffix in (".html", ".htm", ".xml", ".svg", ".php"):
        return strip_html(src)
    if suffix in SLASH_SUFFIXES:
        return strip_slash(src)
    return strip_hash(src)


# --- Git helpers ---------------------------------------------------------------
def changed_files(rev: str) -> list[str]:
    r = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", rev],
                       capture_output=True, text=True, check=True)
    return [f for f in r.stdout.splitlines() if (REPO / f).is_file()]


def old_version(rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{rev}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


# --- Main ----------------------------------------------------------------------
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args(argv)
    files = args.files or changed_files(args.rev)
    problems = 0
    for path in files:
        old = old_version(args.rev, path)
        if old is None:
            print(f"NEW       {path} (no previous version)")
            continue
        new = (REPO / path).read_text(errors="replace")
        try:
            same = normalize(path, old) == normalize(path, new)
        except SyntaxError as exc:
            print(f"SYNTAX    {path}: {exc}")
            problems += 1
            continue
        if same:
            print(f"OK        {path}")
        else:
            print(f"CODE DIFF {path}")
            problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
