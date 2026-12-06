#!/usr/bin/env python3
"""Wiki Publisher (ADR-0026): pushes docs/wiki/*.md to MediaWiki.

Git remains the single source of truth (ADR-0022/ADR-0026) -- this script
only ever reads docs/wiki/ and writes to MediaWiki, never the reverse.
Nothing here is ever meant to be run in the other direction; MediaWiki
content that isn't a byte-for-byte render of a source file is expected to
be overwritten on the next publish, by design.

Usage:
  scripts/wiki-publish.py [--dry-run] [--force]

--dry-run   Show what would be published, change nothing.
--force     Publish every page even if its source checksum is unchanged.

Credentials come from compose/wiki/.env (gitignored), never from
config/mnemo/wiki-publisher.yml (non-secret settings only).
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import requests
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = REPO_ROOT / "config" / "mnemo" / "wiki-publisher.yml"
ENV_FILE = REPO_ROOT / "compose" / "wiki" / ".env"
STATE_FILE = REPO_ROOT / "generated" / "wiki-publish-state.json"
LOG_FILE = REPO_ROOT / "generated" / "reports" / "wiki-publish-last-run.log"


def load_env(path):
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- Markdown -> MediaWiki wikitext conversion -------------------------------
# Deliberately a best-effort converter scoped to the constructs actually used
# in docs/wiki/ (headings, bold, inline code, fenced code, tables, flat/
# nested lists, links) -- not a general-purpose Markdown engine. See
# docs/architecture/WIKI-PUBLISHER.md, "Conversion Limitations".

def convert_inline(line, title_map, current_dir):
    def link_sub(m):
        text, target = m.group(1), m.group(2)
        if target.startswith("http://") or target.startswith("https://"):
            return f"[{target} {text}]"
        target_path = target.split("#")[0]
        if not target_path:
            return text
        # Markdown link targets are relative to the *linking* file's own
        # directory, not to docs/wiki/ itself -- resolve before matching
        # against title_map, whose keys are all relative to docs/wiki/.
        resolved = (current_dir / target_path)
        resolved = Path(*[p for p in resolved.parts if p != "."])
        parts = []
        for part in resolved.parts:
            if part == ".." and parts:
                parts.pop()
            else:
                parts.append(part)
        resolved_str = str(Path(*parts)) if parts else target_path
        page = title_map.get(resolved_str)
        if page:
            return f"[[{page}|{text}]]" if page != text else f"[[{page}]]"
        return text

    line = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link_sub, line)
    line = re.sub(r"\*\*([^*]+)\*\*", r"'''\1'''", line)
    line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)
    return line


def convert_markdown(text, title_map, current_dir):
    lines = text.splitlines()
    out = []
    i = 0
    in_code = False
    in_table = False
    while i < len(lines):
        line = lines[i]

        if line.strip().startswith("```"):
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            i += 1
            continue
        if in_code:
            out.append(line)
            i += 1
            continue

        if line.strip() == "---":
            out.append("----")
            i += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            marker = "=" * level
            out.append(f"{marker} {convert_inline(heading.group(2), title_map, current_dir)} {marker}")
            i += 1
            continue

        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.match(r"^:?-+:?$", c) for c in cells):
                i += 1
                continue
            if not in_table:
                out.append('{| class="wikitable"')
                out.append("! " + " !! ".join(convert_inline(c, title_map, current_dir) for c in cells))
                in_table = True
            else:
                out.append("|-")
                out.append("| " + " || ".join(convert_inline(c, title_map, current_dir) for c in cells))
            i += 1
            continue
        elif in_table:
            out.append("|}")
            in_table = False

        list_match = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if list_match:
            indent, marker, content = list_match.groups()
            depth = len(indent) // 2 + 1
            bullet = "#" if re.match(r"^\d+\.$", marker) else "*"
            buffer = content.strip()
            i += 1
            # Absorb wrapped continuation lines: source Markdown wraps long
            # list items across multiple indented lines for readability,
            # but MediaWiki renders any line starting with whitespace as
            # preformatted text -- left unjoined, a continuation line broke
            # the list and rendered as an ugly monospace block instead of
            # flowing text. Found by auditing real rendered pages (e.g.
            # "Backups"), not assumed. Join into one logical line instead.
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^(\s*)([-*]|\d+\.)\s+", nxt):
                    break
                if re.match(r"^#{1,6}\s", nxt) or nxt.strip().startswith("|") or nxt.strip().startswith("```") or nxt.strip() == "---":
                    break
                if not nxt[:1].isspace():
                    break
                buffer += " " + nxt.strip()
                i += 1
            out.append(bullet * depth + " " + convert_inline(buffer, title_map, current_dir))
            continue

        out.append(convert_inline(line, title_map, current_dir))
        i += 1

    if in_table:
        out.append("|}")
    return "\n".join(out)


# --- Discovery ---------------------------------------------------------------

def first_h1(text):
    m = re.search(r"^#\s+(.*)$", text, re.MULTILINE)
    return m.group(1).strip() if m else None


PRIVATE_MARKER = "<!-- privat -->"


def is_private_article(rel, text):
    """ADR-0106: MediaWiki is readable without login -- private content
    must never go there. An article counts as private if it contains the line
    <!-- privat --> or its registered knowledge source
    (knowledge/sources/wiki-<slug>.json) is private by the same rule as the
    search (scripts/rag/core.py:is_private)."""
    if PRIVATE_MARKER in text:
        return True
    slug = "wiki-" + re.sub(r"[^a-z0-9]+", "-", str(rel.with_suffix("")).lower()).strip("-")
    src = REPO_ROOT / "knowledge" / "sources" / f"{slug}.json"
    if not src.exists():
        return False
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from rag import core
    try:
        return core.is_private(json.loads(src.read_text()))
    except (OSError, json.JSONDecodeError):
        return True  # im Zweifel nicht veroeffentlichen


def discover(source_dir, excluded, readme_target):
    files = sorted(source_dir.rglob("*.md"))
    title_map = {}
    entries = []
    for f in files:
        rel = f.relative_to(source_dir)
        if rel.name in excluded:
            continue
        text = f.read_text()
        if is_private_article(rel, text):
            print(f"übersprungen (privat, ADR-0106): {rel}")
            continue
        if rel.name == "README.md" and rel.parent == Path("."):
            page = readme_target
        else:
            page = first_h1(text) or rel.stem
        title_map[str(rel)] = page
        entries.append((rel, f, page))
    return entries, title_map


# --- MediaWiki API -------------------------------------------------------------

class MediaWikiClient:
    def __init__(self, base_url, user, password):
        self.api = base_url.rstrip("/") + "/api.php"
        self.session = requests.Session()
        self.user = user
        self.password = password
        self._csrf_token = None

    def login(self):
        r = self.session.get(self.api, params={
            "action": "query", "meta": "tokens", "type": "login", "format": "json",
        })
        token = r.json()["query"]["tokens"]["logintoken"]
        r = self.session.post(self.api, data={
            "action": "login", "lgname": self.user, "lgpassword": self.password,
            "lgtoken": token, "format": "json",
        })
        result = r.json().get("login", {}).get("result")
        if result != "Success":
            raise RuntimeError(f"MediaWiki login failed: {r.json()}")

    def edit(self, title, wikitext, summary):
        # Sprint 020 (performance audit): a MediaWiki CSRF token is valid
        # for the whole authenticated session, not per-edit -- this used
        # to be re-fetched via its own GET round-trip for every single
        # page, doubling the HTTP calls of any multi-page `mnemo wiki
        # publish` run for no benefit. Fetched once, lazily, on first
        # use; re-fetch only on an actual token-related failure below.
        if self._csrf_token is None:
            r = self.session.get(self.api, params={
                "action": "query", "meta": "tokens", "format": "json",
            })
            self._csrf_token = r.json()["query"]["tokens"]["csrftoken"]
        r = self.session.post(self.api, data={
            "action": "edit", "title": title, "text": wikitext,
            "summary": summary, "bot": 1, "token": self._csrf_token, "format": "json",
        })
        data = r.json()
        if "error" in data:
            if data["error"].get("code") == "badtoken" and self._csrf_token is not None:
                # Cached token turned out stale (e.g. session renewed
                # mid-run) -- clear and retry exactly once with a fresh
                # one, rather than failing the whole publish run.
                self._csrf_token = None
                return self.edit(title, wikitext, summary)
            raise RuntimeError(f"MediaWiki edit failed for '{title}': {data['error']}")
        return data["edit"]["result"]

    def delete(self, title, reason):
        """Delete a page whose Markdown source is gone (see main())."""
        if self._csrf_token is None:
            r = self.session.get(self.api, params={"action": "query", "meta": "tokens", "format": "json"})
            self._csrf_token = r.json()["query"]["tokens"]["csrftoken"]
        r = self.session.post(self.api, data={
            "action": "delete", "title": title, "reason": reason, "token": self._csrf_token, "format": "json",
        })
        data = r.json()
        if "error" in data and data["error"].get("code") != "missingtitle":   # already gone is fine
            raise RuntimeError(f"MediaWiki delete failed for '{title}': {data['error']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    config = yaml.safe_load(CONFIG_FILE.read_text())
    source_dir = REPO_ROOT / config["source_dir"]
    entries, title_map = discover(source_dir, set(config.get("excluded_files", [])),
                                   config["readme_target_page"])

    state = load_state()
    # Page title per article, so a page can be deleted once its source is gone
    # (the title comes from the file's first heading, which is gone with it).
    titel = state.setdefault("_titel", {})
    client = None
    if not args.dry_run:
        env = load_env(ENV_FILE)
        client = MediaWikiClient(config["mediawiki_url"], env["MEDIAWIKI_ADMIN_USER"],
                                  env["MEDIAWIKI_ADMIN_PASSWORD"])
        client.login()

    published, skipped, failed = [], [], []
    for rel, f, page in entries:
        text = f.read_text()
        digest = checksum(text)
        if not args.force and state.get(str(rel)) == digest:
            titel.setdefault(str(rel), page)
            skipped.append(page)
            continue
        wikitext = convert_markdown(text, title_map, rel.parent)
        if args.dry_run:
            print(f"[dry-run] would publish '{page}' <- {rel}")
            published.append(page)
            continue
        try:
            result = client.edit(page, wikitext, f"mnemo wiki publish: {rel}")
            print(f"published '{page}' <- {rel}: {result}")
            state[str(rel)] = digest
            titel[str(rel)] = page
            published.append(page)
        except Exception as e:
            print(f"FAILED '{page}' <- {rel}: {e}", file=sys.stderr)
            failed.append(page)

    # Articles deleted from docs/wiki/ stay in MediaWiki forever otherwise (found
    # 2026-12-06 with esphome.md). Only when the FILE is gone -- an article
    # skipped as private (ADR-0106) still exists and is left alone.
    deleted = []
    for rel in [r for r in state if not r.startswith("_") and not (source_dir / r).exists()]:
        page = titel.get(rel)
        if args.dry_run:
            print(f"[dry-run] would delete '{page or '?'}' (source {rel} is gone)")
            continue
        try:
            if page:
                client.delete(page, f"mnemo wiki publish: source {rel} removed")
                print(f"deleted '{page}' (source {rel} is gone)")
                deleted.append(page)
            else:
                print(f"source {rel} is gone, page title unknown -- delete by hand in MediaWiki", file=sys.stderr)
            state.pop(rel, None)
            titel.pop(rel, None)
        except Exception as e:
            print(f"FAILED deleting '{page}': {e}", file=sys.stderr)
            failed.append(page)

    if not args.dry_run:
        save_state(state)
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        LOG_FILE.write_text(
            f"published={len(published)} skipped={len(skipped)} deleted={len(deleted)} failed={len(failed)}\n"
            f"published pages: {', '.join(published) or '-'}\n"
            f"failed pages: {', '.join(failed) or '-'}\n"
        )

    print(f"\n{len(published)} published, {len(skipped)} unchanged/skipped, {len(failed)} failed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
