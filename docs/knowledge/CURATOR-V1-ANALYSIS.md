# Curator V1 — Deviation Analysis

A complete comparison of the existing `Knowledge-Curator-V1` workflow
(`workflows/Knowledge-Curator-V1.json`, n8n id `nEVpMepspkP2mNFt`) against
ADR-0014 (Knowledge Architecture), ADR-0015 (Curator Framework), the
Knowledge Source Registry (ADR-0016), and
`docs/knowledge/schema/knowledge-object.schema.json`. Written before
migration (ADR-0017) so the migration's scope is traceable to a concrete
list, not a vague "bring it up to date."

---

# What V1 Actually Does

Nodes, in order: Manual Trigger → Read/Write Files from Disk (reads a
hardcoded path) → Extract from File (to text) → AI Agent (`qwen3:8b` via
Ollama, system prompt defining a small JSON schema) → Structured Output
Parser → Code node (unwraps `item.json.output`) → Convert to File
(`mnemosyneum-charta.json`) → Read/Write Files from Disk (writes to
`/home/node/generated/test123456.json`).

Its prompt-defined output schema:

```json
{
  "title": "",
  "summary": "",
  "keywords": [],
  "category": "",
  "importance": "low|medium|high"
}
```

---

# Deviations

## 1. Hardcoded source (violates the Source Registry requirement, ADR-0016)

The input path,
`/home/node/.n8n-files/docs/architecture/Mnemosyneum-Charta.md`, is a
literal string in the "Read/Write Files from Disk" node's `fileSelector`
parameter. There is no registry lookup, no concept of "which sources exist"
or "which are due" — adding a second source means editing this node.

## 2. Output field names and shape don't match `knowledge-object.schema.json`

| Schema requires | V1 produces | Deviation |
|---|---|---|
| `id` | — | Missing entirely (no slug generation) |
| `title`, `summary`, `keywords` | present | Match |
| `importance` | present | Match |
| `sammlung` | — | Missing entirely |
| `kategorie` | `category` | **Wrong key** (English `category`, schema requires German `kategorie`) — would fail `additionalProperties: false` even if renamed, since `category` isn't a defined schema property |
| `tags` | — | Missing entirely |
| `source` (`type`, `uri`, `retrieved_at`, `checksum`) | — | Missing entirely — no provenance recorded at all |
| `curator` (`name`, `version`) | — | Missing entirely |
| `version`, `status`, `created_at` | — | Missing entirely |
| `relations`, `chunks`, `document_ref`, `superseded_by` | — | Missing (acceptable — optional fields, and chunking/embedding is explicitly a separate pipeline stage per ADR-0015, not a Curator's job) |

Net: V1's raw output would fail schema validation on both counts a strict
validator checks — missing required properties, and an undeclared property
(`category`) under `additionalProperties: false`.

## 3. Wrong, temporary output location (violates ADR-0014's storage layout)

V1 writes to `/home/node/generated/test123456.json` — inside the
ephemeral, gitignored `generated/` directory, under a generic filename
that isn't derived from the content at all. ADR-0014 requires committed
Wissensobjekte at `knowledge/<sammlung>/<id>.json`. A second, intermediate
write (`Convert to File` → `mnemosyneum-charta.json`, never actually
persisted to disk, just passed to the next node) appears to be leftover
scaffolding from the one manual test run, not a deliberate two-stage
design.

## 4. No schema validation before writing (violates ADR-0015's error handling)

Nothing checks the LLM's structured output against the schema before it's
written. ADR-0015: "Ungültige Wissensobjekte dürfen nicht gespeichert
werden" (this sprint's explicit requirement) has no enforcement point in
V1 at all.

## 5. No change detection / checksum (violates ADR-0015's versioning + this sprint's Aufgabe 4)

V1 has no concept of "has this source changed since last time" — every
manual trigger re-runs the full LLM pipeline unconditionally, even against
identical content. No `last_known_checksum` is read or written (there's no
registry to hold it, see #1).

## 6. No status model (violates ADR-0015)

ADR-0015 defines `success` / `partial` / `failed` / `skipped`. V1 has no
explicit status output at all — if the LLM agent or the structured-output
parser fails, the workflow simply errors, with no recorded reason
distinguishable from any other n8n failure, and nothing preventing a
partial/garbage write (there isn't a write-gate to begin with, see #4).

## 7. No registry write-back

Follows directly from #1: with no registry, there is nothing for a
successful or failed run to update (`last_successful_run`, `last_error`,
`last_known_checksum`).

---

# What V1 Gets Right (kept, not replaced, in the migration)

- **Text extraction and LLM analysis work correctly** — "Extract from
  File" → "AI Agent" → "Structured Output Parser" is a sound, proven
  pattern; V2 reuses it rather than redesigning it.
- **Model choice** — `qwen3:8b` via Ollama was deliberately chosen for
  tool-calling/structured-output support
  (`docs/roadmap/Phase-02-Wissenssystem.md`, Session 003). No reason to
  change it.
- **The core content fields are the right starting point** — `title`,
  `summary`, `keywords`, `importance` map directly onto
  `knowledge-object.schema.json`; the schema was deliberately designed as
  a superset of V1's working output (ADR-0014), not a replacement of it.

---

# Scope for the Migration (ADR-0017)

Every deviation above except none — all seven are in scope for the V1→V2
migration, since together they're exactly what "migrate the Curator onto
the Source Registry and Knowledge Architecture" means. See ADR-0017 for
the concrete solution per deviation.
