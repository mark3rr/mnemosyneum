# Having a chat with the knowledge base

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/chat-fuehren.md)

How to have a longer conversation with `mnemo chat` instead of asking every question
separately with `mnemo ask`.

---

## Goal

After this article you can start `mnemo chat`, ask several questions in a row and know how
`chat` differs technically from `ask`.

---

## Requirements

Access to the server via SSH or Termius. An open, active terminal session during the whole
conversation – unlike `mnemo ask`/`sprint`/`task`, `mnemo chat` doesn't keep running in the
background when you close the session (reason below).

---

## Step by step

1. Type:
   ```
   mnemo chat
   ```
2. You're prompted with `Du:` (you). Ask your first question and press Enter.
3. Mnemosyneum answers directly in the terminal (with sources), and you're prompted again.
4. Repeat for as many questions as you like.
5. End the chat with an empty input (just press Enter) or Ctrl+D.
6. After ending, `mnemo` shows the job ID under which the whole conversation was saved –
   retrievable with `mnemo report <id>`.

---

## Why `chat` doesn't run in the background

All other `mnemo` commands that start a job (`sprint`, `task`, `ask`, `search`,
`rag index`, `voice`) keep running in the background independently of your session, because
they need no ongoing input from you. A chat is by definition a back-and-forth – it can't
"continue in the background" while nobody answers any more. `mnemo chat` still creates a job
with its own ID so the conversation stays as traceable as any other command
(`mnemo status <id>`, `mnemo report <id>` work the same).

---

## Verification

After ending, `mnemo report <id>` shows the complete conversation (every question and every
answer in the order they were asked).

---

## Common problems

- **The SSH connection drops in the middle of the chat:** the conversation so far is already
  logged in the job (`mnemo logs <id>` shows every question/answer with a timestamp), even if
  the final report might not have been written.
- **A single answer fails:** the chat keeps going – only that one answer is marked as an
  error; you can continue asking.

---

## Undo

A conversation changes nothing in the knowledge base – nothing to undo.

---

## Further reading

- [Asking the knowledge base](frage-stellen.md)
- [Searching knowledge](wissen-durchsuchen.md)
- [Monitoring status](status-ueberwachen.md)
- [Reading reports](reports-lesen.md)
