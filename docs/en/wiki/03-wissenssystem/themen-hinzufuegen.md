# Adding topics

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/03-wissenssystem/themen-hinzufuegen.md)

How to create a new topic to classify knowledge by content.

---

## Goal

After this article you can create a new topic and know what it's for.

---

## Requirements

Access to the server to create files.

---

## Step by step

1. **A topic in one sentence:** every knowledge source and every knowledge object
   belongs to at least one topic – the topic determines, among other things, which
   database collection it lands in (see [Qdrant](../02-dienste/qdrant.md)) and
   which AI model is used for processing. Topics can be hierarchical (a topic can
   have a parent topic, e.g. `architecture` belongs to `technology`).
2. **Create a new file** under `knowledge/topics/<your-id>.json`, e.g.
   `knowledge/topics/haushalt.json`. Use an existing entry as a template, e.g.
   `knowledge/topics/architecture.json`:
   ```json
   {
     "id": "haushalt",
     "name": "Haushalt",
     "description": "Household appliances and instructions.",
     "category": "Domain",
     "parent_topic": null,
     "child_topics": [],
     "active": true,
     "tags": ["haushalt"],
     "priority": "low",
     "version": 1,
     "created": "2026-07-15T00:00:00.000Z",
     "modified": "2026-07-15T00:00:00.000Z",
     "owner": "<your name>",
     "default_sammlung": "general",
     "default_embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
     "default_prompt": null,
     "default_llm_model": null
   }
   ```
   Important: `default_sammlung` must be one of the nine fixed values (see
   [Qdrant](../02-dienste/qdrant.md)) – `general` is the right choice if no other
   value fits better. Don't fill in `child_topics` yourself – a check tool does
   that automatically (step 3). `parent_topic` is `null` if the new topic has no
   parent, otherwise the parent's id.
3. **Check the topic structure for consistency:**
   ```
   python3 scripts/topic-relations.py
   ```
   The tool recalculates `child_topics`, among other things, and reports e.g. a
   `parent_topic` pointing to a non-existent topic.
4. **Make sure the file belongs to the right user:**
   ```
   chown -R 1000:1000 knowledge/topics/haushalt.json
   ```

To mark a whole topic as private, add the tag `privat` to its `tags` (see
[Knowledge objects](wissensobjekte.md), "Private knowledge objects").

---

## Verification

`python3 scripts/topic-relations.py` runs without errors and shows the new topic
in its report.

---

## Common problems

- **"references unknown topic":** a `parent_topic` points to an id that doesn't
  exist – check for typos.
- **"sammlung not in allowed set":** `default_sammlung` contains a value that
  isn't one of the nine fixed collections – enter exactly one of them.
- **A new knowledge object lands in the wrong collection:** the assigned topic
  has a wrong `default_sammlung` – fix it there, not in the knowledge object.

---

## Undo

Temporarily deactivate a topic: set `active` to `false` – sources referencing it
then fail during processing (with a clear error message) instead of silently
continuing. To remove a topic completely: first check whether a knowledge source
still references it (`python3 scripts/topic-relations.py` shows that), then
delete the file under `knowledge/topics/`.

---

## Further reading

- [Adding knowledge sources](wissensquellen-hinzufuegen.md) – where a topic is
  referenced
- [Qdrant](../02-dienste/qdrant.md) – what a "collection" is
