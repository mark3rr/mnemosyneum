# Asking the knowledge base

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/frage-stellen.md)

How to ask a question with `mnemo ask` that Mnemosyneum answers from its own knowledge base –
not from the language model's general knowledge.

---

## Goal

After this article you can use `mnemo ask` to ask a question and get an answer with sources
from the knowledge objects actually present in Mnemosyneum.

---

## Requirements

Access to the server via SSH or Termius. There must already be knowledge in the knowledge
base (see [Knowledge objects](../03-wissenssystem/wissensobjekte.md)) – `mnemo ask` doesn't
make up an answer if nothing matching is found (see "Common problems").

---

## Step by step

1. Type your question directly after the command, e.g.:
   ```
   mnemo ask "What is Mnemosyneum?"
   ```
2. As with `mnemo sprint`/`task`, `mnemo` starts a job in the background and immediately
   shows its job ID.
3. After a short time (typically a few seconds) the job is finished. Check with
   `mnemo status <id>` whether the status is `FINISHED`.
4. Read the answer with:
   ```
   mnemo report <id>
   ```
   The answer ends with a list of the sources (title and file path) it was put together
   from.

> **Private content:** knowledge objects with the tag `privat` or from a private topic (e.g.
> health) stay hidden here. As the owner you get them with `--privat`, e.g.
> `mnemo ask --privat "…"` (see
> [Knowledge objects](../03-wissenssystem/wissensobjekte.md#private-knowledge-objects)).

---

## Verification

The answer in `mnemo report <id>` answers your question and lists at least one real knowledge
object under "Quellen" (sources) – not just general, unsupported text.

---

## Common problems

- **The answer says something like "I found nothing about this in the knowledge base":** not
  an error – the knowledge base really doesn't contain anything matching (yet); Mnemosyneum
  deliberately doesn't guess. Add a new knowledge source if needed (see
  [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md)).
- **The question contains quotes or special characters and the input gets cut off:** put the
  whole question in double quotes, as in the example above.
- **`mnemo report <id>` shows no report yet:** the job is still running – wait a moment and
  check `mnemo status <id>` again.

---

## Undo

A question changes nothing in the knowledge base – nothing to undo. A running `ask` job can
be cancelled with `mnemo cancel <id>` like any other job.

---

## Further reading

- [Searching knowledge](wissen-durchsuchen.md)
- [Having a chat](chat-fuehren.md)
- [Monitoring status](status-ueberwachen.md)
- [Reading reports](reports-lesen.md)
- [Knowledge objects](../03-wissenssystem/wissensobjekte.md)
