#!/usr/bin/env python3
"""Keep private and personal knowledge out of git (ADR-0140, amends ADR-0014).

Runs on the host, after scripts/privat-sync.py (knowledge-pipeline-run.sh) and
by hand: scripts/privat-git.py [--dry-run]

What counts as private/personal -- the same rule the search uses
(core.is_private, ADR-0106), plus everything that comes from the owner's own
conversations even if its topic is public:
  - knowledge objects and sources that core.is_private() marks private
    (tag "privat" or private topic, unless tagged "oeffentlich"),
  - knowledge objects and sources whose document lies under a personal
    source folder (imported chats, Claude sessions -- PERSONAL_PREFIXES),
  - the documents (docs/...) those private objects point to.

How: the paths are written into a marked block of .git/info/exclude. That file
is local and never committed -- a committed .gitignore listing them would put
the file names (which are titles of personal documents) into git
after all. Paths that are still tracked are removed from the index only
(git rm --cached); the files stay on disk. The removal still has to be
committed. The folders in PERSONAL_PREFIXES are also in the committed
.gitignore, as folder names carry nothing personal.

Older commits keep their content; purging the history is a separate step.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from rag import core  # noqa: E402  -- one shared definition of "private"

# --- Configuration -----------------------------------------------------------
KNOWLEDGE = REPO_ROOT / "knowledge"
NON_OBJECT_DIRS = {"sources", "topics", "curators"}
# The owner's own conversations: personal even when the topic is public.
PERSONAL_PREFIXES = ("docs/externe-quellen/llm-import/", "docs/externe-quellen/claude-sitzungen/")
EXCLUDE_FILE = REPO_ROOT / ".git" / "info" / "exclude"
BLOCK_BEGIN = "# >>> privat-git.py (ADR-0140) -- generated, do not edit"
BLOCK_END = "# <<< privat-git.py"


# --- Collect private paths ---------------------------------------------------
def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _personal(uri: str) -> bool:
    return any((uri or "").startswith(p) for p in PERSONAL_PREFIXES)


def private_paths() -> set[str]:
    """Repo-relative paths of all private/personal knowledge files and docs."""
    topics = core.private_topic_ids()
    files = list((KNOWLEDGE / "sources").glob("*.json"))
    for d in KNOWLEDGE.iterdir():
        if d.is_dir() and d.name not in NON_OBJECT_DIRS:
            files.extend(d.glob("*.json"))
    paths: set[str] = set()
    for f in files:
        d = _load(f)
        if not d:
            continue
        doc = d.get("document_ref") or d.get("uri") or ""
        if core.is_private(d, topics) or _personal(doc):
            paths.add(str(f.relative_to(REPO_ROOT)))
            # The document itself, when it lives in the repo (not a URL).
            if doc.startswith("docs/") and (REPO_ROOT / doc).is_file():
                paths.add(doc)
    return paths


# --- Write the local exclude block and untrack -------------------------------
def write_exclude(paths: set[str]) -> None:
    text = EXCLUDE_FILE.read_text() if EXCLUDE_FILE.exists() else ""
    if BLOCK_BEGIN in text:  # replace the previous block, keep everything else
        head, rest = text.split(BLOCK_BEGIN, 1)
        text = head + (rest.split(BLOCK_END, 1)[1].lstrip("\n") if BLOCK_END in rest else "")
    block = "\n".join([BLOCK_BEGIN, *("/" + p for p in sorted(paths)), BLOCK_END])
    EXCLUDE_FILE.write_text(text.rstrip("\n") + ("\n\n" if text.strip() else "") + block + "\n")


def tracked(paths: set[str]) -> list[str]:
    out = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", "knowledge", "docs"],
                         capture_output=True, check=True).stdout.decode()
    return sorted(set(out.split("\0")) & paths)


def untrack(paths: list[str]) -> None:
    # In batches: thousands of paths would exceed the command-line limit.
    for i in range(0, len(paths), 500):
        subprocess.run(["git", "-C", str(REPO_ROOT), "rm", "-q", "--cached", "--", *paths[i:i + 500]], check=True)


# --- Start -------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Private/personal knowledge out of git (ADR-0140)")
    ap.add_argument("--dry-run", action="store_true", help="only report, change nothing")
    args = ap.parse_args()
    paths = private_paths()
    still = tracked(paths)
    if not args.dry_run:
        write_exclude(paths)
        if still:
            untrack(still)
    verb = "would untrack" if args.dry_run else "untracked (commit pending)"
    print(f"privat-git: {len(paths)} private/personal files excluded locally, {len(still)} {verb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
