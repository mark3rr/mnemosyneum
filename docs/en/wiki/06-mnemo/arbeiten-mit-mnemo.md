# Working with mnemo

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/arbeiten-mit-mnemo.md)

An overview of the daily workflow with the command centre – which command is for what and
in which order you use them.

---

## Goal

After this article you know which `mnemo` command you need for which step of your work,
without reading every article of this chapter.

---

## Requirements

Access to the server via SSH or Termius.

---

## Handing work between Codex and Claude Code

Run `mnemo handoff` to read the local note. In a Git checkout it also
shows the current revision and the last commit that touched the note.
The command runs locally without starting an agent or sending data.

1. Open the intended revision. Codex and Claude Code follow the shared
   rules in `AGENTS.md` and `developer-kit/SESSION.md`. Both check
   `developer-kit/CONTEXT.md` against the files.
2. One editor records the goal, changes, test results and a specific
   question for the reviewer. Other checkouts see the note once they
   have integrated the corresponding commit.
3. Ask the other assistant for an independent review. On the server,
   `mnemo review HEAD` asks the configured agent about the current
   commit. Use `mnemo review <commit-id>` to select a different commit.
   Plain `mnemo review` covers local changes.
4. Read `mnemo report <id>`. The editor evaluates the findings and
   verifies corrections. A finished job alone cannot establish approval.

Review jobs skip wiki publication. Check that the selected provider may
see the material before starting a review. Claude Code plan mode offers
no operating system isolation. There is no automatic provider switch.
Keep private chats, credentials and raw media out of the handoff and
Git. The public package starts with a blank template.

## Step by step

The typical workflow, in the order you actually need the commands:

1. **Connect and check the state.** After logging in: `mnemo status` – a quick look
   whether everything runs and whether something is already working.
2. **Commission something new.** If the work is large and has several parts:
   [Creating a sprint](sprint-erstellen.md) (`mnemo sprint`). If it's small and narrowly
   defined: [Creating a task](task-erstellen.md) (`mnemo task`). Both ask for title,
   description and optional notes and then start on their own in the background.
3. **Close the session if you want.** As soon as `mnemo` has shown you a job ID, you can
   close Termius/SSH – the job keeps running independently.
4. **Check later how far the job is.** [Monitoring status](status-ueberwachen.md)
   (`mnemo status <id>` or `mnemo queue`).
5. **Look into details if something is unclear.** [Reading logs](logs-lesen.md)
   (`mnemo logs <id>`) shows exactly what the job is doing or did.
6. **Read the result at the end.** [Reading reports](reports-lesen.md)
   (`mnemo report <id>`) shows the summary once the job is finished.

**Asking the knowledge base instead of commissioning a task.** `mnemo` also has commands
that change nothing in Mnemosyneum but only answer from the knowledge base:
[`mnemo ask "..."`](frage-stellen.md) for a written answer with sources,
[`mnemo search "..."`](wissen-durchsuchen.md) for the raw matches, and
[`mnemo chat`](chat-fuehren.md) for a longer conversation. Technically these run like
`sprint`/`task` (same job system, same `status`/`logs`/`report` commands) – `chat` is the
only exception that stays in the foreground, because a conversation needs ongoing input
(see [Having a chat](chat-fuehren.md)). For a spoken question (as an audio file) there's
also [`mnemo voice <file.wav>`](sprachdialog.md).

**Checking the system state.** Besides `mnemo status` and `mnemo doctor` there's
`mnemo interfaces` – an overview of whether Open WebUI, the Ask API, the speech service and
the Home Assistant connection are reachable right now. `mnemo doctor` also checks whether and
for how long Claude is still signed in. `mnemo update` fetches new program
changes (`git pull`) and restarts the background services that need it – but aborts instead
of overwriting anything if there are your own unsaved changes. `mnemo bausteine` shows and
changes the installed building blocks.

---

## Verification

Without looking it up you can say: "For a new, larger task I use `mnemo sprint`, for a small
one `mnemo task`, and afterwards I check with `mnemo status <id>` and `mnemo report <id>`
what happened."

---

## Common problems

- **Wanting to check right after starting and finding nothing:** a job needs time –
  `mnemo status <id>` shows "RUNNING" while it's working; that's normal, not an error.
- **A job ends after a few seconds, or `mnemo` only shows `[exited]`:** usually the Claude
  sign-in has run out. `mnemo doctor` says so, `claude auth login` fixes it, see
  [Signing in to Claude again](../04-betrieb/kommandozeile.md#signing-in-to-claude-again).
- **Didn't write down the job ID:** `mnemo queue` shows all previous jobs with their IDs
  again.

---

## Undo

Not applicable for this overview – the linked articles describe what can be undone.

---

## Further reading

- [Creating a sprint](sprint-erstellen.md)
- [Creating a task](task-erstellen.md)
- [Monitoring status](status-ueberwachen.md)
- [Reading logs](logs-lesen.md)
- [Reading reports](reports-lesen.md)
- [Asking the knowledge base](frage-stellen.md)
- [Searching knowledge](wissen-durchsuchen.md)
- [Having a chat](chat-fuehren.md)
- [Voice dialogue](sprachdialog.md)
