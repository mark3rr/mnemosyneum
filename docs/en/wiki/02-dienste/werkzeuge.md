# Shared tools

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/werkzeuge.md)

The chat can use tools; `mnemo werkzeuge` shows the list.
Read-only tools run straight away; tools that change something run only after a
**confirmation in the app**.

---

## Goal

After this article you know which tools exist, which run immediately and which you
confirm in the app before anything happens.

---

## Requirements

- The Job API is running (it keeps the list and the confirmations).
- For the changing tools: the iPhone app (confirms with Face ID / Touch ID).

---

## Two kinds of tool

- **Read-only** — runs at once, changes nothing: ask the knowledge base, search
  the web, read a web page, system state, search recipes, read the shopping list.
- **Changing** — **never runs on a request alone**: create a note (only in
  the folders "Mnemo" and "Rezepte"), send an iMessage, add something to the shopping list. A call queues a **proposal**. In
  the app you see the proposal and tap **Yes** or **No**. Only after "Yes" does
  anything actually happen.

This is deliberate: the chat and the terminal may **propose**, only an
administrator applies, in the app. So a lost terminal can at most leave a proposal
you decline — it can never confirm by itself.

---

## Step-by-step

1. **See the list:** in the terminal run `mnemo werkzeuge` — it shows per tool
   whether it only reads or is confirmed in the app.
2. **Use a read-only tool:** just ask in the chat or speak at the terminal — the
   answer comes at once.
3. **Use a changing tool:** in the chat tap **+** and switch on the tool
   **mnemosyneum**, then say e.g. "create a note: …". If you name no folder, it goes
   into "Mnemo". The chat replies that the proposal is now in your app.
4. **Confirm in the app:** open Messages, unlock with Face ID, tap **Proposals**.
   All details and the full text are shown there. After **Yes** the app says
   "Queued"; the Mac carries it out as soon as it is awake. Proposals for the
   shopping list are under **Reminders**.

---

## Verification

- `mnemo werkzeuge` lists the tools by group and marks the changing ones.
- A proposal appears in the app and runs only after "Yes"; after "No" nothing
  happens.

---

## Common problems

- **No note yet after "Yes":** "Queued" does not mean done. Wake the Mac; the Mac
  app must be running.
- **"Notizen sind nur in diesen Ordnern erlaubt"** (notes are only allowed in these
  folders): the Mac app writes only to "Mnemo" and "Rezepte". Other folders are
  refused right away.
- **"Already answered":** each proposal can be answered exactly once.
- **"Please try again in a minute":** too many requests in a short time. The
  proposal stays open.
- **The chat doesn't use the tool on its own:** that depends on the chat model;
  ask it explicitly ("create a note: …").

---

## What has been tested

- **On the iPhone:** showing a proposal, Yes, note created (2026-12-26).
- **Only in the simulator:** No, leaving the app and unlocking again, too many
  requests.
- **Not tested yet:** sending an iMessage and calling a tool from the chat.

---

## Undo

Decline a proposal in the app with **No** — then it is never run. Actions that
already ran you change where they live (Apple Notes, Messages, the shopping list).

---

## Further reading

- [Shared reminders](erinnerungen.md) — the "only after yes" model.
- Developer background: ADR-0213 in `docs/DECISIONS.md`.
