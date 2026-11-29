# n8n Conventions

n8n is the workflow automation and orchestration layer — currently the
engine behind the Knowledge Curator (see `KNOWLEDGE.md` and
`docs/roadmap/Phase-02-Wissenssystem.md`), and expected to grow into the
general automation layer between Mnemosyneum's services.

---

# Where It Runs

`compose/ki/ollama.yml`, service `n8n`, Compose project `ki`. Data
(workflows, credentials, execution history) is bind-mounted from
`services/ki/n8n/data` — see `DOCKER.md`. That directory is
`.gitignore`d in full: it contains encrypted credentials and is
runtime/session state, not source.

Mounted into the container, read-only unless noted:

| Container path | Host source | Purpose |
|---|---|---|
| `/home/node/.n8n` | `services/ki/n8n/data` | n8n's own state (workflows, credentials, execution DB) |
| `/home/node/.n8n-files/docs` | `docs/` (read-only) | Lets workflows read project documentation as a knowledge source |
| `/home/node/knowledge` | `knowledge/` (read-write, since ADR-0016) | The Knowledge Source Registry and Wissensobjekte — see `KNOWLEDGE.md` |
| `/home/node/generated` | `generated/` | Writable output location for ephemeral, non-knowledge artifacts |

---

# Code Node Sandbox

n8n's JS Task Runner disallows Node builtins (`fs`, `crypto`, etc.) inside
Code nodes by default — a security default, not a bug. This instance
allow-lists `crypto,fs,path` via `NODE_FUNCTION_ALLOW_BUILTIN`
(`compose/ki/ollama.yml`, see ADR-0017), because the Knowledge Curator
needs them (reading the Source Registry, hashing content, writing
Wissensobjekte). This applies instance-wide — any Code node in any
workflow on this n8n can use these three builtins, there's no per-workflow
scoping. Before writing a Code node that needs a builtin, check whether
it's in that list; if you need a different one, that's a compose-file
change (and worth asking whether the workflow really needs raw filesystem
access or whether an n8n-native node already does the job).

---

# Workflows Are Version-Controlled, Separately From Runtime State

The *running* workflow state lives in `services/ki/n8n/data` and is not
tracked (it's a live database). The *definition* of a workflow that's
worth keeping is exported as JSON to `workflows/` and committed:

- One JSON file per workflow.
- Human-readable filename (`Knowledge-Curator-V2.json`, not an opaque ID).
- Re-export and re-commit after a meaningful change to a workflow — the
  file in `workflows/` should always be importable to reproduce the
  workflow from scratch.
- A new major version of a workflow is a **new file**
  (`Knowledge-Curator-V1.json` → `...-V2.json`), the old one left in place,
  not overwritten — superseded, not deleted (ADR-0017), same append-only
  treatment as everything else versioned in this project.

---

# Model Choice for Tool-Calling Workflows

The Knowledge Curator moved to `qwen3:8b` specifically for tool-calling /
structured-output support (see `docs/roadmap/Phase-02-Wissenssystem.md`,
Session 003). If a workflow needs the LLM to call tools or return
constrained structured output (a JSON schema, a parser), verify the chosen
Ollama model actually supports that mode — not every locally-runnable model
does, and this project has already had to switch once for that reason.

---

# Dynamic Sub-Workflow Invocation (Execute Workflow)

Since Sprint 008 (ADR-0020/ADR-0021), the Pipeline Controller invokes a
Curator as a runtime-selected sub-workflow — the target `workflowId` is an
expression (`={{ $json.curator_workflow_id }}`), resolved from the Curator
Registry, not hardcoded. This works, but four non-obvious requirements had
to be discovered empirically building it (`docs/knowledge/PIPELINE-TEST-RESULTS.md`):

1. **The invoked workflow must be published, not just active/imported.**
   `n8n import:workflow` with `--activeState=fromJson` is not enough, and
   errors outright ("can only be used when n8n is running in queue or
   multi-main mode") — the actual requirement is
   `n8n publish:workflow --id=<workflow-id>` followed by a container
   restart. Without this, invocation fails at runtime with "Workflow is
   not active and cannot be executed", even though the workflow looks
   active in the UI/DB.
2. **The sub-workflow's trigger must be an `Execute Workflow Trigger` node
   with `inputSource: "passthrough"`.** The default (a defined input
   schema) rejects a caller that doesn't match it exactly, failing with
   "At least 1 field is required." `passthrough` (see `constants.js`'s
   `INPUT_SOURCE` values) accepts whatever the caller sends, no schema
   negotiation.
3. **The Execute Workflow node's `mode` defaults to `"once"`** ("run once
   with all items") — with multiple input items, only the sub-workflow's
   view of the *first* item's data is used; the rest are silently
   collapsed into one call instead of producing independent invocations.
   Set `"mode": "each"` explicitly to get one sub-workflow execution per
   input item.
4. **A downstream Code node that reads `$json` after such a call must set
   `"mode": "runOnceForEachItem"` explicitly**, not rely on the Code node
   default (`runOnceForAllItems`) — under the default, `$json` resolves to
   only the first item, silently dropping the rest even after fix #3 above.
   Both defaults fail the same way (first-item-only) for related but
   distinct reasons; both had to be overridden in the same workflow.

None of this is specific to Curators — any workflow that dynamically
selects a sub-workflow and expects multi-item behavior needs all four.

---

# Credentials

n8n credentials (API keys, connection strings entered through the n8n UI)
live encrypted inside `services/ki/n8n/data` and never enter Git. If a
workflow needs a new credential, add it through the n8n UI, not as a
plaintext environment variable in the compose file.

---

# The AI Agent Node's Structured Output Is Tool-Calling, Not Prompted JSON (ADR-0044, Sprint 013)

An `@n8n/n8n-nodes-langchain.agent` node with `hasOutputParser: true`
(the Curator's pattern) does **not** simply ask the model to "return
JSON" and parse whatever text comes back. Reading
`ToolsAgent/common.js` directly: it binds a synthetic tool called
`format_final_json_response` (built from the output parser's schema)
to the model via `bindTools`, appends its own `{formatting_instructions}`
to the system prompt telling the model about that tool, and its parser
(`getAgentStepsParser`) looks specifically for a *tool call* named
`format_final_json_response` in the agent's response steps -- not
for JSON in the model's plain-text `content`.

**A custom system prompt that also tells the model "return raw JSON,
do not use tool calls" fights this mechanism** -- the model receives
two, sometimes-conflicting sets of formatting instructions and
inconsistently follows one or the other depending on the input.
Found the hard way: `Knowledge-Curator-Markdown-V1`'s `DEFAULT_PROMPT`
(`Knowledge-Pipeline-Controller.json`) said exactly this, and fixing
the wording alone did not resolve a real, reproducible failure
("Model output doesn't fit required format") -- the actual root cause
was a document-size limitation (see below), but the prompt conflict
was real too and was fixed alongside it. **When using `hasOutputParser:
true` on an Agent node, write the custom system prompt to describe
the *content* you want (field meanings, tone, constraints), never the
*wire format* -- that is the output parser's job, communicated to the
model by the node itself, not by your prompt.**

A second, separate, and larger factor: **large inputs make a small
local model abandon the tool-calling task entirely.** Direct testing
against `qwen3:8b` with a real 35KB document (`docs/TODO.md`) found it
reliably returned valid structured output up to 8000 characters of
input and reliably abandoned the task (writing free-form prose
instead) at 12000+ characters, regardless of prompt wording. If a
Curator (or any other Agent-node workflow) processes arbitrarily large
documents, bound what actually reaches the model -- `core.py`'s
Extract Content node now sends a separate, size-capped `curation_text`
to the LLM while keeping the full `document_text` for downstream
chunking, rather than assuming a bigger context window will always be
available.
