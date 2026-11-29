# Knowledge Architecture

The formal Knowledge Schema anticipated by `developer-kit/REPOSITORY.md`
("Every object follows the Knowledge Schema") and by
`developer-kit/KNOWLEDGE.md`. See ADR-0014 for the decision record.

Goal (`docs/architecture/Mnemosyneum-Charta.md`): "Nicht Software ist das
Produkt. Das Wissen ist das Produkt." Everything here exists to make
knowledge outlive any particular tool — fully local, reproducible from
source, and extensible to source types this project doesn't ingest yet.

---

# The Pipeline

```
Knowledge Source Registry ⇄ Topic Registry → Quelle → Medienobjekt (falls binär) → Dokument (Text) → Curator → Wissensobjekt → Chunk → Embedding → Sammlung (Qdrant)
```

Each arrow is a distinct, separately-versioned stage. A stage never mutates
its input — it produces a new artifact. This is the same append-only
principle already used for ADRs and Git commits, applied to knowledge.

Since ADR-0016 (Sprint 006), the pipeline's entry point is no longer a
Curator hardcoding a path — it's the **Knowledge Source Registry**
(`knowledge/sources/`, see `SOURCE-REGISTRY.md`), the administrable
inventory a Curator reads to discover what it's responsible for. The
Quelle entity below is what a registry entry *describes*; the registry is
how Curators actually find it.

Since ADR-0018 (Sprint 007), a Source Registry entry no longer classifies
itself either — it references one or more **Topics** (the **Topic
Registry**, `knowledge/topics/`, see `TOPIC-REGISTRY.md`), and a Curator
resolves `sammlung` and `topics` from those Topics rather than reading them
directly off the Source. This is the last domain-classification decision
removed from anywhere a Curator or a Source could hardcode it.

Since ADR-0020 (Sprint 008), the "Curator" step in the diagram above is
itself two things, not one: a **Pipeline Controller**
(`docs/knowledge/PIPELINE.md`) that does everything *except* read a
Dokument's content (Source Registry lookups, Topic resolution, Curator
Registry lookups, schema validation, versioning, chunk/embedding
preparation, storage) — and a **Curator**, a swappable sub-workflow the
Controller invokes only for the type-specific work (reading the Dokument,
generating title/summary/keywords/importance). A Source's own `curator`
field (ADR-0016) was removed once this made it redundant — which Curator
runs is now entirely a `source_type` → Curator Registry lookup
(`knowledge/curators/`, `docs/knowledge/CURATOR-REGISTRY.md`), the same
pattern already used for Sammlung/Topic resolution.

---

# Entities

## Quelle (Source)

Where content originates. Recorded as a reference on the Wissensobjekt
(`source`, see below) — and, since ADR-0016, also registered up front in
the Knowledge Source Registry (`knowledge/sources/<id>.json`, see
`SOURCE-REGISTRY.md`) so a Curator can discover it without being told a
path at build time. The registry entry carries more than this table
(activation, scheduling, ownership, priority, a running checksum) — this
table is just the provenance subset that ends up on each Wissensobjekt it
produces.

| Field | Meaning |
|---|---|
| `type` | One of: `markdown`, `pdf`, `website`, `podcast`, `youtube`, `office`, `image`, `audio`, `video` |
| `uri` | Local path or URL |
| `retrieved_at` | When the content was captured/read |
| `checksum` | SHA-256 of the raw content, where feasible — lets a future run detect "this source changed, re-curation needed" without re-reading unchanged sources |

## Medienobjekt (Media Object)

The original binary asset for non-text-native sources (a PDF file, an audio
recording, a video file, an image). Referenced by the Quelle, not embedded
in any Knowledge Object JSON — binaries are large and belong on disk, not
duplicated into small structured files. Where a Medienobjekt physically
lives (repository-adjacent storage vs. external media storage) is a
per-source-type decision left open deliberately; this sprint defines the
reference contract (`uri`, `checksum`, `mime_type`), not a storage backend.

## Dokument (Document)

The normalized **text** representation of a Source at the time it was
curated — what the Curator actually reads. For text-native sources
(Markdown, PDF, Office, most websites) this is close to the raw content.
For everything else, a Dokument is produced by a pre-processing step
*before* curation, not by the Curator itself:

| Source type | Document produced by |
|---|---|
| Markdown, plain text | Read directly |
| PDF, Office | Text extraction (e.g. `pdftotext`, existing OSS tooling) |
| Website | HTML-to-text extraction |
| Image | OCR |
| Audio, video, podcast, YouTube | Transcription (e.g. Whisper — already present as an Open WebUI cache path, see `compose/ki/ollama.yml`) |

Keeping this pre-processing step separate from the Curator (see
`CURATOR-FRAMEWORK.md`) means every Curator only ever has to deal with
text, regardless of how exotic the original Source is. Adding a new source
type later means adding a new text-extraction step, not touching every
existing Curator.

## Curator

The automated process that reads one Dokument and produces one
Wissensobjekt's content. Identified by `name` + `version` (e.g.
`Knowledge-Curator-Markdown-V1`, in `workflows/`). See
`CURATOR-FRAMEWORK.md` for the full contract.

Since ADR-0020 (Sprint 008), a Curator is invoked *by* the **Pipeline
Controller** (`docs/knowledge/PIPELINE.md`) as a swappable sub-workflow,
selected per `source_type` via the **Curator Registry**
(`knowledge/curators/`, `docs/knowledge/CURATOR-REGISTRY.md`) — the
Controller itself never reads a Dokument or decides anything
subject-matter-specific. This is the full realization of "Curator" as an
interchangeable processing step; earlier sprints (V1-V3) had one Curator
doing everything the Controller now also does.

## Wissensobjekt (Knowledge Object)

The curated, structured, committed artifact — the actual unit of knowledge
this whole system exists to produce. One JSON file per object, stored at
`knowledge/<sammlung>/<id>.json` (see "Storage Layout" below) and tracked
in Git: these are small, text, human-reviewable, and are the actual
source of truth — unlike the vectors derived from them, which are
regenerable and therefore not committed (see ADR-0012's precedent:
regenerable/derived data stays out of Git).

Full field definitions in `schema/knowledge-object.schema.json`. Summary:

| Field | Meaning |
|---|---|
| `id` | Stable identifier (slug), also the filename stem |
| `title`, `summary`, `keywords` | Curator-produced content fields (the existing Curator V1 fields) |
| `importance` | `low` \| `medium` \| `high` — curator's own assessment |
| `sammlung` | Exactly one, see below |
| `topics` | One or more, see below (supersedes the original single-valued Kategorie, ADR-0018) |
| `tags` | Zero or more, see below |
| `source`, `document_ref` | Provenance — where this came from |
| `curator` | Which Curator (name + version) produced this |
| `chunks` | References to this object's Chunks (see below) |
| `relations` | Links to other Wissensobjekte, see "Beziehungen" |
| `version`, `status`, `created_at`, `superseded_by` | Versioning/metadata, see below |

## Chunk

A retrieval-sized segment of a Dokument's text. A Wissensobjekt's Dokument
is split into one or more Chunks; each Chunk, not the whole Document, is
what gets embedded — standard RAG practice, and necessary because a
Document (e.g. a whole transcript) is usually far larger than an embedding
model's useful context. Chunking strategy is source-type-aware (Markdown:
by heading; transcripts: by time-window or paragraph; PDF: by
page/paragraph) — a deliberately per-source-type concern, not one global
rule.

| Field | Meaning |
|---|---|
| `id` | Stable identifier, scoped to its Wissensobjekt |
| `sequence` | Order within the Document |
| `text` | The chunk's actual text |
| `token_count` | Approximate size, for embedding-model context planning |

Chunks are derived data. Like embeddings, they are not committed to Git —
they're regenerable from the Wissensobjekt's Dokument at any time by
re-running the chunking step. What *is* committed is the Wissensobjekt
that describes how many chunks exist and references them by id, so a
rebuild is verifiable (chunk count matches, not silently different).

## Embedding

A vector representation of exactly one Chunk, produced by a specific
embedding model. Stored in Qdrant (`services/ki/qdrant/storage/<sammlung>/`,
see `DOCKER.md`), never in the Wissensobjekt JSON — vectors are large,
binary-ish, and fully regenerable from the Chunk text plus a known model.

| Field (Qdrant payload) | Meaning |
|---|---|
| `chunk_id` | Which Chunk this vector represents |
| `wissensobjekt_id` | Which Wissensobjekt this Chunk belongs to |
| `model` | Embedding model name (e.g. `sentence-transformers/all-MiniLM-L6-v2`, Open WebUI's current default — see `compose/ki/ollama.yml`) |
| `model_version` | So a future model upgrade can identify which vectors are stale and need re-embedding |

## Sammlung (Collection)

The coarse retrieval domain — 1:1 with a Qdrant collection. Exactly one
Sammlung per Wissensobjekt; it determines both the Qdrant collection its
Chunks/Embeddings are indexed into and the `knowledge/<sammlung>/`
directory it's filed under. The nine Sammlungen already exist as Qdrant
collections (`services/ki/qdrant/storage/*`, established before this ADR):

`tech`, `health`, `recipes`, `outdoor`, `bikepacking`, `cycling`, `it`,
`homeautomation`, `general`.

Adding a new Sammlung is a real architectural step (a new Qdrant
collection, a new bind-mount path, a new `knowledge/` subdirectory) — do it
deliberately, not per-document. `general` is the deliberate catch-all for
anything that doesn't yet justify its own domain.

## Topic

**Supersedes Kategorie** (ADR-0018, Sprint 007). Originally this section
described Kategorie: a single, curator-assigned, free-text classification
within a Sammlung. That worked as a placeholder exactly as long as
ADR-0014 said it would ("a controlled vocabulary ... once patterns
emerge") — real usage showed a Wissensobjekt often genuinely belongs to
more than one subject, and that classification needed to be a real,
versioned, hierarchical entity a Curator *resolves* rather than a string
it invents. Topic is that entity — full model in
`docs/knowledge/TOPIC-REGISTRY.md`. A Wissensobjekt's `topics` (plural,
one or more) replaces the old single `kategorie` field; `topics[0]` is
primary and determines `sammlung` via that Topic's `default_sammlung`.

## Tags

Free-form, multi-valued, cross-cutting labels — the opposite of Topic:
informal and unstructured (no hierarchy, no registry entry, no
`default_sammlung`), meant for retrieval refinement across domains (e.g. a
Wissensobjekt in `it` tagged `gpu`, `debian`, `adr-referenced` might be
relevant to a query that also touches `general`). No controlled
vocabulary; curators and future search tooling converge on useful tags
organically. Where Topic answers "what subject is this", Tags answer "what
else is worth knowing to find this again".

## Beziehungen (Relations)

Directed links between Wissensobjekte, turning the flat collection into a
graph — the "Zusammenhänge erkennen" (recognize relationships) goal from
the Charta.

| `type` | Meaning |
|---|---|
| `supersedes` | This object replaces an older version of the same knowledge (see Versionierung) |
| `references` | This object cites or depends on another |
| `part_of` | This object is a component of a larger one (e.g. one chapter of a longer source) |
| `related_to` | Weaker, curator- or later-agent-asserted association |

Relations are stored on the Wissensobjekt as a list of `{type, target_id}`
pairs — no separate graph database. At this scale (a personal knowledge
base, not a web-scale corpus), a JSON-embedded adjacency list is sufficient
and keeps the object self-contained; revisit only if traversal queries
become a real, measured need.

## Versionierung (Versioning)

Two independent version axes, both already implied by existing project
convention (ADRs are never edited, only superseded):

1. **Curator version** — which version of the Curator produced this object
   (`Knowledge-Curator-V1`). Recorded so a Curator upgrade can identify
   which existing Wissensobjekte were produced by an older version and
   might benefit from re-curation.
2. **Wissensobjekt version** — Wissensobjekte are immutable once created.
   If a Source changes (checksum differs) or a newer Curator version
   re-processes it, the result is a **new** Wissensobjekt (new `id`, new
   file), linked to the old one via a `supersedes` relation, with the old
   object's `status` set to `superseded` and `superseded_by` pointing at
   the new `id`. Nothing is ever edited or deleted in place — same
   append-only principle as `docs/DECISIONS.md`.

## Metadaten (Metadata)

The object's own bookkeeping, present on every Wissensobjekt regardless of
Sammlung/Topic: `id`, `created_at`, `curator` (name + version), `source`,
`version`, `status` (`active` \| `superseded`), `superseded_by` (nullable).
See the schema file for the authoritative field list.

---

# Storage Layout

```
knowledge/
  sources/
    <id>.json           # one Source Registry entry per file (ADR-0016)
  topics/
    <id>.json           # one Topic Registry entry per file (ADR-0018)
  curators/
    <id>.json           # one Curator Registry entry per file (ADR-0020)
  <sammlung>/
    <id>.json          # one Wissensobjekt per file, committed to Git

docs/knowledge/
  ARCHITECTURE.md        # this document
  SOURCE-REGISTRY.md     # the Knowledge Source Registry (ADR-0016)
  TOPIC-REGISTRY.md      # the Topic Registry (ADR-0018)
  CURATOR-REGISTRY.md    # the Curator Registry (ADR-0020)
  PIPELINE.md            # the 14-phase Knowledge Processing Pipeline (ADR-0020)
  CURATOR-FRAMEWORK.md   # the Curator contract (narrowed to Phases 6-7, ADR-0020)
  schema/
    knowledge-object.schema.json   # machine-readable JSON Schema
    knowledge-source.schema.json   # machine-readable JSON Schema for registry entries
    topic.schema.json              # machine-readable JSON Schema for Topics
    curator.schema.json            # machine-readable JSON Schema for Curator Registry entries

services/ki/qdrant/storage/<sammlung>/   # Chunks' embeddings — derived, not committed (ADR-0012, unchanged)
```

`knowledge/<sammlung>/` directories are created lazily, the first time a
real Wissensobjekt is filed under that Sammlung — not pre-created as empty
scaffolding (`developer-kit/CODING.md`: no speculative structure for
nothing that exists yet). See ADR-0014 for why the previously-existing
`knowledge/architecture/` placeholder was removed rather than kept: it
predated this convention, held no data, and its name doesn't match any
Sammlung.

---

# Reproducibility

Everything downstream of a Wissensobjekt (Chunks, Embeddings, the Qdrant
index) is mechanically regenerable from: the Wissensobjekt itself
(`knowledge/`, in Git) + the Dokument it references + a known embedding
model version. Losing `services/ki/qdrant/storage/` entirely is a
re-indexing job, not data loss — consistent with `.gitignore`'s existing
treatment of that path. The one thing that must never be regenerable-only
is the Wissensobjekt itself: it is the product (per the Charta), so it is
always committed, human-readable, and reviewable in a diff.

---

# Extensibility

New source types plug in at exactly one point: a new text-extraction step
producing a Dokument (see the table above). Nothing about Wissensobjekt,
Chunk, Embedding, Sammlung, or the Curator contract needs to change for a
new source type — this is why the pipeline separates "get text out of
whatever this is" from "curate the text into structured knowledge". A new
Sammlung is a deliberate, infrequent architectural addition (new Qdrant
collection); a new Topic or Tag is a routine registry addition requiring
no structural change at all (see `docs/knowledge/TOPIC-REGISTRY.md`).
