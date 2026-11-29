# Searching the knowledge base

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/wissen-durchsuchen.md)

How to search the knowledge base for matching passages with `mnemo search`, without
Mnemosyneum writing an answer from them.

---

## Goal

After this article you know when `mnemo search` instead of [`mnemo ask`](frage-stellen.md) is
the right choice, and you can read and interpret the hits.

---

## Requirements

Access to the server via SSH or Termius.

---

## Step by step

1. Type your search term or question:
   ```
   mnemo search "Which containers are running?"
   ```
2. As with every `mnemo` command that starts a job, you immediately get a job ID.
3. As soon as `mnemo status <id>` shows `FINISHED`, read the hits with `mnemo report <id>`.
4. Each hit shows a similarity score (the closer to 1, the better the match), the title and
   file path of the knowledge object it comes from, and an excerpt of the actual text.

> **Private content:** knowledge objects with the tag `privat` or from a private topic (e.g.
> health) stay hidden here. As the owner you get them with `--privat`, e.g.
> `mnemo search --privat "…"` (see
> [Knowledge objects](../03-wissenssystem/wissensobjekte.md#private-knowledge-objects)).

---

## Verification

You see a numbered list of hits with score, title, source and excerpt – or, if nothing
matching exists, the note "Keine relevanten Treffer in der Wissensbasis gefunden." (no
relevant hits found).

---

## Common problems

- **Mixing up `mnemo search` and `mnemo ask`:** `search` shows you the raw matches to read
  yourself, `ask` additionally has an answer written from them. Use `search` if you want to
  see which knowledge objects exist on a topic; use `ask` if you want an answer right away.
- **No hits although you're sure the topic is in there somewhere:** check that the matching
  knowledge source was registered and curated at all (see
  [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md)) and whether
  `mnemo rag index` has run since.

---

## Undo

A search changes nothing in the knowledge base – nothing to undo.

---

## Further reading

- [Asking the knowledge base](frage-stellen.md)
- [Having a chat](chat-fuehren.md)
- [Knowledge objects](../03-wissenssystem/wissensobjekte.md)
- [Monitoring status](status-ueberwachen.md)
