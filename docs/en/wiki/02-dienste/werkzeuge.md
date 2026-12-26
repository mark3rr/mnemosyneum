# Shared tools

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/werkzeuge.md)

The chat, voice/terminal and the `mnemo` command all use the **same** tool list.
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
- **Changing** — **never runs on a request alone**: create a note, send an
  iMessage, add something to the shopping list. A call queues a **proposal**. In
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
3. **Use a changing tool:** e.g. in the chat say "make a note …". The chat replies
   that the proposal is now in your app.
4. **Confirm in the app:** open the app, tap **Yes** on the proposal — now the
   note is created / the message sent.

---

## Verification

- `mnemo werkzeuge` lists the tools by group and marks the changing ones.
- A proposal appears in the app and runs only after "Yes"; after "No" nothing
  happens.

---

## Common problems

- **"Queued as a proposal in your app" but nothing in the app:** the app screen
  for general proposals is still being added. Until then the proposal waits;
  shopping-list proposals already appear as usual.
- **The chat doesn't use the tool on its own:** that depends on the chat model;
  ask it explicitly ("create a note: …").

---

## Undo

Decline a proposal in the app with **No** — then it is never run. Actions that
already ran you change where they live (Apple Notes, Messages, the shopping list).

---

## Further reading

- [Shared reminders](erinnerungen.md) — the "only after yes" model.
- Developer background: ADR-0213 in `docs/DECISIONS.md`.
