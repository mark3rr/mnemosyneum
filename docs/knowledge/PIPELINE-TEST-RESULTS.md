# Knowledge Processing Pipeline — Test Results (Sprint 008, 2026-07-15)

Results for the scenarios required by Sprint 008, Aufgabe 6, run against
the live `Knowledge-Pipeline-Controller` and `Knowledge-Curator-Markdown-V1`
workflows via the same isolated-container method used in prior sprints
(`docker run --rm ... n8n execute --id=knowledgePipelineController`,
sharing the live `n8n` service's volumes and `ai-network`).

Two real implementation bugs were found and fixed *during* this testing —
recorded here rather than silently corrected, since they're exactly the
kind of thing "vollständige Pipeline" testing is supposed to catch.

---

## Bugs Found and Fixed

### Bug 1: Execute Workflow node dropped all but the first item

**Symptom**: with two sources both needing curation in one run, only the
first reached the Curator; the second silently vanished after "Phase 4-5:
Topic Resolution & Curator Selection".

**Cause**: n8n's Execute Workflow node defaults to `mode: "once"` ("Run
once with all items" — passes the whole item array into a *single*
sub-workflow execution). The sub-workflow's own logic only ever looked at
the first item.

**Fix**: set `mode: "each"` explicitly ("Run once for each item" — calls
the sub-workflow once per input item). Verified: a run with two due
sources now produces two independent Curator invocations.

### Bug 2: The final Controller node only processed one item

**Symptom**: even after Bug 1's fix, only one of two items reached the
final output.

**Cause**: the "Phase 8-14" Code node used `const item = $json` without
setting an explicit execution mode, defaulting to `runOnceForAllItems` —
in which `$json` resolves to only the first input item, silently
dropping the rest.

**Fix**: set `mode: "runOnceForEachItem"` on that node. Verified: both
items now independently reach Phase 8 through 14.

**Note**: `Knowledge-Curator-V3` (Sprint 007) has the same latent pattern
in its final node and was never caught because no Sprint 007 test
scenario had two "needs_processing" items reach that node in the same
execution. Not fixed retroactively (V3 is committed history, superseded
by this sprint's architecture) — flagged in `docs/TODO.md` as a documented,
known characteristic of that superseded workflow rather than silently
left unexplained.

### Bug 3 (design issue, not an n8n quirk): `source.curator` was dead data

Building the Curator Selection phase revealed that `source.curator`
(added in ADR-0016) was no longer read by anything — Curator Selection
resolves the Curator entirely from `source_type` via the Curator
Registry. Keeping `source.curator` would have meant two places recording
"which Curator handles this," able to silently disagree. Removed from
`knowledge-source.schema.json` (ADR-0020) rather than left as unused,
possibly-stale data.

---

## 1. Full Pipeline, Successful Processing

**Setup**: `mnemosyneum-charta`'s tracked checksum reset (simulating a
change without editing the real document, same technique as prior
sprints).

**Result**: all 14 phases executed in order (confirmed via phase-tagged
log lines and the final result). Produced a new Wissensobjekt
(`mnemosyneum-a-local-documented-ai-system-for-permanent-knowledge.json`),
curated by `Knowledge-Curator-Markdown-V1` (the new swappable Curator, not
`V3`), with:
- `chunks_prepared: 40` (real paragraph-based chunking of the actual
  Charta document)
- `embedding_model: "sentence-transformers/all-MiniLM-L6-v2"` (correctly
  resolved from the `architecture` Topic's `default_embedding_model`)
- a `generated/embedding-request-preview-*.json` file describing the
  prepared (not executed) embedding work
- `version: 3`, correctly superseding the prior object (`version: 2`,
  from Sprint 007), which was correctly marked `status: superseded`

Schema-valid per `scripts/validate-knowledge-object.py --all`.

## 2. Errors in Each Pipeline Phase

All four run together in one execution (see "Multiple Sources" below for
why this matters), each a temporary test source/topic removed afterward:

| Phase | Test | Result |
|---|---|---|
| 2 (Source Validation) | source with `topics: []` | `last_error`: "missing/empty field(s) topics" — never reached Phase 3 |
| 5 (Curator Selection) | source with `source_type: "pdf"` | `last_error`: "no active curator registered for source_type 'pdf'" — the direct proof Aufgabe 4's infrastructure works |
| 4 (Topic Resolution) | source referencing a nonexistent topic | `last_error`: "references unknown topic 'does-not-exist'" (also re-verified as part of "Resume After Failure", below) |
| 8 (Schema Validation) | topic with an invalid `default_sammlung` (written directly, bypassing the external validator, specifically to test the Controller's own write-gate) | LLM call succeeded, but the assembled object was rejected: "sammlung not in allowed set: not_a_real_sammlung" — **no file written** |

Phases 1, 3, 6-7, 9-14 don't have an independent failure mode in this
design (1 is enumeration; 3 is a decision, not a failure; 6-7's failure
path is covered by "curator failure" handling, exercised implicitly —
a Curator returning `status: "failed"` is handled by the Controller
identically to a schema failure, just with a different `last_error`
message; 9-14 are deterministic given already-valid data).

## 3. Resume After Failure

**Setup**: the Topic-Resolution-failure source (above) had its `topics`
corrected from `["does-not-exist"]` to `["architecture"]`, then the
pipeline was re-run.

**Result**: the same source that failed moments before now succeeded
cleanly — Discovery/Validation/Change Detection, Topic Resolution, Curator
Selection, the actual Curator call, Schema Validation, Versioning,
Chunk/Embedding Preparation and Storage all completed, producing a valid
Wissensobjekt. No manual cleanup was needed between the failing and
succeeding runs — the pipeline is naturally idempotent per source (a
failure never advances `last_known_checksum`, so the next run retries it
from scratch).

## 4. Skip Unchanged Sources

**Setup**: re-ran the pipeline immediately with no content changes.

**Result**: both real sources correctly reported `inactive_skipped`
(`knowledge-architecture-doc`) and `skipped_unchanged` (`mnemosyneum-charta`)
— Phase 4 onward never executed for either, confirmed by both never
appearing in the Topic Resolution node's output.

## 5. Multiple Topics

Unchanged from Sprint 007's finding, re-verified with the new pipeline:
`mnemosyneum-charta` (`topics: ["architecture", "project-vision"]`)
produces a Wissensobjekt with both Topics, `sammlung` resolved from the
primary (`architecture`).

## 6. Multiple Sources

**Setup**: the single test run under "Errors in Each Pipeline Phase" above
processed **six** sources in one execution: two real (one inactive-skip,
one unchanged-skip) and four temporary test sources, each hitting a
different failure phase.

**Result**: every source resolved to its own correct, independent
outcome. No cross-source interference — confirmed directly by Bug 1/2's
discovery and fix (before the fix, a second item's processing was
silently dropped; after the fix, all items independent and correct).

---

## Cleanup

All temporary test sources and the temporary test topic were removed
after testing. A slug collision was discovered during cleanup (see
below) and corrected before committing.

### Slug Collision (found during cleanup, not a pipeline bug)

One test source's LLM-generated title happened to slugify to the exact
same `id` as an already-existing, real Wissensobjekt
(`mnemosyneum-a-local-documented-and-portable-ai-knowledge-system`),
silently overwriting it (both objects concern the same source document,
so similar LLM-generated titles were likely). Caught by reviewing `git
diff` before committing, not by any automated check — `ARCHITECTURE.md`'s
Chunk/id section already documents this as a known, deliberately
unhandled limitation ("a naming problem to route around", not attempted).
Restored from git history and re-applied the one legitimate change it had
also carried (the Sprint 008 supersede-marking). No data was permanently
lost, but this is a real argument for `docs/TODO.md`'s existing
"collision handling" gap being worth closing before Curators run more
frequently or unattended.

## Infrastructure Check

`docker ps` confirmed all seven containers remained `Up` throughout
testing.
