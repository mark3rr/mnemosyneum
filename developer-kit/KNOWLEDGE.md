# Knowledge Management

Mnemosyneum's long-term goal (`PROJECT.md`, Definition of Success): answer a
natural-language question correctly from locally-managed knowledge, not
from the model's general training. Everything in this document serves that
goal.

The full entity model, schema and storage layout are formally defined in
`docs/knowledge/ARCHITECTURE.md` (ADR-0014) — this document is the short,
practical pointer to it, not a duplicate.

---

# The Pipeline

```
Knowledge Source Registry ⇄ Topic Registry ⇄ Curator Registry → Pipeline Controller → Curator → Wissensobjekt → Chunk → Embedding → Sammlung (Qdrant)
```

Since ADR-0020/ADR-0021 (Sprint 008), this is a real 14-phase pipeline, not
a single monolithic workflow — see `docs/knowledge/PIPELINE.md` for the
full phase-by-phase picture. In short: the **Pipeline Controller**
(`workflows/Knowledge-Pipeline-Controller.json`) discovers what needs
processing by reading the **Knowledge Source Registry**
(`knowledge/sources/`), resolves classification via the **Topic Registry**
(`knowledge/topics/`), resolves which **Curator** to invoke via the new
**Curator Registry** (`knowledge/curators/`, see
`docs/knowledge/CURATOR-REGISTRY.md`) — no hardcoded paths, topics, or
Curator mapping anywhere in the Controller — then calls that Curator as a
swappable sub-workflow for exactly two phases (Content Extraction,
Knowledge Object Generation; see `docs/knowledge/CURATOR-FRAMEWORK.md`).
Everything else — validation, change detection, versioning, chunking,
embedding-request preparation, storage, status, logging — is the
Controller's job, and contains no domain/fachliches knowledge about any
particular source type.

`Knowledge-Curator-Markdown-V1` (`workflows/`, see `N8N.md`) is the
reference implementation of this narrower Curator contract: it does
nothing but read a Markdown file as text and produce
`{title, summary, keywords, importance}` via structured LLM output — every
other concern that used to live inside a Curator now lives in the
Controller. `Knowledge-Curator-V1`/`V2`/`V3` remain committed as superseded
history (ADR-0017/ADR-0019) — pre-dating the Controller/Curator split,
they each did much more than this; build new Curators against
`Knowledge-Curator-Markdown-V1`'s shape, not theirs.

---

# Retrieval (Since Sprint 011, ADR-0036)

The Pipeline Controller prepares chunk metadata and an embedding-request
preview but never calls an embedding model or writes to Qdrant (a
deliberate Sprint 008 scope limit). `scripts/rag/core.py` is where that
actually happens: real embeddings via Ollama (`bge-m3` on the CPU since
ADR-0088, formerly `all-minilm`), indexed into
the Sammlung's Qdrant collection, with `search()`/`expand_context()`
serving retrieval for `mnemo ask`/`search`/`voice` and the Open WebUI
Filter function (ADR-0037) alike -- the same module, imported unmodified
in both contexts. See `docs/architecture/RAG-RETRIEVAL.md` for the full
design, including why chunk text is re-derived from the source document
rather than stored (consistent with the "Chunks, Embeddings ... are
derived, regenerable" principle below) and the relevance-threshold/
chunk-expansion tuning found necessary through real testing.

---

# Qdrant Collections = Sammlungen

Nine domain collections exist, each its own bind-mounted storage path
(`services/ki/qdrant/storage/<sammlung>/`, see `DOCKER.md`):

`tech`, `health`, `recipes`, `outdoor`, `bikepacking`, `cycling`, `it`,
`homeautomation`, `general`.

A Sammlung is a Qdrant collection, one-to-one — these are genuinely
separate retrieval contexts (a query about bike maintenance should never
surface home-automation results). Adding a new Sammlung is a deliberate
architectural step (new collection, new bind-mount, new
`knowledge/<sammlung>/` directory), not a per-document decision — see
`ARCHITECTURE.md`'s distinction between Sammlung (structural, rare) and
Topic/Tags (routine registry additions, see `TOPIC-REGISTRY.md`).

---

# What Belongs Where

| Content | Location |
|---|---|
| Knowledge Source Registry entries | `knowledge/sources/<id>.json` — see `SOURCE-REGISTRY.md` |
| Topic Registry entries | `knowledge/topics/<id>.json` — see `TOPIC-REGISTRY.md` |
| Curator Registry entries | `knowledge/curators/<id>.json` — see `docs/knowledge/CURATOR-REGISTRY.md` |
| Wissensobjekte (curated, structured, committed) | `knowledge/<sammlung>/<id>.json` — see `ARCHITECTURE.md` |
| Chunks, Embeddings, the Qdrant index | `services/ki/qdrant/storage/` — derived, regenerable, **not** committed |
| Raw source Markdown worth keeping as project documentation | `docs/` |
| User Wiki articles (ADR-0022, not developer documentation) | `docs/wiki/` — deliberately under `docs/` so the Pipeline Controller can resolve it as a Source `uri`; since ADR-0027 every article actually **is** registered (`knowledge/sources/wiki-*.json`, Topic `mnemosyneum-wiki`), see `docs/architecture/KNOWLEDGE-INTEGRATION.md` |
| Exported workflow definitions (Pipeline Controller, Curators) | `workflows/` (see `N8N.md`) |
| The Knowledge Object / Source / Topic / Curator Registry schemas | `docs/knowledge/schema/{knowledge-object,knowledge-source,topic,curator}.schema.json` |
| The validator (all schemas) | `scripts/validate-knowledge-object.py` |
| Topic relationship computation/verification | `scripts/topic-relations.py` |
| One-off generated summaries/exports | `generated/` — ephemeral, never the source of truth |

The correction from earlier drafts of this document: Knowledge Objects
**are** committed files, not Qdrant-only records — they are the actual
product (`docs/architecture/Mnemosyneum-Charta.md`: "Das Wissen ist das
Produkt"), and Qdrant holds only what's mechanically regenerable from
them.

---

# Principle

`PROJECT.md`, Core Principle 10: "Knowledge over Conversation." A fact
learned in a chat session that isn't captured into this pipeline (or into
an ADR, or `docs/TODO.md`) is a fact the project will have to re-derive
later. When in doubt, write it down in the place it belongs rather than
leaving it in conversation history.
