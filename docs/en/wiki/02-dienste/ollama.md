# Ollama

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/ollama.md)

The program that runs the AI language models on the server.

---

## Goal

After this article you know what Ollama does, can see which models are
installed and know how to check whether the GPU is actually used.

---

## Requirements

Access to the server itself to enter commands.

---

## Step by step

1. **Ollama in one sentence:** Ollama downloads AI language models (pre-trained
   "brains" for text) and provides them to other programs (mainly
   [Open WebUI](open-webui.md) and [n8n](n8n.md)). You normally don't use Ollama
   directly, but through Open WebUI.
2. **List installed models:**
   ```
   docker exec ollama ollama list
   ```
   Shows name, size and last use of each installed model.
3. **Install a new model** (e.g. `qwen3:8b`):
   ```
   docker exec ollama ollama pull qwen3:8b
   ```
4. **Check whether the GPU is actually used** (not just detected): while a
   request is running (e.g. you asked something in the chat), run
   ```
   nvidia-smi
   ```
   on the server – during an Ollama request, `ollama` shows up in the process
   list with memory usage. `docker exec ollama ollama ps` shows "100% GPU" when
   the model runs entirely on the graphics card.

---

## Verification

`docker exec ollama ollama list` shows at least one model, and that model can
be selected and actually queried in Open WebUI.

---

## Common problems

- **Answers are very slow:** if `nvidia-smi` shows no Ollama activity during a
  request, the computation runs on the CPU instead of the GPU – noticeably
  slower. This has happened before (driver problem after an update).
- **"model not found":** the model hasn't been downloaded yet – run step 3.
- **Download aborts or is very slow:** models are several gigabytes – this takes
  time on a slow connection. Just start it again; `ollama pull` resumes instead
  of starting over.
- **Graphics memory (VRAM) looks full although nothing happens:** normal. After a
  request Ollama keeps the model in graphics memory for a few minutes so the next
  answer comes immediately.

---

## Undo

Remove a model (frees disk space):
```
docker exec ollama ollama rm <model-name>
```
This affects only that model – other models and all chats in Open WebUI stay
untouched.

---

## Service reference

### Purpose

Local language model server – runs all AI models directly on the server
hardware, no cloud connection needed.

### Architecture

A container with access to the NVIDIA GPU; models are stored as binary data outside
Git.

**Reference setup (November 2026):**
- Installed models: `qwen3:8b` (chat, on the GPU, context 8192 tokens),
  `bge-m3` (search model for the knowledge database, deliberately runs on the
  **CPU** so it doesn't compete with qwen for 6 GB of video memory), `llama3`
  (installed, not default).
- Flash attention and an 8-bit KV cache are enabled (`compose/ki/ollama.yml`) –
  only that way does qwen3 with 8192 tokens fit entirely on a 6 GB card.
- Version 0.17.7 is deliberately pinned: newer Ollama versions need NVIDIA driver
  550+ and otherwise run only on the CPU. Check: `docker exec ollama ollama ps`
  → "100% GPU".

### Fact sheet

| Field | Value |
|---|---|
| URL | no web UI of its own – used via [Open WebUI](open-webui.md) |
| Ports | `127.0.0.1:11434` (only on the server itself; editors via the proxy, see below) |
| Compose file | `compose/ki/ollama.yml` |
| Container name | `ollama` |
| Image | `ollama/ollama` (digest-pinned) |
| Network | `ai-network` |
| Data directory | `services/ki/ollama` (model files) |

### Backup and restore

Models are large, reproducible binary data (`ollama pull`) – not backed up;
simply download again when needed.

### Users, passwords, API keys

The Ollama API itself has no login; that's why it is reachable only on
`127.0.0.1`. Editors on your home network (e.g. Continue in VS Code) use
`https://<server>/ollama/` via the proxy **with a key** (`MNEMO_OLLAMA_KEY` in
`config/mnemo/proxy.env`, see [Coding assistant](coding-assistent.md)).

### Reverse proxy and TLS

The port is open only locally (`127.0.0.1:11434`); containers reach Ollama via
the `ai-network`. From other devices only via the proxy path `/ollama/` with a
key (HTTPS).

### Dependencies

Host GPU for accelerated inference (also works without one, then slower on the
CPU).

### Health check

Docker health check active (`ollama list`).

### Update process

```bash
docker compose -p ki -f compose/ki/ollama.yml pull ollama
docker compose -p ki -f compose/ki/ollama.yml up -d ollama
```

### Maintenance

Remove models you no longer need now and then (see "Undo") – model files are
several GB each.

### Known limitations

The API has no user management of its own; protection comes from the local
binding and the proxy key (see above).

---

## Further reading

- [Open WebUI](open-webui.md) – where you actually use the models
- [n8n](n8n.md) – also uses Ollama automatically, without a chat window
