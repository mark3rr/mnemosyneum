#!/usr/bin/env python3
"""
scripts/validate-knowledge-object.py

Authoritative validator for the Knowledge Architecture (ADR-0014),
Knowledge Source Registry (ADR-0016), Topic Registry (ADR-0018) and
Curator Registry (ADR-0020). Validates one or more JSON files against
knowledge-object.schema.json, knowledge-source.schema.json,
topic.schema.json or curator.schema.json.

Auto-selects the schema based on path (knowledge/sources/*.json ->
knowledge-source.schema.json; knowledge/topics/*.json ->
topic.schema.json; knowledge/curators/*.json -> curator.schema.json;
knowledge/<sammlung>/*.json -> knowledge-object.schema.json), or pass
--schema explicitly.

Beyond pure JSON Schema, also enforces one repository-level convention
that JSON Schema itself cannot express: a file's "id" field must match
its filename stem (knowledge/<sammlung>/<id>.json).

Usage:
  scripts/validate-knowledge-object.py <file.json> [<file.json> ...]
  scripts/validate-knowledge-object.py --all              # validate every
                                                            # tracked object
                                                            # and source
  scripts/validate-knowledge-object.py --schema <schema.json> <file.json>

Exit code 0 if everything validates, 1 otherwise. Errors are printed with
the failing file and the specific schema violation -- never a silent
truncated summary.
"""
import argparse
import functools
import json
import sys
from pathlib import Path

try:
    import jsonschema
    from jsonschema import Draft202012Validator, RefResolver
except ImportError:
    print(
        "ERROR: python3-jsonschema is not installed. "
        "Install it with: apt install python3-jsonschema "
        "(see docs/DECISIONS.md ADR-0016 for why this package was chosen).",
        file=sys.stderr,
    )
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = REPO_ROOT / "docs" / "knowledge" / "schema"
OBJECT_SCHEMA = SCHEMA_DIR / "knowledge-object.schema.json"
SOURCE_SCHEMA = SCHEMA_DIR / "knowledge-source.schema.json"
TOPIC_SCHEMA = SCHEMA_DIR / "topic.schema.json"
CURATOR_SCHEMA = SCHEMA_DIR / "curator.schema.json"
ALL_SCHEMAS = (OBJECT_SCHEMA, SOURCE_SCHEMA, TOPIC_SCHEMA, CURATOR_SCHEMA)
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"
TOPICS_DIR = KNOWLEDGE_DIR / "topics"
CURATORS_DIR = KNOWLEDGE_DIR / "curators"


def load_schema(schema_path: Path):
    with open(schema_path) as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def make_validator(schema_path: Path):
    # Sprint 020 (performance audit): --all (mnemo doctor's validation
    # path, run before every sprint/task start and after every mnemo
    # update) used to call this fresh per instance file -- each call
    # re-read and re-parsed all 4 schema files from disk, so validating
    # F files did 4*F schema reads where 4 would do. Only 4 distinct
    # schema_path values exist for the process's lifetime, so caching
    # the built Draft202012Validator per path is exact, not approximate
    # -- a schema file's own content never changes mid-run.
    schema = load_schema(schema_path)
    # Resolve $ref against a local store keyed by each schema's own $id, so
    # knowledge-source.schema.json's $ref to
    # knowledge-object.schema.json#/properties/sammlung resolves to the file
    # already on disk instead of jsonschema trying to fetch the $id's https://
    # URL over the network. Avoids duplicating the sammlung enum in two files.
    store = {}
    for other_path in ALL_SCHEMAS:
        other_schema = load_schema(other_path)
        if "$id" in other_schema:
            store[other_schema["$id"]] = other_schema
    resolver = RefResolver(base_uri=schema.get("$id", ""), referrer=schema, store=store)
    return Draft202012Validator(schema, resolver=resolver)


def schema_for(instance_path: Path) -> Path:
    try:
        rel = instance_path.resolve().relative_to(KNOWLEDGE_DIR.resolve())
    except ValueError:
        rel = None
    if rel is not None and rel.parts:
        if rel.parts[0] == "sources":
            return SOURCE_SCHEMA
        if rel.parts[0] == "topics":
            return TOPIC_SCHEMA
        if rel.parts[0] == "curators":
            return CURATOR_SCHEMA
    return OBJECT_SCHEMA


def validate_file(instance_path: Path, schema_path: Path) -> list[str]:
    """Returns a list of human-readable error strings; empty list means valid."""
    errors = []
    try:
        with open(instance_path) as f:
            instance = json.load(f)
    except json.JSONDecodeError as e:
        return [f"invalid JSON: {e}"]

    validator = make_validator(schema_path)
    for err in sorted(validator.iter_errors(instance), key=lambda e: e.path):
        location = "/".join(str(p) for p in err.path) or "(root)"
        errors.append(f"{location}: {err.message}")

    # Repository-level convention beyond JSON Schema: id must match filename.
    expected_id = instance_path.stem
    actual_id = instance.get("id") if isinstance(instance, dict) else None
    if actual_id != expected_id:
        errors.append(
            f"id mismatch: file is '{instance_path.name}' but id field is "
            f"'{actual_id}' (expected '{expected_id}')"
        )

    return errors


def discover_all() -> list[Path]:
    files = []
    if SOURCES_DIR.is_dir():
        files.extend(sorted(SOURCES_DIR.glob("*.json")))
    if TOPICS_DIR.is_dir():
        files.extend(sorted(TOPICS_DIR.glob("*.json")))
    if CURATORS_DIR.is_dir():
        files.extend(sorted(CURATORS_DIR.glob("*.json")))
    if KNOWLEDGE_DIR.is_dir():
        for sammlung_dir in sorted(KNOWLEDGE_DIR.iterdir()):
            if sammlung_dir.is_dir() and sammlung_dir.name not in ("sources", "topics", "curators"):
                files.extend(sorted(sammlung_dir.glob("*.json")))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--schema", type=Path, help="Explicit schema file to validate against")
    parser.add_argument("--all", action="store_true", help="Validate every file under knowledge/")
    args = parser.parse_args()

    targets = args.files
    if args.all:
        targets = discover_all()
        if not targets:
            print("No knowledge objects or sources found under knowledge/ -- nothing to validate.")
            return 0

    if not targets:
        parser.error("no files given (use --all to validate everything under knowledge/)")

    any_invalid = False
    for path in targets:
        schema_path = args.schema or schema_for(path)
        errors = validate_file(path, schema_path)
        if errors:
            any_invalid = True
            print(f"INVALID  {path} (against {schema_path.name})")
            for e in errors:
                print(f"         - {e}")
        else:
            print(f"OK       {path} (against {schema_path.name})")

    return 1 if any_invalid else 0


if __name__ == "__main__":
    sys.exit(main())
