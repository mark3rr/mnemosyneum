#!/usr/bin/env python3
# =============================================================================
# skill_register.py -- a lightweight skill register for Mnemosyneum (ADR-0189)
# -----------------------------------------------------------------------------
# What it is:
#   The engine behind `mnemo skill`. It installs a small extension ("skill")
#   from a Git repository (or a local folder) into the existing extension
#   points -- a dashboard tile or an Open WebUI tool -- without a foreign
#   marketplace. It fulfils area 6 of the agent-platform expansion
#   (docs/architecture/AUSBAU-AGENTENPLATTFORM.md).
#
# How it is called:
#   `mnemo skill <add|list|show|enable|disable|remove> ...` (scripts/mnemo)
#   execs this file. It is also importable for the offline tests
#   (scripts/skills/test_skill_register.py). Standard library only.
#
# Why it is built this way (the owner's rules, CLAUDE.md):
#   A skill from a third party is UNTRUSTED CODE. So, like foreign data, it is
#   kept strictly apart and is never executed on trust:
#     * A fetched skill is cloned into a QUARANTINE under generated/
#       (git-ignored) -- never into a tracked folder, never into Git, the
#       release package, backups or logs.
#     * `add` only fetches and reads the manifest; it runs NOTHING.
#     * Nothing is activated until the owner has reviewed it (`show`) and
#       explicitly enabled it (`enable`) -- the same two-step, review-before-act
#       pattern as the file tool (ADR-0173) and the local agent (ADR-0141).
#     * A dashboard-tile skill is pure, reviewed metadata (name/url/icon); it is
#       rendered into a generated, git-ignored dashboard-skills.js. No code runs.
#     * An openwebui-tool skill's code stays in the quarantine; enabling only
#       points the owner to paste it into Open WebUI, whose tools already run
#       sandboxed (container, read-only mounts, confirm-before-write, ADR-0173).
#       We never copy third-party code into the tracked tree.
#
# The skill manifest (skill.json at the repo/folder root) -- see the wiki
# page 02-dienste/skills.md for the full description:
#   { "name": "<slug>", "version": "0.1.0", "kind": "dashboard-tile|openwebui-tool",
#     "title": "...", "description": "...", "author": "...", "license": "...",
#     "title_en": "...", "description_en": "...",          (optional, bilingual)
#     # kind = dashboard-tile:
#     "tile": { "url": "https://...", "icon": "📶" },
#     # kind = openwebui-tool:
#     "entry": "tool.py", "requirements": ["pypdf"], "network": ["api.example.com"] }
# =============================================================================
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# --- Locations ---------------------------------------------------------------
# REPO_ROOT is two levels up from this file (scripts/skills/..).
REPO_ROOT = Path(__file__).resolve().parents[2]
# Everything the register writes lives under generated/ (git-ignored): the
# quarantine clones and the registry state never reach Git or the package.
SKILLS_DIR = REPO_ROOT / "generated" / "mnemo-skills"
QUARANTINE = SKILLS_DIR / "quarantine"
REGISTRY = SKILLS_DIR / "registry.json"
# The rendered tiles file sits next to the dashboard (git-ignored) and is
# loaded by index.html after dashboard-custom.js.
TILES_JS = REPO_ROOT / "services" / "system" / "mnemo-tools" / "dashboard" / "dashboard-skills.js"

VALID_KINDS = ("dashboard-tile", "openwebui-tool")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")   # slug: lowercase, dashes


# --- Small helpers -----------------------------------------------------------
def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _fail(msg: str) -> "SkillError":
    return SkillError(msg)


class SkillError(Exception):
    """A user-facing problem (bad manifest, unknown skill, ...). The CLI prints
    the message and exits non-zero; it is never a stack trace for the owner."""


# --- Registry (runtime state, git-ignored) -----------------------------------
def load_registry() -> dict:
    if REGISTRY.exists():
        try:
            data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise _fail(f"registry unreadable ({exc})")
        data.setdefault("skills", {})
        return data
    return {"skills": {}}


def save_registry(reg: dict) -> None:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")


# --- Manifest validation -----------------------------------------------------
def validate_manifest(m: dict) -> dict:
    """Return the manifest if it is well-formed, else raise SkillError. Kept
    strict on purpose: a malformed skill must be rejected before it is stored,
    not discovered half-installed."""
    if not isinstance(m, dict):
        raise _fail("skill.json is not an object")
    name = str(m.get("name", "")).strip()
    if not NAME_RE.match(name):
        raise _fail("'name' must be a slug (lowercase letters, digits, dashes), 2-40 chars")
    kind = m.get("kind")
    if kind not in VALID_KINDS:
        raise _fail(f"'kind' must be one of {', '.join(VALID_KINDS)}")
    if not str(m.get("title", "")).strip():
        raise _fail("'title' is required")

    if kind == "dashboard-tile":
        tile = m.get("tile")
        if not isinstance(tile, dict):
            raise _fail("a dashboard-tile needs a 'tile' object")
        url = str(tile.get("url", "")).strip()
        # Only http(s) targets: a tile is a link the dashboard opens; anything
        # else (javascript:, data:, file:) has no business in a tile.
        if not (url.startswith("http://") or url.startswith("https://")):
            raise _fail("tile.url must be an http(s) address")

    if kind == "openwebui-tool":
        entry = str(m.get("entry", "")).strip()
        if not entry:
            raise _fail("an openwebui-tool needs an 'entry' (the .py file to paste)")
        # The entry must stay inside the skill folder: no absolute path, no '..'.
        if entry.startswith("/") or ".." in Path(entry).parts:
            raise _fail("'entry' must be a relative path inside the skill, without '..'")
    return m


def read_manifest(folder: Path) -> dict:
    mf = folder / "skill.json"
    if not mf.is_file() or mf.is_symlink():
        raise _fail("no skill.json at the skill root")
    try:
        raw = json.loads(mf.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise _fail(f"skill.json unreadable ({exc})")
    return validate_manifest(raw)


# --- Fetching into quarantine ------------------------------------------------
def _fetch(source: str, ref: str | None, dest: Path) -> str:
    """Copy a local folder, or clone a Git source, into dest (which must not yet
    exist). Returns a short commit id for a clone, or 'local' for a folder.
    Runs no skill code; a clone executes no repo hooks (git clone never does)."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    src_path = Path(source).expanduser()
    if src_path.is_dir():
        # Local folder: copy without following symlinks out of the tree and
        # without carrying any .git along -- the quarantine is plain data.
        shutil.copytree(src_path, dest, symlinks=False,
                        ignore=shutil.ignore_patterns(".git"))
        return "local"

    # Otherwise treat it as a Git URL. Shallow, no prompt, no interaction.
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="true")
    cmd = ["git", "clone", "--depth", "1", "--no-tags"]
    if ref:
        cmd += ["--branch", ref]
    cmd += ["--", source, str(dest)]
    try:
        subprocess.run(cmd, env=env, check=True, capture_output=True, text=True, timeout=120)
        head = subprocess.run(["git", "-C", str(dest), "rev-parse", "--short", "HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError as exc:
        raise _fail(f"fetch failed: {(exc.stderr or exc.stdout or exc).strip()[:300]}")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise _fail(f"fetch failed: {exc}")
    # Drop the .git folder: the clone is quarantined data, not a working repo.
    shutil.rmtree(dest / ".git", ignore_errors=True)
    return head or "?"


# --- Commands ----------------------------------------------------------------
def add(source: str, ref: str | None = None) -> dict:
    """Fetch a skill into quarantine and record it as pending. Runs nothing."""
    # Fetch first into a temp slot, then read the manifest to learn the name.
    staging = QUARANTINE / "_staging"
    commit = _fetch(source, ref, staging)
    try:
        manifest = read_manifest(staging)
    except SkillError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    name = manifest["name"]
    final = QUARANTINE / name
    if final.exists():
        shutil.rmtree(final)
    staging.rename(final)

    # Record the quarantine path relative to the repo when it sits inside it
    # (the normal case); fall back to absolute (e.g. under test redirection).
    try:
        quarantine_path = str(final.relative_to(REPO_ROOT))
    except ValueError:
        quarantine_path = str(final)

    reg = load_registry()
    entry = reg["skills"].get(name, {})
    entry.update({"manifest": manifest, "source": source, "ref": ref or "",
                  "commit": commit, "state": "pending",
                  "added": entry.get("added", _now()), "updated": _now(),
                  "quarantine": quarantine_path})
    reg["skills"][name] = entry
    save_registry(reg)
    return entry


def show(name: str) -> dict:
    reg = load_registry()
    entry = reg["skills"].get(name)
    if not entry:
        raise _fail(f"unknown skill: {name}")
    folder = QUARANTINE / name
    files = sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()) \
        if folder.is_dir() else []
    return {"entry": entry, "files": files, "folder": str(folder)}


def enable(name: str) -> dict:
    """Activate a reviewed skill. Tiles are rendered; tool code is only pointed
    to for the owner to paste into Open WebUI (never copied into the tree)."""
    reg = load_registry()
    entry = reg["skills"].get(name)
    if not entry:
        raise _fail(f"unknown skill: {name}")
    # Re-validate: the quarantine could have been tampered with since `add`.
    manifest = read_manifest(QUARANTINE / name)
    entry["manifest"] = manifest
    entry["state"] = "enabled"
    entry["updated"] = _now()
    save_registry(reg)
    if manifest["kind"] == "dashboard-tile":
        render_tiles(reg)
    return entry


def disable(name: str) -> dict:
    reg = load_registry()
    entry = reg["skills"].get(name)
    if not entry:
        raise _fail(f"unknown skill: {name}")
    entry["state"] = "disabled"
    entry["updated"] = _now()
    save_registry(reg)
    render_tiles(reg)          # drop its tile if it had one
    return entry


def remove(name: str) -> None:
    reg = load_registry()
    if name not in reg["skills"]:
        raise _fail(f"unknown skill: {name}")
    shutil.rmtree(QUARANTINE / name, ignore_errors=True)
    del reg["skills"][name]
    save_registry(reg)
    render_tiles(reg)


def list_skills() -> list[dict]:
    reg = load_registry()
    out = []
    for name, e in sorted(reg["skills"].items()):
        m = e.get("manifest", {})
        out.append({"name": name, "kind": m.get("kind", "?"),
                    "state": e.get("state", "?"), "title": m.get("title", ""),
                    "version": m.get("version", "")})
    return out


# --- Tile rendering (generated, git-ignored) ---------------------------------
def render_tiles(reg: dict | None = None) -> str:
    """(Re)write dashboard-skills.js from the enabled dashboard-tile skills.
    Every value goes through json.dumps, so a manifest string cannot inject
    JavaScript into the dashboard."""
    reg = reg or load_registry()
    tiles = []
    for name, e in sorted(reg["skills"].items()):
        m = e.get("manifest", {})
        if e.get("state") != "enabled" or m.get("kind") != "dashboard-tile":
            continue
        t = m.get("tile", {})
        tile = {"name": m.get("title", name), "url": t.get("url", "")}
        if m.get("title_en"):
            tile["name_en"] = m["title_en"]
        if m.get("description"):
            tile["description"] = m["description"]
        if m.get("description_en"):
            tile["description_en"] = m["description_en"]
        if t.get("icon"):
            tile["icon"] = t["icon"]
        tiles.append(tile)

    lines = ["// GENERATED by `mnemo skill` -- do not edit by hand.",
             "// Tiles of the enabled dashboard-tile skills (ADR-0189).",
             "// Loaded by index.html after dashboard-custom.js; absent when no skill is enabled.",
             "(window.DASHBOARD_CONFIG = window.DASHBOARD_CONFIG || { services: [] }).services.push("]
    body = ",\n".join("  " + json.dumps(t, ensure_ascii=False) for t in tiles)
    lines.append(body + ("," if body else ""))
    lines.append(");")
    text = "\n".join(l for l in lines if l is not None) + "\n"
    TILES_JS.parent.mkdir(parents=True, exist_ok=True)
    TILES_JS.write_text(text, encoding="utf-8")
    return text


# --- CLI ---------------------------------------------------------------------
def _print_list(rows: list[dict]) -> None:
    if not rows:
        print("No skills installed. Add one: mnemo skill add <git-url|folder>")
        return
    for r in rows:
        print(f"  {r['state']:<8} {r['kind']:<15} {r['name']}  {r['title']}"
              + (f"  v{r['version']}" if r['version'] else ""))


def _print_added(entry: dict) -> None:
    m = entry["manifest"]
    print(f"Fetched '{m['name']}' ({m['kind']}) into quarantine -- NOT active yet.")
    print(f"  title:   {m.get('title', '')}")
    if m.get("author"):
        print(f"  author:  {m['author']}  license: {m.get('license', '?')}")
    if m["kind"] == "openwebui-tool":
        if m.get("requirements"):
            print(f"  needs:   pip {', '.join(m['requirements'])}")
        if m.get("network"):
            print(f"  network: {', '.join(m['network'])}")
    print(f"Review it:  mnemo skill show {m['name']}")
    print(f"Then:       mnemo skill enable {m['name']}")


def _print_show(info: dict) -> None:
    e, m = info["entry"], info["entry"]["manifest"]
    print(json.dumps(m, ensure_ascii=False, indent=2))
    print(f"\nsource:  {e.get('source')}  ref: {e.get('ref') or '-'}  commit: {e.get('commit')}")
    print(f"state:   {e.get('state')}")
    print(f"folder:  {info['folder']}")
    print("files:   " + (", ".join(info["files"]) or "(none)"))
    if m["kind"] == "openwebui-tool":
        print(f"\nReview the entry file before enabling:\n  {info['folder']}/{m['entry']}")


def _print_enabled(entry: dict) -> None:
    m = entry["manifest"]
    if m["kind"] == "dashboard-tile":
        print(f"Enabled tile '{m['name']}'. The dashboard shows it on next open "
              "(no restart; it loads dashboard-skills.js fresh).")
    else:
        folder = QUARANTINE / m["name"]
        print(f"Marked '{m['name']}' enabled. Open WebUI tools are activated by the owner:")
        print(f"  1. Open the file: {folder}/{m['entry']}")
        print("  2. In Open WebUI (Admin -> Werkzeuge), paste it and enable it for yourself.")
        if m.get("requirements"):
            print(f"  Note: it declares requirements: {', '.join(m['requirements'])}")


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: mnemo skill <add|list|show|enable|disable|remove> [args]", file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "list":
            _print_list(list_skills())
        elif cmd == "add":
            if not rest:
                raise _fail("usage: mnemo skill add <git-url|folder> [ref]")
            _print_added(add(rest[0], rest[1] if len(rest) > 1 else None))
        elif cmd == "show":
            if not rest:
                raise _fail("usage: mnemo skill show <name>")
            _print_show(show(rest[0]))
        elif cmd == "enable":
            if not rest:
                raise _fail("usage: mnemo skill enable <name>")
            _print_enabled(enable(rest[0]))
        elif cmd == "disable":
            if not rest:
                raise _fail("usage: mnemo skill disable <name>")
            disable(rest[0])
            print(f"Disabled '{rest[0]}'.")
        elif cmd == "remove":
            if not rest:
                raise _fail("usage: mnemo skill remove <name>")
            remove(rest[0])
            print(f"Removed '{rest[0]}' (quarantine deleted).")
        else:
            raise _fail(f"unknown subcommand: {cmd}")
    except SkillError as exc:
        print(f"mnemo skill: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
