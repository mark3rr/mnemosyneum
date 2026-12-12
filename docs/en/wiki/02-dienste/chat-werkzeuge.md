# Tools in the chat

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/chat-werkzeuge.md)

What Open WebUI can do beyond answering: find and open your own files, read
calendars and lists, search the web, run code, file uploaded documents and pick
the right coding model.

---

## Goal

After this article you use your files, appointments and lists in the chat, search
the web and run code – and you know where the limits are.

---

## Prerequisites

- Open WebUI is set up (see [Open WebUI](open-webui.md)) and you are logged in.
- The installation sets up the **"Mnemosyneum Dateien"** tool by itself and
  attaches it to the default chat model. If the model does not use it on its own,
  switch it on under the tool symbol in the chat.

---

## Step by step

### Find and open files

1. Ask: "Show me my electricity bill."
2. The tool searches **Private, Public, Archive**, the project and (read-only)
   `/etc`. Several words may appear in any order in the folder or file name.
3. The document appears as an **object** under the answer. A tap shows the text,
   the link opens the **original** (valid for 15 minutes).

### Change, delete, file – only with confirmation

- The model **proposes** what will happen and gives a number. Only when you agree
  does it carry the proposal out. A proposal expires after 10 minutes.
- **File uploaded documents:** attach the file in the chat and say where it goes,
  e.g. "File this under Private/Dokumente/Rechnungen." The target folder is
  created if needed; the file is copied.

### Calendars and lists

- "What is in the family calendar this week?" – reads the calendars from Home
  Assistant (read-only).
- Reminder and shopping lists: see [Shared reminders](erinnerungen.md).

### Web search

- Switch on the **globe symbol** in the chat and ask. The search runs through your
  own search engine (SearXNG) – no account with a provider.

### Run code

- Code runs in its own container on the server, with internet and many Python
  libraries (pandas, scipy, matplotlib …).
- Example: attach a table and say "analyse this and draw a chart".

### Pick the coding model automatically

- Choose the model **"coder-auto"**. Simple tasks go to the fast model, hard ones
  (architecture, refactoring, many files) to the large one.
- `[schnell]` or `[gründlich]` in the text forces the choice.

---

## Limits and security

- **Blocked** – for you as well: credentials, private keys and password files.
  They would otherwise end up in the chat history.
- **Code container:** sees your folders **read-only** and writes only to its own
  work folder. It has no special privileges and no access to the server itself, so
  code cannot change your files past the confirmation step.
- **Only your account:** the tool runs under your Open WebUI login.

---

## More

- [Messages](nachrichten.md) · [Shared reminders](erinnerungen.md)
- Technical: ADR-0173 (files, coding router), ADR-0174 (web search, code execution)
