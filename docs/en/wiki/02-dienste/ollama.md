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

**Model choice (ADR-0138):** which chat and coding model runs with which
context window is set centrally in `config/mnemo/ki-modelle.json` (template
`ki-modelle.example.json`). Chat, knowledge answers, Open WebUI, chat import,
alerts and the night shift all read this file.

| Graphics card | Chat | Coding | Context |
|---|---|---|---|
| 6 GB (template) | `qwen3:8b` | `qwen2.5-coder:7b` | 8,192 tokens |
| 24 GB | `qwen3:30b-a3b-instruct-2507-q4_K_M` | `qwen3-coder:30b` | 32,768 tokens |

Measured on a 24 GB card: about 80 tokens per second, model entirely on the
GPU (20 GB), loading takes about 8 seconds. For chat use the **instruct**
variant: plain `qwen3:30b-a3b` ignores "thinking off" and writes a long
thinking block before every answer.

To switch: pull the model (`docker exec ollama ollama pull …`), edit the file,
run `scripts/openwebui_seed_config.py --force`, then
`systemctl restart mnemo-ask-api mnemo-job-api mnemo-alexa-bruecke
mnemosyneum-alarme mnemo-transkript`.

- `bge-m3` (search model for the knowledge database) deliberately runs on the
  **CPU** so it takes no graphics memory from the chat model.
- Flash attention and an 8-bit KV cache are enabled (`compose/ki/ollama.yml`) –
  only that way does the context window fit entirely on the card (ADR-0086).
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

### Model kept loaded permanently

Since 2026-12-25 the chat/voice model stays **permanently in the graphics
card's memory** (`OLLAMA_KEEP_ALIVE=-1`, ADR-0208) and is no longer unloaded
after idle. This way voice answers (terminal, Home Assistant Assist) start
**without a reload pause**. The second graphics card makes this possible: card 0
is dedicated to the chat/voice model, card 1 carries the coder model, speech
recognition and the 3D-from-photos jobs. With only one card, set the value in
`compose/ki/ollama.yml` back to e.g. `30m`.

### Known limitations

The API has no user management of its own; protection comes from the local
binding and the proxy key (see above).

---

## Further reading

- [Open WebUI](open-webui.md) – where you actually use the models
- [n8n](n8n.md) – also uses Ollama automatically, without a chat window
