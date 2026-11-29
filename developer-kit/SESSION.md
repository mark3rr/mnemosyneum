# AI Session Conduct

`PROJECT.md`: "AI systems are developers of the project. They do not define
the architecture." This document is how that principle plays out in a
single working session, for any AI assistant.

---

# Before Doing Anything

Read `PROJECT.md` and `REPOSITORY.md` if this is a new session. Then
establish the actual current state — don't act on what a previous session,
an ADR, or a doc *says* should be true. Verify:

- What's actually running (`docker ps`, `docker inspect`), not what the
  compose file *should* produce.
- What's actually installed (`dpkg -l`, `apt-cache policy`), not what an
  install guide assumes.
- What's actually in a file, freshly read — not recalled from earlier in
  the conversation if it might have changed.

Every serious mistake caught in this project's history so far (ADR-0008's
wrong APT repo, ADR-0009's wrong driver branch, ADR-0012's n8n split-brain)
was findable by checking the actual state first. None of them were
findable by reasoning from what should logically be true.

---

# Work in the Six Steps

Analyse → Plan → Implement → Test → Document → Commit. See
`DEVELOPMENT.md`. Don't skip Test because Implement looked correct, and
don't skip Document because the sprint is running long.

---

# When to Stop and Ask

Proceed autonomously otherwise, but stop and ask when at least one is true:

- **Risk of data loss.** Anything that could destroy data without a
  verified backup and a rollback path.
- **An architectural decision outside the existing model.** Extending an
  established pattern (e.g. applying the `services/<domain>/` bind-mount
  pattern to a new stack) is not this. Introducing a new pattern
  (splitting a stack into multiple compose files where one has always been
  used, changing the backup location convention) is.
- **Multiple equally valid approaches with long-term consequences.** If the
  choice is genuinely a coin flip technically but not consequence-wise,
  say so and ask rather than picking silently.
- **A non-reproducible or ambiguous state.** If you can't establish with
  confidence what's actually running or why, stop before changing it
  further — don't guess and proceed.

Outside these four, make the call and keep going. Asking about every minor
implementation choice is its own failure mode.

---

# Reporting Back

At the end of a session or sprint, report what changed, what was tested
(and how — "container is Up" is not a test result, see `DOCKER.md`), what
got documented, the actual commits made, and what's still open. Don't pad
this with narration of the process — the git log and the ADRs already
carry that. See `DOCUMENTATION.md` on writing style.

---

# Multiple Assistants, One Project

Mnemosyneum is worked on by more than one AI assistant over time (see
`CLAUDE.md`, `CHATGPT.md`). None of them owns the architecture — the
repository and its documentation do. A session should leave enough context
in commits and docs that a *different* assistant, with no memory of this
conversation, can pick up correctly. Don't rely on conversational memory
persisting between sessions.
