# Knowledge Processing Pipeline

The generic, source-type-independent process that turns a registered
Knowledge Source into a Wissensobjekt. See ADR-0020 for the decision
record. Every phase below is documented with its input, output, and
failure behavior; together they replace what used to be one monolithic
Curator workflow (`Knowledge-Curator-V1`/`V2`/`V3`) with a clear separation
between **orchestration** (the Pipeline Controller, no domain knowledge)
and **content-specific work** (a Curator, swappable per `source_type`).

---

# Architecture at a Glance

```
Knowledge-Pipeline-Controller (workflows/)
  Phase 1  Source Discovery
  Phase 2  Source Validation
  Phase 3  Change Detection
  Phase 4  Topic Resolution
  Phase 5  Curator Selection          ─┐
                                       │ Execute Workflow (dynamic id,
  ┌────────────────────────────────────┘  mode: "each")
  ▼
Knowledge-Curator-<Type>-V<N> (workflows/, swappable per source_type)
  Phase 6  Content Extraction
  Phase 7  Knowledge Object Generation
  ┌────────────────────────────────────┐
  ▼                                    │ (returns to the Controller)
Knowledge-Pipeline-Controller  ────────┘
  Phase 8  Schema Validation
  Phase 9  Versioning
  Phase 10 Chunk Preparation
  Phase 11 Embedding Preparation
  Phase 12 Storage Preparation
  Phase 13 Status Update
  Phase 14 Logging (cross-cutting, every phase above logs its own outcome)
```

The Controller and a Curator are two separate n8n workflows. The
Controller invokes the Curator selected in Phase 5 via a core n8n
**Execute Workflow** node, with the target workflow's id resolved
*dynamically* from an expression (`={{ $json.curator_workflow_id }}`) —
not picked at design time. This is what makes "der Curator wird zu einem
austauschbaren Verarbeitungsschritt" (Aufgabe 3) literal, not just a
turn of phrase: swapping a Curator means registering a different
workflow id in the Curator Registry, not editing the Controller.

---

# The 14 Phases

## Phase 1 — Source Discovery

**Input:** none (reads the filesystem). **Output:** every entry in
`knowledge/sources/*.json`, tagged `inactive_skipped` if `active: false`.
**Implementation:** `Knowledge-Pipeline-Controller`, node "Phase 1-3:
Discovery, Validation, Change Detection". No domain knowledge — this is a
directory listing.

## Phase 2 — Source Validation

**Input:** one active Source Registry entry. **Output:** either it
proceeds (required fields present: `id`, `source_type`, `uri`, `topics`;
`uri` resolvable; content exists on disk) or it's rejected with
`last_error` recorded and `status: failed_validation` /
`failed_unreadable`. **Failure is fail-closed**: no further phase runs for
this source. Same node as Phase 1.

## Phase 3 — Change Detection

**Input:** a validated source's raw file bytes. **Output:** SHA-256 of the
raw bytes, compared against `last_known_checksum`. Unchanged → `skipped`
(no further phase runs, `last_successful_run` still updated — a skip is a
successful outcome). Changed or first run → proceeds with `status:
needs_processing`. Deliberately computed on **raw bytes**, not
type-specific extracted text — checksumming needs no knowledge of the
source's format, so it stays in the Controller. Same node as Phase 1-2.

## Phase 4 — Topic Resolution

**Input:** a due source's `topics` array. **Output:** every referenced
Topic loaded and confirmed `active` (fail-closed otherwise —
`last_error`, same pattern as Phase 2), the first (primary) Topic's
`default_sammlung` and `default_prompt` extracted for later phases.
**Implementation:** node "Phase 4-5: Topic Resolution & Curator
Selection". Still no domain knowledge — a Topic Registry lookup, not a
judgment call.

## Phase 5 — Curator Selection

**Input:** the source's `source_type`. **Output:** the Curator Registry
(`knowledge/curators/*.json`) is scanned for an entry with `active: true`
and `source_type` in its `supported_source_types` — its `workflow_id`,
`name` and `version` are carried forward. No active Curator registered
for this `source_type` → fail-closed (`last_error`), same as every other
phase. This is the phase that makes Aufgabe 4's 9 stub Curators
meaningful: a `pdf` source correctly and cleanly fails here today (see
`docs/knowledge/PIPELINE-TEST-RESULTS.md`), exactly as it should until a
real PDF Curator is registered and activated.

## Phase 6 — Content Extraction

**Input:** the resolved file path. **Output:** the Dokument as plain text.
**This is where a Curator's implementation is genuinely type-specific** —
`Knowledge-Curator-Markdown-V1` reads UTF-8 text directly; a future PDF
Curator would run text extraction here instead, a future audio Curator
would transcribe. **Implementation:** the *selected Curator's own
workflow*, not the Controller — this is the whole point of Curator
Selection.

## Phase 7 — Knowledge Object Generation

**Input:** the extracted Dokument text, the effective system prompt
(Topic's `default_prompt` or the Curator's own default). **Output:**
`{title, summary, keywords, importance}` via an LLM with structured
output (unchanged pattern from `Knowledge-Curator-V1`/`V2`/`V3`) —
**never** a `sammlung`/`topics`/`kategorie` value; those are Controller-
resolved, not re-derived here. **Implementation:** the selected Curator's
own workflow, `AI Agent` + `Ollama Chat Model` + `Structured Output
Parser` nodes.

## Phase 8 — Schema Validation

**Input:** the assembled candidate Wissensobjekt (Curator's content
fields + Controller-resolved `sammlung`/`topics`/`source`/`curator`/etc.).
**Output:** validated against `knowledge-object.schema.json`'s actual
rules (hand-matched in JS, same reasoning as ADR-0017: the schema is
simple enough that a faithful hand-written check is more robust here than
reaching for tooling this container doesn't have). **Invalid → nothing is
written**, `last_error` records why — the direct, tested proof that
"Ungültige Wissensobjekte dürfen nicht gespeichert werden" holds even
when every earlier phase succeeded (see the `test-schema-fail` scenario,
`PIPELINE-TEST-RESULTS.md`). **Implementation:** node "Phase 8-14:
Validate, Version, Prepare, Store, Update, Log", back in the Controller.

## Phase 9 — Versioning

**Input:** the source's `last_wissensobjekt_id`. **Output:** if set, the
prior Wissensobjekt is read, the new object's `version` becomes
`prior + 1` and a `{"type": "supersedes", "target_id": <prior id>}`
relation is added; if unset, `version: 1`. Same Controller node.

## Phase 10 — Chunk Preparation

**Input:** the Dokument text (returned by the Curator alongside its
generated content). **Output:** an array of `{id, sequence, token_count}`
references (ADR-0014's Chunk entity) — **not** chunk text, which is never
committed. Current strategy: paragraph-based splitting (blank-line
separated), a reasonable generic default; per-source-type chunking
strategy refinement (ADR-0014 mentions Markdown-by-heading,
transcript-by-time-window) is a documented future refinement point, not
implemented now. Same Controller node.

## Phase 11 — Embedding Preparation

**Input:** the prepared Chunks, the primary Topic's
`default_embedding_model`. **Output:** a *description* of the embedding
work that would be done — model name, Sammlung, one entry per chunk —
written to `generated/embedding-request-preview-<id>.json` for
inspection. **No embedding model is called, no vector is computed** —
Aufgabe 5 is explicit that this stops immediately before that step. Same
Controller node.

## Phase 12 — Storage Preparation

**Input:** the validated Wissensobjekt. **Output:** `knowledge/<sammlung>/`
created if needed, the object written to
`knowledge/<sammlung>/<id>.json`. If this Wissensobjekt supersedes a prior
one, that prior object's `status`/`superseded_by` are updated in place
(the one sanctioned exception to "never edited after creation" — see
ADR-0014/ADR-0019). Same Controller node.

## Phase 13 — Status Update

**Input:** the run's outcome. **Output:** the Source Registry entry's
`last_successful_run`, `last_known_checksum`, `last_wissensobjekt_id` and
`last_error` are updated to reflect what actually happened. Same
Controller node.

## Phase 14 — Logging

Cross-cutting, not a discrete step: every phase above logs its own
outcome via a consistent `[Pipeline] [<phase>] [<source_id>] <message>`
line (visible in n8n's execution console output/logs). No new logging
infrastructure — same principle `CURATOR-FRAMEWORK.md` already
established (n8n's own execution history is sufficient at this project's
scale).

---

# What the Controller Never Does

- Read or interpret a Dokument's content (Phases 6-7 only, inside a
  Curator).
- Decide a `sammlung`, `topics`, `kategorie`, `title`, `summary`,
  `keywords` or `importance` value — every one of these is either a
  registry lookup (Sammlung/topics via Topic Resolution) or produced by
  the Curator it invoked (title/summary/keywords/importance).
- Know that `markdown` exists, or that any other `source_type` exists.
  Curator Selection is a registry scan; the Controller has no
  `source_type` literals in it anywhere.

This is the literal meaning of Aufgabe 2's "Der Controller enthält
keinerlei fachliches Wissen."

---

# Adding a New Curator (the pattern Aufgabe 4 prepares for)

1. Implement a new n8n workflow with an `Execute Workflow Trigger` node
   (`inputSource: passthrough`) as its entry point, doing Phase 6-7 for
   the new `source_type`.
2. **Publish it**: `n8n publish:workflow --id=<new-workflow-id>` then
   restart n8n — an Execute Workflow node can only invoke a *published*
   workflow (see `developer-kit/N8N.md`; discovered empirically this
   sprint, not documented anywhere obvious in n8n's own docs).
3. Register it in `knowledge/curators/<id>.json` (`curator.schema.json`):
   `supported_source_types`, `workflow_id`, `active: true`.
4. Nothing else changes. The Controller picks it up the next time
   Curator Selection runs for that `source_type` — verified this sprint by
   registering nine such entries (`active: false`, `workflow_id: null`)
   for PDF/website/RSS/podcast/YouTube/Office/OCR/audio/video and
   confirming Curator Selection fails cleanly for each rather than
   crashing or guessing (`docs/knowledge/CURATOR-REGISTRY.md`).
