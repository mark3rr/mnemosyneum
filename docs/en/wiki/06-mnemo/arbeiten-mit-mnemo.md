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
the Home Assistant connection are reachable right now. `mnemo update` fetches new program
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
