# Topic Registry & Knowledge-Curator-V3 — Test Results (Sprint 007, 2026-07-15)

Results for the seven scenarios required by Sprint 007, Aufgabe 6, plus two
additional failure-mode tests specific to this sprint's new topic
resolution step. Runs executed the same way as `CURATOR-V2-TEST-RESULTS.md`
(Sprint 006): an isolated container sharing the live `n8n` service's
volumes and `ai-network`, running `knowledgeCuratorV3`.

---

## 1. New Topic

**Setup**: created `knowledge/topics/technology.json`, `architecture.json`,
`project-vision.json` (real content, not throwaway fixtures — see below).

**Result**: all three pass `scripts/validate-knowledge-object.py` against
`topic.schema.json`. `scripts/topic-relations.py` confirms no referential
errors.

## 2. Nested Topics

**Setup**: `technology` (top-level, `parent_topic: null`), `architecture`
(`parent_topic: "technology"`).

**Result**: `scripts/topic-relations.py` correctly computed
`technology.child_topics == ["architecture"]` without it being hand-authored
(verified by deleting it and re-running: recomputed identically). Negative
tests: a broken `parent_topic` reference and a 2-node cycle
(`technology` ↔ `architecture`) were both deliberately introduced and both
correctly detected by `--check`, then reverted.

## 3. Multiple Topics per Knowledge Source

**Setup**: `mnemosyneum-charta`'s `topics` set to
`["architecture", "project-vision"]` during migration (see scenario 5).

**Result**: `scripts/topic-relations.py`'s report correctly lists
`mnemosyneum-charta` under both `architecture` and `project-vision`'s
`sources`.

## 4. Multiple Topics per Wissensobjekt

**Setup**: same source, processed by `Knowledge-Curator-V3`.

**Result**: the produced Wissensobjekt has
`"topics": ["architecture", "project-vision"]`, schema-valid. `sammlung`
was resolved from `topics[0]` ("architecture") → `"it"`, matching that
Topic's `default_sammlung`.

## 5. Migration of Existing Sources

**Setup**: `mnemosyneum-charta.json` and `knowledge-architecture-doc.json`
(Sprint 006) had direct `sammlung`/`kategorie` fields, now removed from the
schema entirely.

**Result**: both migrated in place to a `topics` array (`kategorie:
"Architecture"` → `topics: ["architecture"]`, `mnemosyneum-charta`
additionally tagged `project-vision`), `curator` bumped to
`Knowledge-Curator-V3`, config `version` incremented (2, a meaningful
config edit). Both pass `knowledge-source.schema.json` validation
afterward. A clean run of `Knowledge-Curator-V3` against both (unchanged
content) correctly produced `inactive_skipped` /
`skipped_unchanged` — proving the migrated data works with the new
Curator without reprocessing anything unnecessarily.

## 6. Migration of Existing Wissensobjekte

**Setup**: the one existing Wissensobjekt from Sprint 006 had a `kategorie`
field, now removed from the schema.

**Result**: migrated in place to `"topics": ["architecture",
"project-vision"]` (a schema migration of existing valid knowledge, not a
re-curation — `curator` field deliberately left as
`Knowledge-Curator-V2`, the historically accurate record of who actually
produced it). Passes `knowledge-object.schema.json` validation afterward.

## 7. Migration of the Curator

**Setup**: `Knowledge-Curator-V3` built to read Topics via the registry
instead of assuming `sammlung`/`kategorie` directly, plus this sprint's
Aufgabe 5 items (supersedes-linking, auto-versioning).

**Result**, tested by forcibly invalidating `mnemosyneum-charta`'s
`last_known_checksum` (simulating a content change without editing the
real Charta document) and re-running:

- A **new** Wissensobjekt was produced:
  `mnemosyneum-a-local-documented-and-portable-ai-knowledge-system.json`,
  `version: 2`, `relations: [{"type": "supersedes", "target_id":
  "mnemosyneum-a-local-documented-ai-knowledge-system"}]`.
- The **prior** object was updated in place:
  `status: "superseded"`, `superseded_by:` the new object's id — the
  *only* case in this project where an existing Wissensobjekt file is
  modified after creation, and it's exactly the case ADR-0014 anticipated
  (marking supersession), not an in-place content edit.
- `mnemosyneum-charta.json`'s registry entry was updated:
  `last_wissensobjekt_id` now points at the new object,
  `last_known_checksum` restored to the real (unchanged) content's hash.
- Both objects pass schema validation; `topics` inherited correctly on the
  new object.

---

## Additional Tests: Topic Resolution Failure Modes

Not explicitly required by Aufgabe 6 but directly exercising this sprint's
core promise ("keine fachlichen Annahmen mehr im Curator") — both via
temporary test sources, removed after testing.

### Unknown Topic

**Setup**: a source with `"topics": ["does-not-exist"]`.

**Result**: `needs_processing` at the checksum stage (content was
readable), but `Resolve Topics` caught the unknown reference before any
LLM call: `last_error: "topic resolution failed: references unknown topic
'does-not-exist'"`. No Wissensobjekt written.

### Inactive Topic

**Setup**: a temporary `test-inactive-topic` (`active: false`) and a
source referencing only that Topic.

**Result**: same outcome — `last_error: "topic resolution failed:
references inactive topic 'test-inactive-topic'"`, no LLM call, no file
written. Confirms an inactive Topic is rejected for new curation exactly
as `TOPIC-REGISTRY.md` specifies, without a crash or silent fallback.

---

## Cleanup

All temporary test sources/topics were removed after testing. Final state:
2 real Source Registry entries, 3 real Topics, 2 real Wissensobjekte (one
active, one superseded) — all passing `scripts/validate-knowledge-object.py
--all` and `scripts/topic-relations.py`.

## Infrastructure Check

`docker ps` confirmed all seven containers remained `Up` throughout
testing; none were restarted by the isolated test containers.
