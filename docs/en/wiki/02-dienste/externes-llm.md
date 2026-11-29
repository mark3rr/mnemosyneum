# Connecting an external LLM (optional)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/externes-llm.md)

By default Mnemosyneum computes **locally** (Ollama). In addition, an
**external, OpenAI-compatible** model can be connected with an API key – e.g. a
stronger model for trickier questions. **Local always stays the default**; the
external model is only used when you switch it on, and on any error (network,
key, provider) everything automatically falls back to local.

---

## What works

- **Generic OpenAI-compatible:** fields for **base URL** (with `/v1`), **model
  name** and **API key**. Covers OpenAI, OpenRouter, Mistral, Groq, Together,
  your own proxies and many more.
- **Two places**, each can be enabled separately:
  - **Knowledge chat & Nemo** (the Ask API) – takes effect **immediately** after
    saving.
  - **Open WebUI** (the chat window) – the external provider appears there as an
    additional model choice; Open WebUI restarts once for that.

---

## Setup

1. Open the dashboard tile **"Externes LLM"** (or `…/externes-llm`).
2. Enter the **Mnemosyneum API key** at the top (as on the other tool pages;
   only administrators may save).
3. Enter the provider's **base URL**, **model** and **API key**, choose where it
   should apply (knowledge/Nemo and/or Open WebUI), switch on **"Aktiv"**.
4. **"Verbindung testen"** (test connection) checks the provider, **"Speichern"**
   (save) applies it.

Done. Keep talking to Nemo – the answers then come from the external model
(otherwise locally as before).

---

## Security (important)

- The **API key is a secret.** It is stored with permissions `0600` in
  `config/mnemo/zugaenge/externes-llm.json` – this folder is completely excluded
  from Git and the installation package.
- The interface shows a stored key **only masked** ("••••" + last 4
  characters); the plain text is never sent back to the browser. If you leave the
  key field empty when saving, the stored key is kept.
- For Open WebUI the key is written to `generated/externes-llm.env` (also
  `0600`, not in the package) and included by Compose.

> Note: with an external provider, your **questions** (and the context passed
> along from the knowledge base) leave your home for the provider. If everything
> should stay local, simply leave the external model off – Mnemosyneum works
> completely with Ollama.

---

## Parts at a glance

| What | Where |
|---|---|
| Settings (secret) | `config/mnemo/zugaenge/externes-llm.json` (0600, not in the package) |
| Template (in the package) | `config/mnemo/externes-llm.example.json` |
| Ask API connection | `scripts/rag/externes_llm.py` (+ `core.py`, with fallback) |
| Interface + endpoints | `scripts/jobs/static/externes_llm_ui.html`, `scripts/jobs/job_api.py` |
| Applying to Open WebUI | `scripts/ki/externes-llm-anwenden.sh` → `generated/externes-llm.env` |

---

## Further reading

- [Ollama](ollama.md) – the local default model
- [Open WebUI](open-webui.md) – the chat window
