# Curator Framework

The contract every Curator must satisfy. Since ADR-0020 (Sprint 008), "a
Curator" is a narrower thing than it used to be: it is Phases 6-7 of the
Knowledge Processing Pipeline (Content Extraction, Knowledge Object
Generation) only — invoked *by* the Pipeline Controller as a swappable
sub-workflow, not the whole discover-resolve-validate-store flow. Read
`PIPELINE.md` first for the full 14-phase picture; this document is the
narrower contract for the two phases a Curator itself implements. See
ADR-0015 (original contract) and ADR-0020/ADR-0021 (the Sprint 008 split)
for the decision records.

---

# What a Curator Is

A Curator is an n8n workflow that takes exactly one Dokument reference
(a resolved file path, an effective prompt, and enough context to
identify the Source and Topics — all supplied by the Controller) and
returns exactly one candidate Wissensobjekt's content fields. Nothing
more:

- **Not responsible for**: discovering sources, validating them, change
  detection, Topic resolution, Curator selection (all Controller
  responsibilities, Phases 1-5), schema validation, versioning, chunking,
  embedding preparation, or writing anything to `knowledge/` (all
  Controller responsibilities, Phases 8-14). A Curator that does any of
  these is doing more than its one job.
- **Responsible for**: Phase 6 (Content Extraction — turning a resolved
  file reference into text, in whatever way is appropriate for its
  `source_type`) and Phase 7 (Knowledge Object Generation — analysing
  that text with an LLM and producing `{title, summary, keywords,
  importance}` via structured output). Never a `sammlung`, `topics` or
  `kategorie` value — those are Controller-resolved and never
  re-derived.

`Knowledge-Curator-Markdown-V1` (`workflows/`) is the reference
implementation: an `Execute Workflow Trigger` (passthrough) → read the
file as UTF-8 text → LLM agent with structured output → return the
result (plus the extracted text, so the Controller can chunk it) to
whoever called it. `Knowledge-Curator-V1`/`V2`/`V3` remain committed,
superseded history — pre-dating this narrower contract, they each did
much more than this (see their own commits/ADRs); build against
`Knowledge-Curator-Markdown-V1`'s shape, not theirs.

---

# Implementation

A Curator is implemented as an n8n workflow (see `N8N.md`), invoked by
the Pipeline Controller via a core **Execute Workflow** node with a
dynamically-resolved target id (`PIPELINE.md`, Phase 5-6). Two concrete
requirements follow directly from that mechanism, discovered empirically
building the first Curator this way (ADR-0020):

1. **The Curator's own trigger node** must be `Execute Workflow Trigger`
   with `inputSource: "passthrough"` — this accepts whatever the
   Controller sends without a predefined field schema.
2. **The workflow must be published**, not just imported/active:
   `n8n publish:workflow --id=<workflow-id>`, then restart n8n for the
   change to take effect. An unpublished workflow fails at invocation
   time with "Workflow is not active and cannot be executed" even if its
   `workflow_id` is correctly registered in the Curator Registry
   (`docs/knowledge/CURATOR-REGISTRY.md`) — a real, easy-to-hit gotcha
   for the next Curator built this way.

A Curator needs filesystem access to read the Dokument (and a checksum
function was needed before this split, now only relevant to the
Controller) inside its Code nodes. n8n's JS Task Runner sandbox
disallows Node's `fs`/`crypto` builtins by default; this n8n instance
allow-lists them via `NODE_FUNCTION_ALLOW_BUILTIN`
(`compose/ki/ollama.yml`, see ADR-0017) — instance-wide, nothing a new
Curator needs to configure itself.

---

# Input Contract

The Controller passes a Curator (via Execute Workflow, one call per due
Source — see `PIPELINE.md`, Phase 5-6):

| Field | Meaning |
|---|---|
| `resolved_path` | The Dokument's location on disk, already validated to exist (Phase 2) |
| `effective_prompt` | The system prompt to use — the primary Topic's `default_prompt`, or the Curator's own default if unset |
| `source`, `sammlung`, `topics`, `current_checksum` | Passed through unchanged so the Curator can echo them back (see Output Contract) — a Curator must not alter them |

A Curator must not assume the Dokument fits in a single LLM context
window without checking — for long Dokumente, summarizing/curating in
sections and combining results is the Curator's own concern.

---

# Output Contract

A Curator returns, to the Controller (not to disk — see `PIPELINE.md`,
Phase 12 for where the eventual write happens):

| Field | Meaning |
|---|---|
| `status` | `"success"` or `"failed"` |
| `title`, `summary`, `keywords`, `importance` | Only on success |
| `document_text` | Echoed back (needed by the Controller's Chunk Preparation, Phase 10) |
| `error` | Only on failure — a human-readable reason |
| `source`, `sammlung`, `topics`, `current_checksum`, `curator_name`, `curator_version` | Echoed back unchanged, so the Controller doesn't need to reference across the Execute Workflow call boundary (verified more robust than relying on n8n's paired-item tracking across a sub-workflow invocation — see `PIPELINE-TEST-RESULTS.md`) |

A Curator that cannot produce valid content returns `status: "failed"`
and an `error` message — it never writes a partial or malformed
Wissensobjekt itself, since it never writes to `knowledge/` at all
(Phase 12, Storage Preparation, is exclusively the Controller's job).

`id` generation (a URL-safe slug derived from the title) is also the
Controller's job (Phase 9, alongside Versioning), not the Curator's.

---

# Status Model

| Status | Set by | Meaning |
|---|---|---|
| `success` | Curator | Content extracted and generated; Controller proceeds to Phase 8 |
| `failed` | Curator | Extraction or generation failed; Controller records `last_error` and writes nothing |
| `skipped` | Controller (Phase 3) | Source unchanged; the Curator is never invoked at all |
| `failed_validation` / `failed_unreadable` / `failed_topic_resolution` / `failed_curator_selection` / `failed_schema_validation` | Controller | Failure in a phase before or after the Curator ever ran — see `PIPELINE.md` for exactly which phase produces which |

`partial` (a Curator producing a result via a degraded fallback) remains
a defined, legitimate outcome per ADR-0015 but has no concrete trigger
implemented in `Knowledge-Curator-Markdown-V1` yet — the LLM
retry-then-fail behavior currently only distinguishes `success`/`failed`.

---

# Error Handling

- **Structured-output failures**: retry with the same input, bounded
  (n8n's built-in node retry settings). Exhausting retries is `status:
  "failed"`, not a best-effort partial write.
- **Unreadable Dokument**: this should not normally reach a Curator at
  all — Phase 2 (Source Validation, Controller) already confirmed the
  resolved path exists before Curator Selection ever runs. A Curator
  still checks and fails cleanly if it somehow can't read the path it
  was given (e.g. a race condition), rather than crashing.
- **Independent per-source failure**: the Controller invokes a Curator
  once per due Source (`mode: "each"` on the Execute Workflow node —
  see ADR-0021 for why that setting specifically mattered); one Source's
  Curator failure must not affect any other Source's processing in the
  same Controller run.

---

# Logging

No new logging infrastructure. Every phase — Controller and Curator
alike — logs its own outcome via n8n's console output
(`PIPELINE.md`, Phase 14), and the Wissensobjekt itself carries its own
provenance (`curator.name`, `curator.version`, `created_at`, `source`).
Sufficient at this project's current scale
(`developer-kit/DEVELOPMENT.md`: don't build for hypothetical future
requirements).

---

# Versioning

Entirely a Controller responsibility now (Phase 9, `PIPELINE.md`) — a
Curator has no access to `knowledge/` and cannot look up a prior
Wissensobjekt itself. Summary (full mechanism in `PIPELINE.md`):

1. **The Curator's own version** (`Knowledge-Curator-Markdown-V1`, `-V2`,
   ...) is recorded via the Curator Registry entry the Controller
   selected, not asserted by the Curator itself.
2. **Re-curation of a changed Source**: the Controller reads the Source
   Registry's `last_wissensobjekt_id`, increments `version` from the
   prior object's, adds a `supersedes` relation, and marks the prior
   object `status: "superseded"` — the one sanctioned exception to
   "never edited after creation."

---

# Chunking & Embedding Preparation (Implemented, Not Executed)

Since ADR-0021 (Sprint 008), Phases 10-11 are real, running Controller
code — not just a documented interface (the prior state, ADR-0019):

| Phase | What actually runs |
|---|---|
| 10, Chunk Preparation | The Dokument text (echoed back by the Curator) is split into paragraph-based Chunks (`{id, sequence, token_count}`, no text stored) |
| 11, Embedding Preparation | The primary Topic's `default_embedding_model` is resolved and a preview of the embedding request that *would* be sent (model, target Sammlung, one entry per Chunk) is written to `generated/embedding-request-preview-<id>.json` |

**No embedding model is called and no vector is computed** — Sprint 008
was explicit that this stops immediately before that step. A future
sprint implementing actual embedding computation has real, tested
prepared requests to build against (`docs/knowledge/PIPELINE-TEST-RESULTS.md`).

---

# What's Explicitly Out of Scope Here

- Actual embedding computation / Qdrant indexing (interface implemented
  up to but not including this, see above) — tracked in `docs/TODO.md`.
- The write step's transaction/locking behaviour under concurrent
  Controller runs — not a real concern yet at current scale (single-user,
  low-frequency curation); revisit if that changes.
- Any specific Curator for any specific source type beyond Markdown. This
  is the contract they all must meet, not an implementation of one — see
  `docs/knowledge/CURATOR-REGISTRY.md` for the nine registered-but-not-
  implemented source types.
