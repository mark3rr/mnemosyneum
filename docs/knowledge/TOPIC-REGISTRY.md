# Topic Registry

The central, fully dynamic, subject-matter organization layer of the
knowledge system. See ADR-0018 for the decision record. Supersedes the
free-text `kategorie` field ADR-0014 introduced and explicitly left open
("no fixed enum yet ... until a real taxonomy emerges") — that taxonomy is
this registry.

---

# Why a Topic Registry, Not Just Kategorie

Kategorie was a single, curator-assigned string per Wissensobjekt — no
hierarchy, no metadata, no way for one object or source to belong to more
than one classification, and (per this sprint's explicit goal) no path to
letting the *Curator* stay ignorant of subject-matter decisions: with only
`sammlung`/`kategorie` living directly on a Source Registry entry, the
Curator was still handed a domain classification, just via a different
registry than before. A Topic is a real entity — versioned, hierarchical,
many-to-many with Sources, Curators and Wissensobjekte, and the *only*
place subject-matter classification is decided. A Curator now resolves
Topics; it never assumes one.

---

# Storage

```
knowledge/topics/<id>.json     # one Topic per file, committed to Git
```

Flat, like `knowledge/sources/`, not nested by category — hierarchy is
expressed through `parent_topic`/`child_topics`, not directory nesting (a
Topic's position in the hierarchy can change without moving a file).
Schema: `docs/knowledge/schema/topic.schema.json`.

---

# Field Reference

## Authored (human-set)

| Field | Meaning |
|---|---|
| `id` | Stable identifier, also the filename stem |
| `name`, `description` | Human-readable identification |
| `category` | Coarse, free-text grouping label for organizing/browsing Topics themselves (e.g. "Domain", "Governance") — distinct from `default_sammlung` (storage/retrieval domain) and `parent_topic` (hierarchy). Not a fixed enum, same reasoning as the original Kategorie design. |
| `parent_topic` | id of the parent Topic, or `null` for top-level. The single source of truth for hierarchy. |
| `active` | Whether new Sources/Wissensobjekte may reference this Topic |
| `tags` | Free-form labels on the Topic itself |
| `priority` | `low` \| `medium` \| `high` |
| `version` | Config version, incremented on meaningful edits — living configuration, same model as a Source Registry entry, not the immutable Wissensobjekt model |
| `created`, `modified` | Timestamps |
| `owner` | Who's responsible for this Topic |
| `default_sammlung` | Exactly one Qdrant collection (ADR-0014's 9 values) this Topic's content defaults to |
| `default_embedding_model` | Which embedding model this Topic's content should use once chunking/embedding exists (see `CURATOR-FRAMEWORK.md`, "Chunking & Embedding Interface" — prepared, not implemented) |
| `default_prompt` | Optional Curator system-prompt override for this Topic's content |
| `default_llm_model` | Optional LLM override for this Topic's content (prepared for future multi-LLM support, not consumed by any Curator yet) |

## Machine-maintained (derived, never hand-authored)

| Field | Meaning |
|---|---|
| `child_topics` | Reverse index of Topics whose `parent_topic` is this one. Recomputed by `scripts/topic-relations.py`; a hand-edit is overwritten (and flagged if it was inconsistent) |

Associated Sources, Curators and Wissensobjekte are **not** stored on the
Topic at all — they're computed on demand by `scripts/topic-relations.py`
from the *other* side of each relationship (a Source/Wissensobjekt
declares its own `topics`; a Curator is implied by which Sources it's
assigned to). Storing these as authored lists on the Topic too would
create two places that can disagree about the same fact — the same reason
`child_topics` is derived rather than dual-authored.

---

# Relationships (ADR-0018, Aufgabe 2)

| Relationship | Authored on | Cardinality |
|---|---|---|
| Topic ↔ Knowledge Source | Source's `topics` field | many-to-many (a source may serve multiple Topics; a Topic may have many sources) |
| Topic ↔ Wissensobjekt | Object's `topics` field | many-to-many (an object may belong to multiple Topics) |
| Topic ↔ Curator | *derived* — via which Sources (and their `curator` field) reference a Topic | many-to-many (a Curator may serve multiple Topics) |
| Topic ↔ Collection (Sammlung) | Topic's `default_sammlung` field | many-to-one (many Topics may default to the same Sammlung; each Topic has exactly one default) |
| Topic ↔ Topic (hierarchy) | `parent_topic` (authored) / `child_topics` (derived) | tree (one parent per Topic, any number of children) |

## Resolving Sammlung when an object has multiple Topics

A Wissensobjekt still has exactly one `sammlung` (ADR-0014 — physical
storage location, `knowledge/<sammlung>/<id>.json`). When its Source lists
more than one Topic, **the first Topic in the list is primary**: its
`default_sammlung` determines where the object is physically stored. All
listed Topics still count for `topics`-based retrieval/association — only
physical storage is singular. Document this ordering when assigning
multiple Topics to a Source; it isn't arbitrary.

---

# `scripts/topic-relations.py`

Run it after adding, editing, or reparenting any Topic:

```bash
scripts/topic-relations.py            # recompute child_topics, print the
                                       # full relationship report, verify
scripts/topic-relations.py --check    # verify only (for CI-style use),
                                       # no rewrites -- exits 1 if anything
                                       # would need fixing
```

Checks performed: every `parent_topic` reference exists, no cycles in the
hierarchy, every Source/Wissensobjekt `topics` entry references a Topic
that exists (and, for Sources, is `active`).

---

# Future Readiness (ADR-0018, Aufgabe 4)

Architecture prepared for; **none of this is implemented in this sprint**:

- **Web UI / Open WebUI / REST API**: same reasoning as
  `SOURCE-REGISTRY.md`'s "Future Administration" — Topics are plain,
  schema-validated JSON files in one directory, so any future interface
  reduces to list/read/write/validate against `topic.schema.json` plus
  `scripts/topic-relations.py`'s already-implemented relationship
  computation. No redesign needed later.
- **Voice input**: a voice interface assigning or querying Topics would
  still go through the same registry primitive — voice is a front-end
  concern, not a data-model one.
- **Automatic Topic selection**: today, a Wissensobjekt's `topics` are
  inherited verbatim from its Source's `topics` (deterministic, no
  judgment call by the Curator). The schema does not prevent a future
  Curator from *proposing* additional or different Topics per document
  (e.g. an LLM classification step) — that Curator would still write the
  same `topics` field, just populate it differently. No schema or
  storage change required to add this later.
- **Multi-language**: `name`/`description` are single strings today. Should
  localization become necessary, the natural extension is per-field
  language maps (e.g. `name: {"de": "...", "en": "..."}`) — a additive,
  backward-compatible schema change, not a redesign, deferred until
  actually needed (no speculative i18n scaffolding is added now).
- **Multiple LLMs**: `default_prompt` and `default_llm_model` exist per
  Topic specifically so different subject matter can specify different
  curation behavior without forking the Curator. Not consumed by
  `Knowledge-Curator-V3` yet (it always uses `qwen3:8b` with its own
  built-in default prompt) — the field exists so wiring this up later is a
  Curator change, not a schema change.
- **Multiple embedding models**: `default_embedding_model` is per-Topic
  precisely so different subject matter can use different embedding
  models once the chunking/embedding stage is built (see
  `CURATOR-FRAMEWORK.md`).

---

# What This Registry Does Not Do

- It does not replace `docs/DECISIONS.md`'s ADRs — Sammlung remains a
  structural, ADR-governed concept (ADR-0014); Topics reference a Sammlung,
  they don't redefine what one is.
- It does not implement chunking, embedding, or any LLM behavior itself —
  it is classification data a Curator resolves and a future embedding
  stage will read defaults from.
