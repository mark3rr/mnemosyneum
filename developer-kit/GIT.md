# Git Conventions

---

# Commit Messages

Format, consistent across the project's history:

```
<type>(<scope>): <short imperative summary>

<body: what changed and why, wrapped prose, blank line between paragraphs>

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
```

- **type**: `feat`, `docs`, `chore`, `fix` — matching what actually
  happened. `feat` for new capability, `docs` for documentation-only
  changes, `chore` for routine/generated state sync (e.g. Zigbee2MQTT
  coordinator backups), `fix` for correcting something broken.
- **scope**: the affected domain or component in parentheses — `(ki)`,
  `(ai)`, `(n8n)`, `(zigbee2mqtt)`, `(roadmap)`. Omit only for changes that
  are genuinely repository-wide.
- **summary**: imperative, lowercase after the colon, no trailing period.
- **body**: explains *why*, not a restatement of the diff. Reference the
  ADR if one exists (`see ADR-0012`). If something was deliberately left
  undone or flagged as a follow-up, say so here — it's how later sessions
  find out about it without re-deriving it.
- The `Co-Authored-By` trailer is added whenever an AI assistant made the
  change, regardless of which assistant.

---

# Commit Granularity

One logical change per commit. A sprint that touches infrastructure and
documentation for the same reason (e.g. a migration) still typically
splits into at least two commits: the functional change, and the
documentation that records it — see `7893d82` / `7e46ab8` for the pattern.
Unrelated changes (e.g. a Zigbee2MQTT runtime-state drift noticed along the
way) get their own commit, never folded into the commit they happened to be
noticed next to.

---

# What Never Happens

- **No `--amend`.** A new commit, always — even to fix a mistake in the
  previous one. Amending destroys history that might already be relevant
  elsewhere.
- **No `--no-verify`, no skipped hooks.** If a hook fails, fix the
  underlying issue.
- **No force-push, no `reset --hard`, no history rewrite** without
  explicit, scoped user authorization for that specific action.
- **No committing without being asked.** Even mid-sprint, a commit happens
  because the workflow's Step 6 (`DEVELOPMENT.md`) says it's time, not
  proactively "just in case".

---

# Before Every Commit

1. `git status` — check nothing unexpected is staged (a stray credential
   file, an accidentally-large binary).
2. `git diff` (staged) — read the actual change, not just the file list.
3. Tests for that change passed (`DEVELOPMENT.md` Step 4).

---

# Untracked Directories and Scope

Finding an unfamiliar untracked directory or file is not licence to delete
it. Investigate first (see the `git/ecoflow_cloud` orphaned-clone
investigation, ADR-0010, as the pattern to follow: check references, check
git history of anything that mentions it, confirm it's genuinely
superseded before removing). If it's ambiguous, leave it and ask — don't
guess.
