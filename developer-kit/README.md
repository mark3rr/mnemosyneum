# Developer Kit

This is the entry point for anyone — human or AI — working on Mnemosyneum.

Read `PROJECT.md` first. It defines the mission, principles and scope. Every
other document here exists to make those principles operational.

---

# Reading Order

1. `PROJECT.md` — mission, principles, non-goals. Read once, refer back often.
2. `REPOSITORY.md` — where things live. Read before creating or moving any file.
3. `SESSION.md` — how an AI assistant should conduct a working session.
4. [CONTEXT.md](CONTEXT.md) — current project handoff, checked against Git on every start or resume.
5. Then, as needed:
   - `DEVELOPMENT.md` — the analyse → plan → implement → test → document → commit workflow.
   - `CODING.md` — conventions inside files (YAML, shell, naming).
   - `GIT.md` — commit conventions.
   - `DOCKER.md` — Compose and container conventions.
   - `N8N.md` — workflow automation conventions.
   - `KNOWLEDGE.md` — how knowledge is captured and retrieved.
   - `DOCUMENTATION.md` — how documentation itself is written and where it lives.
   - `OPERATIONS.md` — backups, host-level changes, Known Good States.
   - `CLAUDE.md` / `CHATGPT.md` — assistant-specific notes on top of `SESSION.md`.
   - `docs/architecture/AGENT-INTERFACE.md` / `COMMAND-CENTER.md` — the
     `mnemo` terminal tool and the agent-agnostic interface it hands
     sprints/tasks off through (ADR-0023/ADR-0024).

---

# What This Kit Is

A set of rules distilled from how the project has actually been built, not
an aspirational process imposed in advance. Where a document describes a
convention, that convention is already in use elsewhere in the repository —
check `git log` or `docs/DECISIONS.md` if you want the precedent.

# What This Kit Is Not

Not a replacement for `docs/DECISIONS.md` (the ADRs are the historical
record of *why*) or for `docs/SYSTEM.md` (the current state). This kit is
the *how* — the rules that stay stable across individual decisions.

---

# Keeping This Kit Current

If a sprint establishes a new convention (a new file location, a new commit
pattern, a new operational procedure), update the relevant document in the
same commit or the next one. Stale rules are worse than no rules.
