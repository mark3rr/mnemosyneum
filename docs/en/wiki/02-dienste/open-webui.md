# Open WebUI

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/open-webui.md)

The chat interface you use to talk to the local AI.

---

## Goal

After this article you can open Open WebUI, choose a model and ask a question –
and you know that every answer is automatically matched against the Mnemosyneum
knowledge base.

---

## Requirements

The server runs and is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Step by step

1. Open in a browser: `https://<server-ip>/` or `https://mnemo-chat.local/`
   (**with** `https://`, without a port – all browser access runs via this
   secured address; it is also required for the microphone, see
   [Voice in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)). If the
   browser warns about the certificate, install the Mnemosyneum root
   certificate once (see [TLS/certificates](../04-betrieb/tls-zertifikate.md)).
2. On the very first visit: create an account (name, email of your choice,
   password). This account exists only locally on this server, not with an
   external company.
3. `qwen3:8b` is preselected at the top of the chat window (which other models
   are available depends on what is installed, see [Ollama](ollama.md)).
4. Type your question into the field at the bottom and send it, or click one of
   the suggested example prompts on the empty chat screen.

**Answers are in German by default**, even without a matching hit in the
knowledge base – if you write in English (or another language), Mnemosyneum
answers in that language; automatic language detection stays active, German is
just the default.

**Automatic connection to the knowledge base.** Every chat question is matched
against the Mnemosyneum knowledge base before it goes to the language model –
you don't need to insert or enable anything. If something fits, the answer
names the source(s) at the end (title and file path of the knowledge object). If
nothing fits, the answer says so honestly instead of guessing. This is done by a
"filter function" (Workspace → Functions → "Mnemosyneum Retrieval (RAG)"),
where you can also set how many hits are included at most.

**How it works:** for every hit the model gets the summary of the knowledge
object plus the matching excerpts, compact and in a fixed size, with a context
window of 8192 tokens. Search uses the multilingual model `bge-m3`, so imported
ChatGPT chats also reliably make it into the answers. **Tip:** write terms
separately ("Trans Balkan Race" instead of "transbalkanrace"). Voice input
(microphone) uses Whisper "small", read-aloud the voice Lena (OmniVoice on the
GPU), with Piper as fallback.

**Weather, date, time (since 2026-12-02):** the chat always knows the current
date and time. For weather questions it fetches real values from Open-Meteo, no
key or account needed: for the place named ("in Hamburg") or, without a place,
for the home location from Home Assistant. Only the place name or coordinates
are sent. For other live data such as news or prices it has no access and says
so instead of making up values. The same applies to every other path to the
knowledge (Assist in Home Assistant, Alexa, `mnemo ask`): the logic lives in the
shared core `scripts/rag/core.py`.

### Generating images and SVG

**Images:** just ask in the chat, e.g. "Draw a red fox in the snow" (German is
fine). With the chat model **Generate an image** is already switched on in
every new chat (under **Integrations**, slider icon next to the "+"); the model
recognises by itself when a picture is wanted and otherwise answers normally
(ADR-0151). With other models switch it on there by hand. If the switch is
missing, reload the page once – Open WebUI only reads the setting when the page
loads.

The image is made locally with **Qwen-Image** in ComfyUI, about 45–50 seconds at
1328×1328 (default since 2026-12-06: coherent scenes, usually gets short text
right). Faster but with more detail errors is **FLUX.1 schnell** (15–30
seconds): admin settings → Images → model `flux-schnell`. During the image the
chat model is taken out of GPU memory and loaded again afterwards. Everything
is set up with `sudo scripts/bilder-einrichten.sh` (models ~49 GB on the system
disk under `/var/lib/mnemo-comfyui/models`; Qwen-Image only on GPUs from 22 GB,
otherwise FLUX; container `comfyui`, bridge `mnemo-bild-bridge.service`,
ADR-0143, ADR-0150).

**Editing photos:** add a photo to the chat (paper clip or "+") and say what
it should become, e.g. "Make it a 90s-style picture" or "Put us on a beach".
The model uses the tool **edit image** for this. The local model
**Qwen-Image-Edit** keeps people, layout and everything you don't mention and
changes only the part asked for (a bit over a minute). An upscaler
(Real-ESRGAN) then sharpens the result to about 2000 pixels per side. Refining works in the same
chat, e.g. "The face should look more like the original": the model then edits
the last result and uses the original photo as the reference for the face. The uploaded photo is in
the image generator's input folder only during the edit and is deleted
afterwards; in the chat itself it stays stored like any conversation
(ADR-0167).

**SVG (logos, illustrations):** just ask in the chat, e.g. "Create a logo
as SVG for a bike shop, lettering 'Velo'". The tool **SVG-Grafik** lets the
image model draw a flat graphic and traces it into clean vector shapes
(usually 10-200 shapes, about 1-2 minutes). The graphic appears right below
the answer, with the links **SVG herunterladen** (download SVG) and
**In der Kachel feinjustieren** (fine-tune in the tile): there you set colours
and detail with sliders and also download the PNG ([Logo & SVG](logo-svg.md)).
Fewer details: "with 6 colours"; more:
"with 24 colours". The tool is already selected for the chat model and
Mnemo-Coder (input line → tools). Simple icons, shapes and diagrams are still
written as SVG code by the model (ADR-0152, ADR-0153).

---

## Verification

You ask a question in the chat and get an answer within a few seconds up to
about a minute (depending on question and model).

---

## Common problems

- **No "Generate an image" switch or no image ("Unauthorized"):** reload the page first. If that doesn't help: image generation is switched
  off in Open WebUI or the address is still the stock `api.openai.com` instead
  of the local bridge – the request would then go to OpenAI. Fix:
  `python3 scripts/openwebui_seed_config.py`, then `docker restart openwebui`.
  Check: admin settings → Images → address `http://host.docker.internal:5051/v1`,
  model `qwen-image`. Check bridge and ComfyUI: `systemctl status
  mnemo-bild-bridge`, `docker ps | grep comfyui`.
- **Answer takes very long or never arrives:** large models need computing
  power; if several requests run at once they queue up. If it hangs
  permanently: reload the page, if necessary `docker restart openwebui`.
- **Forgot your password:** there is no "forgot password" email (no external
  mail delivery, deliberately local). Creating a new account is the easiest way;
  the old one stays but doesn't get in the way.
- **The AI makes things up:** every question is matched against the knowledge
  base (see above) – an answer that names sources is based on real, stored
  knowledge. If an answer has no sources at the end, it came from the model's
  general knowledge – double-check when in doubt. See also
  [Knowledge objects](../03-wissenssystem/wissensobjekte.md).
- **The chat suddenly does not know your knowledge base, never names sources:** the Mnemosyneum filter is off.
  Open WebUI switches it off by itself when it cannot be loaded. Run `scripts/openwebui_seed_config.py` on the
  server, which switches it on again. A [notification](mitteilungen.md) ("Wartung", maintenance) tells you as well.
- **The answer says it found nothing in the knowledge base:** not an error –
  the knowledge base doesn't contain anything matching (yet). Add a new
  knowledge source if needed (see
  [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md)).

---

## Undo

An account can be deleted in the Open WebUI settings (profile icon top right →
Account). A chat can be deleted in the history on the left.

---

## Service reference

### Purpose

Browser-based chat interface for the local AI models (Ollama) and the project's
own knowledge base (RAG via Qdrant).

### Architecture

One container; talks to Ollama via the internal `ai-network` and reads `docs/`
read-only for the knowledge search.

### Fact sheet

| Field | Value |
|---|---|
| URL | `https://mnemo-chat.local/` or `https://<server-ip>/` (port 443) |
| Ports | `:443` (external, via the proxy), internally `8080` (only `127.0.0.1:3000`) |
| Compose file | `compose/ki/ollama.yml` (shared with Ollama/Qdrant/n8n) |
| Container name | `openwebui` |
| Image | `ghcr.io/open-webui/open-webui` (digest-pinned) |
| Network | `ai-network` |
| Data directory | `services/ki/openwebui/data` |
| Mounts | `docs/` (read-only, knowledge base), `scripts/rag/core.py` (read-only) |

### Backup and restore

`services/ki/openwebui/data` contains accounts/chat history – see
[Backups](../04-betrieb/backups.md) for exactly what is covered.

### Users and passwords

Your own account, created via the web UI (profile icon → Account); can also be
kept in [Vaultwarden](vaultwarden.md).

### API keys

No external API key needed – Ollama runs locally. Optionally an external model
can be added, see [External LLM](externes-llm.md).

### Reverse proxy and TLS

The Mnemosyneum proxy terminates TLS on `:443` – required so Safari allows
microphone access (only in a "secure context"). See
[TLS/certificates](../04-betrieb/tls-zertifikate.md).

### Dependencies

[Ollama](ollama.md) (language models), [Qdrant](qdrant.md) (knowledge
search/RAG), the proxy for external reachability.

### Health check

No Docker health check of its own – check reachability via the proxy/a browser
test.

### Update process

```bash
docker compose -p ki -f compose/ki/ollama.yml pull openwebui
docker compose -p ki -f compose/ki/ollama.yml up -d openwebui
```

### Known limitations

No Docker health check (see above).

---

## Further reading

- [Ollama](ollama.md) – which models are available
- [Qdrant](qdrant.md) – the knowledge database behind it
- [Knowledge objects](../03-wissenssystem/wissensobjekte.md) – how real, checked
  knowledge gets into the system
- [Asking the knowledge base](../06-mnemo/frage-stellen.md) – the same knowledge
  base via the terminal instead of the browser
- [Voice in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md) – ask by
  microphone instead of typing
