# Knowledge Source Registry

The single, central, administrable inventory of every knowledge source
Mnemosyneum draws from. See ADR-0016 for the decision record. Extends
`ARCHITECTURE.md`'s Quelle entity (ADR-0014) with the concrete,
operational registry that makes sources addable, editable, disable-able
and removable **without touching any Curator's code**.

---

# Why a Registry, Not Hardcoded Sources

`Knowledge-Curator-V1`'s file path
(`/home/node/.n8n-files/docs/architecture/Mnemosyneum-Charta.md`) was a
literal string inside the workflow's node parameters (see
`CURATOR-V1-ANALYSIS.md`). Adding a second document meant editing the
workflow. This doesn't scale past one source, and it means "what does
Mnemosyneum curate knowledge from" is answered by reading workflow JSON
rather than by looking in one obvious place.

The registry inverts this: a Curator asks the registry "what am I
responsible for, and is anything due", rather than being told a fixed path
at build time.

---

# Storage

```
knowledge/sources/<id>.json     # one file per source, committed to Git
```

A flat directory, not split by Sammlung or Topic (unlike Wissensobjekte
under `knowledge/<sammlung>/`) — the registry is explicitly **the one
central place**, and a source's `topics` field (which, via the Topic
Registry, determines its Sammlung — see ADR-0018,
`TOPIC-REGISTRY.md`) is metadata on the entry, not a filing location.
Schema: `docs/knowledge/schema/knowledge-source.schema.json`.

Being plain, schema-validated JSON files in a Git-tracked directory means:

- **No code change to add/edit/disable/remove a source** — write, edit, or
  set `active: false` on a JSON file. (Removing a source is done by
  deleting its file — its git history remains as a record that it once
  existed, consistent with this project's "nothing is silently lost"
  posture; nothing about its resulting Wissensobjekte requires the source
  entry to keep existing.)
- **Every change is reviewable** — a `git diff` on a source registry
  change is exactly as legible as any other config change in this
  repository.
- **Ready for a future admin interface without any redesign** — a web UI,
  an Open WebUI plugin, or a voice interface would all reduce to reading
  and writing these same JSON files through the same schema (see "Future
  Administration" below). Nothing about this sprint's implementation
  needs to change to support that later.

---

# Field Reference

Full authoritative definitions in
`docs/knowledge/schema/knowledge-source.schema.json`. Summary, grouped by
who/what updates each field:

## Set by whoever registers the source (human-authored)

| Field | Meaning |
|---|---|
| `id` | Stable identifier, also the filename stem |
| `name`, `description` | Human-readable identification |
| `source_type` | The **acquisition mechanism** — see "Two-Tier Type Model" below |
| `uri` | Path or URL (never a credential — see "Credentials") |
| `active` | Whether Curators should process this source at all |
| `topics` | One or more Topic ids (`knowledge/topics/`, ADR-0018) this source belongs to. `topics[0]` is primary and determines `sammlung` on produced Wissensobjekte via that Topic's `default_sammlung` — see `TOPIC-REGISTRY.md`. Supersedes the original direct `sammlung`/`kategorie` fields (ADR-0016), removed in ADR-0018. |
| `tags` | Free-form, cross-cutting labels — independent of `topics`, see `ARCHITECTURE.md` |
| `priority` | `low` \| `medium` \| `high` — same vocabulary as Wissensobjekt's `importance` |
| `update_interval` | ISO 8601 duration; minimum staleness before re-processing is due |
| `schedule` | Cron expression for polling, or `null` for manual-only |
| `owner` | Who's responsible for this source's config and its errors |
| `config` | Type-specific settings (see "Type-Specific Configuration") |

## Set by the Curator pipeline (machine-updated)

| Field | Meaning |
|---|---|
| `last_successful_run` | Timestamp of the last run that succeeded or correctly skipped |
| `last_error` | `{message, occurred_at}` of the most recent failure, cleared on the next non-failing run |
| `last_known_checksum` | SHA-256 of the source content as of the last check — see `CURATOR-FRAMEWORK.md`, "Change Detection" |
| `last_wissensobjekt_id` | id of the most recent Wissensobjekt produced from this source. Used to link a re-curation to what it supersedes and auto-increment `version` (ADR-0019) — see `CURATOR-FRAMEWORK.md`, "Versioning" |
| `version` | Config version, incremented on meaningful edits (see "Versioning" below) |

This is a deliberate hybrid: a registry entry is mostly human-authored
config, but the operational fields above are written back by the
Curator pipeline after every run. The same pattern already exists
elsewhere in this repository (e.g. Zigbee2MQTT's
`coordinator_backup.json`, both config and runtime-updated, committed
regularly) — nothing new architecturally, just applied here.

---

# Two-Tier Type Model

`source_type` (this registry, 17 values: `local_file`, `directory`, `pdf`,
`markdown`, `office`, `website`, `rss_feed`, `podcast`, `youtube`,
`git_repository`, `rest_api`, `home_assistant`, `mqtt`, `database`,
`image`, `audio`, `video`) is **not** the same taxonomy as a Wissensobjekt's
`source.type` (`ARCHITECTURE.md`/ADR-0014, 9 content-format values). They
answer different questions:

- **Registry `source_type`** — *how is this fetched?* A `directory` source
  might enumerate into many individual Documents of mixed formats; an
  `mqtt` source produces structured sensor-reading Documents that don't
  map to any of ADR-0014's original 9 content formats at all.
- **Wissensobjekt `source.type`** — *what format was the actual content?*
  Set per-Document by whatever extraction step produced it (see
  `ARCHITECTURE.md`'s source-type table), independent of how the
  Curator's registry entry was configured to reach it.

Both enums are deliberately closed — extending either is a documented
schema change (an architectural step), not a per-entry improvisation, same
reasoning as `ARCHITECTURE.md`'s treatment of Sammlung.

---

# Type-Specific Configuration

`config` is an open object; shape depends on `source_type`. Documented
examples (not all implemented by a working Curator yet — see
`CURATOR-V1-ANALYSIS.md` and `docs/TODO.md` for what's actually built):

| `source_type` | Example `config` |
|---|---|
| `local_file`, `markdown` | `{"encoding": "utf-8"}` |
| `directory` | `{"recursive": true, "include_glob": "*.md"}` |
| `pdf` | `{"ocr_fallback": true}` (for scanned/image-only PDFs) |
| `website` | `{"selector": "article", "headers": {"User-Agent": "..."}}` |
| `rss_feed` | `{"max_items_per_run": 20}` |
| `mqtt` | `{"broker_ref": "mosquitto-local", "topic": "homeautomation/#"}` |
| `home_assistant` | `{"entities": ["sensor.*"], "history_days": 7}` |
| `rest_api` | `{"method": "GET", "credential_ref": "my-api-token"}` |

## Credentials

`config` must never contain a secret, token, or password directly
(`developer-kit/GIT.md`, `CODING.md`). Where a source needs authentication,
`config` holds a `credential_ref` naming a credential stored in n8n's own
credential store (`developer-kit/N8N.md`: "add it through the n8n UI, not
as a plaintext environment variable") — the registry entry is always safe
to commit and read by anyone with repository access.

---

# Versioning

A source registry entry's `version` is **not** the same versioning model as
a Wissensobjekt's (ADR-0014: immutable, superseded, never edited in
place). A source is living configuration — editing `update_interval` or
`tags` in place and bumping `version` is correct and expected; Git history
already provides the full audit trail of what changed and when. Only
`id` is immutable for a given source's identity; everything else may
change over its lifetime.

---

# Future Administration

Explicitly designed for, not built this sprint (`docs/TODO.md` tracks it as
a follow-up): because every source is a validated JSON file in one
directory, a web UI, an Open WebUI plugin, or a voice interface all reduce
to the same primitive — list/read/write/validate against
`knowledge-source.schema.json` — which `scripts/validate-knowledge-object.py`
already implements standalone. None of this sprint's design needs to
change to support that; only a thin interface needs to be added on top.

---

# What This Registry Does Not Do

- It does not fetch or poll anything itself — it is data a Curator (or a
  future scheduler) reads. See `CURATOR-FRAMEWORK.md` for how a Curator
  actually consumes it.
- It does not replace `docs/DECISIONS.md`'s ADRs — adding a new
  `source_type` value is still an architectural decision requiring an ADR,
  not just a registry entry.
