# Documentation Standard

Documentation is source of truth (`PROJECT.md`, Core Principle 3). Code and
infrastructure change; if the docs don't change with them, the docs are
wrong, not the code.

---

# Where Documentation Lives

| Location | Purpose |
|---|---|
| `docs/SYSTEM.md` | Current state, snapshot-style. Always describes *now*, not history. |
| `docs/DECISIONS.md` | ADRs. The permanent historical record of *why*. Never edit a past ADR's decision — append a new one that supersedes it. |
| `docs/TODO.md` | Open, concrete follow-up tasks. Checked off, not deleted, when done (see recent entries for the pattern: `- [x] ... (siehe ADR-XXXX, erledigt YYYY-MM-DD)`). |
| `docs/ROADMAP.md` | Long-term vision and project areas. Rarely changes. |
| `docs/reference/` | Point-in-time reference material meant to be compared against later (e.g. `BENCHMARK-BASELINE-*.md`). Named with the date it was captured. |
| `docs/integrations/` | One file per external system/integration (e.g. `ecoflow-cloud.md`). |
| `docs/architecture/` | Longer-form architectural documents that don't fit the ADR format. |
| `inventory/` | Point-in-time facts about the actual host — hardware, network, storage, shares, and accounts/service logins (`accounts.md`). Facts, not decisions (that's an ADR) and not credential values (that's `developer-kit/SECRETS.md`'s domain). |
| `docs/wiki/` | The User Wiki (ADR-0022) — task-oriented "how", for non-developers (the operator in the future, non-technical users, future administrators). One article per task, following `docs/wiki/VORLAGE.md`'s fixed structure. Never a substitute for the rest of this table — see "The User Wiki Is Not Developer Documentation" below. |
| `templates/` | Reusable templates (e.g. `MIGRATION_CHECKLIST.md`). Each application of a template is appended to the same file as a new dated section, not copied into a new file. |
| `developer-kit/` | This kit. Rules, not history. |

---

# ADR Format

Every ADR in `docs/DECISIONS.md` follows this shape:

```
# ADR-NNNN

## Title
## Status        (Accepted — this project has not used Proposed/Rejected/Superseded yet)
## Date
## Context        (what problem, what was discovered during investigation)
## Decision        (numbered list of what was actually done)
## Consequences    (what changes as a result, including things intentionally left undone)
```

ADR numbers are sequential and never reused. Write an ADR whenever a change:

- alters the repository or runtime architecture (a new `services/` layout, a migration, a new stack),
- fixes a misconfiguration whose root cause is non-obvious (wrong APT repo, wrong driver branch — see ADR-0008, ADR-0009),
- makes a call between two or more legitimate approaches with lasting effect.

Routine changes (a config tweak, a runtime data sync) don't need an ADR —
the commit message is enough.

---

# Language

- **English**: `docs/DECISIONS.md`, `docs/SYSTEM.md`, `docs/reference/`, this kit. Technical precision, ADR is an established English-language format, and this is the language the codebase and tooling already use.
- **German**: `docs/TODO.md`, `docs/ROADMAP.md`, `docs/wiki/`. Day-to-day planning documents and the User Wiki (ADR-0022) are written in the maintainer's/audience's working language — the wiki's audience (the operator, non-technical German-speaking users) determines this, not the codebase's English default.
- Match the existing language of a document you're editing. Don't convert a document's language as a side effect of an unrelated change.

---

# The User Wiki Is Not Developer Documentation

`docs/wiki/` (ADR-0022) answers a different question than everything
else in this table: not "why was this decided" but "how do I use this".
Two consequences:

- **A sprint that changes user-visible behavior is not documented until
  the relevant wiki article is updated**, in addition to (not instead of)
  any ADR/`SYSTEM.md`/Developer Kit update the change also needs — see
  `DEVELOPMENT.md`'s Step 5. A new service, a changed hands-on procedure,
  or a renamed field a human enters by hand all qualify; a pure
  refactor with no user-visible change does not.
- **Never duplicate an ADR's reasoning into a wiki article, and never
  write step-by-step instructions into an ADR.** If a wiki article needs
  to justify *why* a step exists, link to the ADR instead of restating
  it (`docs/wiki/VORLAGE.md`'s own writing rules).

---

# Writing Style

- Short sections, `---` between them. No walls of prose.
- State facts and decisions, not narration of the process that led to them (that belongs in the git commit body, not the doc).
- A claim like "X is installed" or "Y runs from Z" must be true at the moment of writing — verify, don't assume from memory (see `SESSION.md`).
- No comments-explaining-comments. If a document needs a sentence to explain why a rule exists, include that sentence once, not on every reference to the rule.

---

# Keeping Documentation From Going Stale

This has already happened once: `docs/integrations/ecoflow-cloud.md` referenced a pre-migration path for months after ADR-0006 moved it (fixed in ADR-0010). `docs/README.md` still describes the pre-KGS-0004 `/AI` + `/HomeAssistant` top-level layout.

When a change makes an existing document's claims false — a moved path, a removed component, a superseded decision — fix that document in the same piece of work, even if it wasn't the primary target. If fixing it fully is out of scope, leave a `docs/TODO.md` entry rather than nothing.
