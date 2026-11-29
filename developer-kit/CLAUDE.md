# Claude-Specific Notes

Read `SESSION.md` first — everything there applies. This document only
covers what's specific to Claude (Claude Code / the Claude Agent SDK)
working in this repository.

---

# Environment

Sessions run with direct shell access to the actual Mnemosyneum host (not a
sandboxed copy) — commands like `apt install`, `docker`, `systemctl`, and
file edits under `/Mnemosyneum` take effect immediately on the real system.
Treat every command accordingly; there is no separate "apply" step.

---

# Sprint-Style Work

This project is largely driven in discrete, numbered sprints (see
`docs/DECISIONS.md`'s ADR sequence for the pattern), each scoped to one or
two concrete deliverables. Within a sprint:

- Use a todo list for anything with more than a couple of steps — it's the
  visible record of what's done, in progress, and pending, both for the
  user and across a long session.
- Follow the six-step workflow (`DEVELOPMENT.md`) per deliverable, not once
  loosely across the whole sprint.
- Respect the sprint's stated scope boundary literally. If a sprint prompt
  lists specific documents or files to update, treat that as the actual
  boundary, not a suggestion — note anything else that seems worth doing in
  `docs/TODO.md` instead.

---

# Tool Use Patterns That Have Worked Here

- Read a file (or run the read-only check) before editing or acting on it,
  even if a very similar check happened earlier in the session — state
  changes, and re-verifying is cheap compared to acting on stale
  information.
- For multi-step infrastructure changes, narrate briefly as you go (one
  sentence at key moments — a finding, a direction change, a completed
  phase) rather than going silent for the whole operation or narrating
  every command.
- Long-running or multi-command verification (starting a stack, waiting for
  HTTP readiness, running a benchmark) is well suited to a single script
  (`scripts/`) rather than many ad hoc shell calls — see
  `scripts/benchmark.sh`.

---

# Session Continuity

If a session is interrupted or resumed ("wo warst du", "fahre fort"), don't
assume the todo list or your last stated plan is still accurate — re-check
actual repository and system state (`git status`, `docker ps`, relevant
file contents) before continuing, the same as starting fresh
(`SESSION.md`, "Before Doing Anything"). State may have changed, or your
last actions may have completed after the interruption.
