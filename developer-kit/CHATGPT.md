# ChatGPT and Codex

Read `SESSION.md` and `CONTEXT.md` first. Codex sessions with a checkout
follow the shared editor and reviewer rules in `SESSION.md`. Check the
local branch against the intended revision before using a handoff.

---

# Environment Differences From Claude Code

Unless connected through a specific tool/connector that gives it live shell
or file access to the Mnemosyneum host, ChatGPT is working from whatever
context the user pastes or describes in conversation, not from the actual
repository or running system. This matters:

- **Don't assume file contents, command output, or system state** —
  including anything stated earlier in the same conversation — are still
  accurate unless the user just provided them. Ask for the current output
  of a command rather than reasoning from a description of it.
- **Don't propose destructive or irreversible commands as if verified** —
  frame them clearly as *proposed* commands for the user (or a
  tool-connected session) to run and check, not as actions already taken.
- If genuinely connected with execution access for a given session, the
  same rules as `CLAUDE.md` apply without exception — the tool used does
  not change the standard.

---

# Where ChatGPT Fits

Well suited to: drafting documentation and ADR text for the user to review
and commit, design discussion and architecture tradeoffs before a sprint
starts, reviewing pasted code/config/logs for issues, and general
reasoning support. Less suited to: anything requiring verification against
the live host state without a live connection to it — hand that to a
session with actual access.

---

# Handoff

If ChatGPT drafts something meant to be executed or committed (a config
change, an ADR, a script), make it copy-pasteable and self-contained enough
that a Claude Code (or other tool-connected) session — or the user directly
— can apply it without needing the rest of the ChatGPT conversation for
context. Per `SESSION.md`: don't rely on conversational memory persisting
between sessions, and that includes *between assistants*.
