# Knowledge-Curator-V2 — Test Results (Sprint 006, 2026-07-15)

Full results for the seven scenarios required by Sprint 006, Aufgabe 6. All
runs executed against the real, live `Knowledge-Curator-V2` workflow (n8n
id `knowledgeCuratorV2`) via an isolated, temporary container sharing the
live `n8n` service's volumes and `ai-network`:

```bash
docker run --rm \
  -v /Mnemosyneum/services/ki/n8n/data:/home/node/.n8n \
  -v /Mnemosyneum/docs:/home/node/.n8n-files/docs:ro \
  -v /Mnemosyneum/knowledge:/home/node/knowledge \
  -v /Mnemosyneum/generated:/home/node/generated \
  -e NODE_FUNCTION_ALLOW_BUILTIN=crypto,fs,path \
  --network ai-network \
  n8nio/n8n execute --id=knowledgeCuratorV2 --rawOutput
```

This runs a second, independent n8n process against the same on-disk data
as the live service, without conflicting with it (the CLI `execute`
command cannot run inside the already-running `n8n` container directly —
its Task Broker port collides with the live server's).

---

## 1. New source, new document

**Setup**: `knowledge/sources/mnemosyneum-charta.json` registered
(`active: true`, `last_known_checksum: null`), pointing at the real
`docs/architecture/Mnemosyneum-Charta.md`.

**Result**: `success`. Produced
`knowledge/it/mnemosyneum-a-local-documented-ai-knowledge-system.json` —
schema-valid (verified with `scripts/validate-knowledge-object.py`), real
LLM-generated title/summary/keywords, `sammlung: "it"` and
`kategorie: "Architecture"` correctly taken from the registry entry (not
the LLM). Registry entry updated: `last_successful_run` set,
`last_known_checksum` set to the document's SHA-256.

## 2. Disabled source

**Setup**: `knowledge/sources/knowledge-architecture-doc.json`,
`active: false`.

**Result**: `inactive_skipped`. Never read, no checksum computed, no LLM
call, no registry field touched — confirmed by the "Discover Sources &
Check Changes" node's output for this item.

## 3. Unchanged document

**Setup**: re-ran the workflow immediately after scenario 1, no content
change.

**Result**: `skipped_unchanged`. Checksum matched
`last_known_checksum`; no LLM call (the run's `lastNodeExecuted` was
`Filter: Needs Processing` — the AI Agent and write step never executed
at all); `last_successful_run` was still updated (a skip is a successful
outcome per ADR-0015's status model) and `last_error` stayed `null`. No
duplicate file appeared under `knowledge/it/`.

## 4. Changed document

**Setup**: a temporary test source (`test-change-detection`, sammlung
`general`) pointing at a temporary fixture file; ran once, edited the
fixture's content, ran again.

**Result**: run 1 → `success` (new object written). Run 2 →
`needs_processing` correctly detected (checksum differed), LLM re-invoked,
a new Wissensobjekt written (different `id`, since the LLM produced a
different title from the changed content). `mnemosyneum-charta`, unchanged
in the same run, correctly stayed `skipped_unchanged` — proving per-source
independence, not a global re-process.

**Known limitation observed**: the second object was **not** linked to the
first via a `supersedes` relation, and the first was not marked
`status: superseded` — ADR-0014's versioning model for this case isn't
fully wired up yet. Recorded as a follow-up in `docs/TODO.md`, not silently
left undocumented.

## 5. Broken/unreadable document

**Setup**: a temporary test source (`test-broken-path`) with `uri`
pointing at a nonexistent file.

**Result**: `failed_unreadable`. `last_error` recorded
(`"source content not found at resolved path for uri '...'"`, with
timestamp). No Wissensobjekt written. No exception propagated — the run's
overall status was still `success` (the *workflow* ran fine; the
*source's* processing correctly failed in isolation).

## 6. Schema failure

**Setup**: a temporary test source (`test-bad-sammlung`) with
`sammlung: "not_a_real_sammlung"` — written directly (bypassing
`scripts/validate-knowledge-object.py`, which would have rejected this
registry entry itself) specifically to test the Curator's *own* internal
write-gate, not the external validator.

**Result**: the LLM call succeeded (content was fine), but
`Validate & Write Wissensobjekt`'s hand-rolled schema check caught
`sammlung not in allowed set: not_a_real_sammlung` and refused to write.
**No file was created** — confirmed no `knowledge/not_a_real_sammlung/`
directory exists on disk. `last_error` recorded the exact validation
failure. This is the direct proof of Aufgabe 5's requirement: "Ungültige
Wissensobjekte dürfen nicht gespeichert werden."

## 7. Combined run (multiple sources, mixed outcomes, in one execution)

The scenario 6 test run also included scenarios 2, 3 and 5 simultaneously
(five registered sources, one execution): each source resolved to its own
correct, independent status
(`inactive_skipped` / `skipped_unchanged` / `needs_processing` →
`failed_schema_validation` / `failed_unreadable`) with no cross-source
interference — direct evidence for ADR-0015's "one Dokument's failure must
not abort the others."

---

## Cleanup

All temporary test sources (`test-change-detection`, `test-broken-path`,
`test-bad-sammlung`) and the temporary fixture document were removed after
testing. Final state: two real registered sources
(`mnemosyneum-charta`, `knowledge-architecture-doc`) and one real
Wissensobjekt, all passing `scripts/validate-knowledge-object.py --all`.

## Infrastructure Check

`docker ps` confirmed all seven containers (the four just exercised plus
Home Assistant, Zigbee2MQTT, Mosquitto) remained `Up` throughout testing;
none were restarted by these isolated one-off test containers.
