# Curator Registry

The registry the Pipeline Controller's Curator Selection phase (see
`PIPELINE.md`, Phase 5) reads to decide which Curator workflow handles a
given `source_type`. See ADR-0020 for the decision record.

---

# Why a Registry, Not a Hardcoded Mapping

Before this sprint, "which Curator handles this source" was implicit in
which n8n workflow you happened to run (`Knowledge-Curator-V1`, then
`V2`, then `V3` — each one *the* Curator, doing everything for every
source it was pointed at). Aufgabe 3's requirement — the Curator becomes
"ein austauschbarer Verarbeitungsschritt" — needs a real decision point:
given a `source_type`, which workflow runs? That decision belongs in data
the Controller reads, not in a conditional the Controller's code would
otherwise need to contain (which would put domain knowledge — "markdown
means run workflow X" — directly into the orchestrator, exactly what
Aufgabe 2 forbids).

---

# Storage

```
knowledge/curators/<id>.json     # one Curator Registry entry per file
```

Schema: `docs/knowledge/schema/curator.schema.json`.

---

# Field Reference

| Field | Meaning |
|---|---|
| `id` | Stable identifier, also the filename stem |
| `name` | The Curator's own name, matching `curator.name` on Wissensobjekte it produces (e.g. `"Knowledge-Curator-Markdown-V1"`) |
| `description` | What this Curator does |
| `supported_source_types` | Which `source_type` value(s) (`knowledge-source.schema.json`) this Curator handles |
| `active` | Whether the Controller may select it. `false` = registered but not implemented yet |
| `workflow_id` | The n8n workflow id to invoke via Execute Workflow. `null` if not implemented (`active` must then be `false`) |
| `version` | The Curator's own version string |
| `created`, `modified`, `owner` | Bookkeeping, same convention as Source/Topic Registry entries |

---

# Current State (Sprint 008)

| Curator | `source_type` | `active` | `workflow_id` |
|---|---|---|---|
| `markdown-curator` | `markdown` | **true** | `curatorMarkdownV1` |
| `pdf-curator` | `pdf` | false | `null` |
| `website-curator` | `website` | false | `null` |
| `rss-curator` | `rss_feed` | false | `null` |
| `podcast-curator` | `podcast` | false | `null` |
| `youtube-curator` | `youtube` | false | `null` |
| `office-curator` | `office` | false | `null` |
| `ocr-curator` | `image` | false | `null` |
| `audio-curator` | `audio` | false | `null` |
| `video-curator` | `video` | false | `null` |

Exactly one working Curator exists. The other nine (Aufgabe 4: PDF,
websites, RSS, podcasts, YouTube, Office, OCR, audio, video) are
registered so Curator Selection has real data to evaluate and fails
cleanly and specifically ("no active curator registered for source_type
'pdf'") rather than needing a special-cased exception for "this type
isn't supported yet" — verified directly
(`docs/knowledge/PIPELINE-TEST-RESULTS.md`).

Implementing one of these is exactly the "Adding a New Curator" procedure
in `PIPELINE.md` — flip `active: true` and set `workflow_id` once the
workflow exists and is published; nothing else in the registry or the
Controller changes.

---

# Publishing Requirement

An Execute Workflow node can only invoke a workflow that has been
**published** in this n8n instance (`n8n publish:workflow --id=<id>` +
restart) — a workflow that's merely imported is not callable this way,
even with a correct `workflow_id`. This is a real operational step, not
optional: `knowledge/curators/<id>.json` having a non-null `workflow_id`
does not by itself mean the Curator is invokable — see
`developer-kit/N8N.md`.

---

# What This Registry Does Not Do

- It does not implement any Curator itself — `workflow_id` points at a
  separate n8n workflow (see `PIPELINE.md`).
- It does not validate that the referenced workflow actually exists or is
  published — a `workflow_id` pointing at a missing/unpublished workflow
  fails at Execute Workflow time (n8n's own error), not at Curator
  Selection time. Acceptable at this project's current scale (a handful
  of Curators, changes made deliberately); revisit if this registry grows
  large enough that stale references become a real risk.
