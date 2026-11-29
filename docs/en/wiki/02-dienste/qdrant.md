# Qdrant

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/qdrant.md)

The database in which processed knowledge is stored in a searchable way.

---

## Goal

After this article you know what Qdrant does, which "collections" exist and how
to roughly check whether Qdrant is running.

---

## Requirements

None for the basic check; server access for deeper insight.

---

## Step by step

1. **Qdrant in one sentence:** Qdrant stores the "meaning" of knowledge texts so
   that a search by *meaning* is possible, not just by exact words. You never
   use Qdrant directly – it works only in the background for
   [Open WebUI](open-webui.md) and [n8n](n8n.md).
2. **The nine collections**, separated by topic so that, for example, a question
   about bicycles isn't mixed with results about home automation:
   `tech`, `health`, `recipes`, `outdoor`, `bikepacking`, `cycling`, `it`,
   `homeautomation`, `general`. Every knowledge object lands in exactly one of
   them, depending on its topic (see
   [Adding topics](../03-wissenssystem/themen-hinzufuegen.md)).
3. **Check whether Qdrant is running:**
   ```
   curl -s localhost:6333/
   ```
   returns a short technical answer (no error) if Qdrant works.

---

## Verification

The `curl` command from step 3 returns an answer instead of an error or a
connection failure.

---

## Common problems

- **`curl` returns nothing:** Qdrant isn't running – check `docker ps`.
- **A chat search doesn't find a knowledge object that should exist:** either it
  hasn't been sorted into Qdrant yet (the regular way is the knowledge pipeline,
  see [Knowledge objects](../03-wissenssystem/wissensobjekte.md)), or its topic
  leads to a different collection than expected.
- **The chat suddenly finds nothing at all:** an earlier structural bug could
  make Qdrant lose its whole collection list on every restart of the AI stack.
  It is fixed, but if this happens again (e.g. after a future change to
  `compose/ki/ollama.yml`), the quickest test is
  `curl -s localhost:6333/collections` – if it returns an empty list
  (`"collections":[]`) instead of the nine expected collections, the knowledge
  base really is empty and must be re-indexed.

---

## Undo

Qdrant isn't edited by hand – its content is created automatically from the
knowledge objects (see [Knowledge objects](../03-wissenssystem/wissensobjekte.md))
and can be rebuilt completely from them. So there's no direct undo here –
corrections happen at the source (knowledge source or knowledge object).

---

## Service reference

### Purpose

Vector database for semantic search across the knowledge base (RAG) – the actual
"memory" behind Open WebUI's answers.

### Architecture

One container with its own storage engine (no SQL).

### Fact sheet

| Field | Value |
|---|---|
| URL | no web UI in everyday use – REST API |
| Ports | `127.0.0.1:6333` (only on the server itself) |
| Compose file | `compose/ki/ollama.yml` (shared) |
| Container name | `qdrant` |
| Image | `qdrant/qdrant` (digest-pinned) |
| Network | `ai-network` |
| Data directory | `services/ki/qdrant/storage` |

### Backup and restore

The content can be rebuilt completely from the knowledge objects (`docs/`,
`knowledge/`) – no separate backup needed.

### Users, passwords, API keys

No accounts, no login, no API key – protected by being reachable only on
`127.0.0.1` (see below).

### Reverse proxy and TLS

**Not** behind the proxy and not reachable on the home network: port 6333 listens
only on 127.0.0.1 (earlier versions listened on `0.0.0.0` without a key – found
during an installer test run). The RAG scripts on the server use
`localhost:6333`, containers the `ai-network`.

### Dependencies

Used by Open WebUI and the RAG scripts (`scripts/rag/`), not the other way round.

### Health check

Docker health check active.

### Update process

```bash
docker compose -p ki -f compose/ki/ollama.yml pull qdrant
docker compose -p ki -f compose/ki/ollama.yml up -d qdrant
```

### Troubleshooting

For empty/incomplete search results: check whether the knowledge source was
processed at all, see
[Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md).

### Known limitations

No login of its own; protection comes only from the local binding to
`127.0.0.1` (see above).

---

## Further reading

- [Knowledge objects](../03-wissenssystem/wissensobjekte.md) – what ends up in Qdrant
- [Adding topics](../03-wissenssystem/themen-hinzufuegen.md) – how the collection is chosen
