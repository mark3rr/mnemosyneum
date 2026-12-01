# Coding assistant (local): Mnemo-Coder

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/coding-assistent.md)

## Goal

Have code explained, written and reviewed – **locally on Mnemosyneum**, without
cloud: in the chat (Open WebUI) and directly in the editor (VS Code), including
autocomplete while typing.

## What's behind it

| Model | Size | Used for |
|---|---|---|
| `qwen2.5-coder:7b` → **Mnemo-Coder** (6 GB graphics card) | ~4.7 GB | chat: explain, write, find bugs |
| `qwen3-coder:30b` → **Mnemo-Coder** (24 GB graphics card) | ~18 GB | the same, much better, context 32,768 tokens |
| `qwen2.5-coder:1.5b` | ~1 GB | autocomplete in the editor (very fast) |

Which model is behind "Mnemo-Coder" is set centrally in
`config/mnemo/ki-modelle.json` (entry `coder`, template:
`ki-modelle.example.json`). After a change:
`scripts/openwebui_seed_config.py --force`. "Mnemo-Coder" is a custom model in Open
WebUI with a fixed instruction: German, clean code with comments, ask instead of
guessing (set up by `scripts/openwebui_seed_config.py`, installer phase `ai`).

For large refactorings the cloud agent (sprint/task) remains the stronger
choice; the local assistant is meant for quick questions, snippets and
autocomplete – offline and private.

## Using it in the chat

1. Dashboard → tile **"Coding-Assistent"** (opens Open WebUI with Mnemo-Coder
   preselected), or choose the model "Mnemo-Coder" at the top of Open WebUI.
2. Ask a question or paste code.

## Using it in VS Code (Continue)

The Ollama API is not open on the home network; it is reachable only via the
proxy **with a key**: `https://<server>/ollama/` (e.g.
`https://mnemo-start.local/ollama/` or `https://<server-ip>:1443/ollama/`).

1. **Get the key** (on the server, root only):
   `sudo grep MNEMO_OLLAMA_KEY /Mnemosyneum/config/mnemo/proxy.env` – best kept
   in Vaultwarden.
2. **Download the Mnemosyneum certificate** to your computer:
   `https://<server-ip>/downloads/root.crt` → save e.g. as
   `~/mnemosyneum-root.crt` (VS Code extensions don't use the system keychain,
   hence the file).
3. Install the **Continue** extension in VS Code.
4. Continue → settings → open `config.yaml` and enter:

```yaml
name: Mnemosyneum
version: 1.0.0
schema: v1
models:
  - name: Mnemo-Coder
    provider: ollama
    model: qwen2.5-coder:7b   # or the model from ki-modelle.json, e.g. qwen3-coder:30b
    apiBase: https://<server>/ollama
    roles: [chat, edit, apply]
    requestOptions:
      headers:
        Authorization: Bearer <YOUR-KEY>
      caBundlePath: /Users/<you>/mnemosyneum-root.crt
  - name: Mnemo-Autocomplete
    provider: ollama
    model: qwen2.5-coder:1.5b
    apiBase: https://<server>/ollama
    roles: [autocomplete]
    requestOptions:
      headers:
        Authorization: Bearer <YOUR-KEY>
      caBundlePath: /Users/<you>/mnemosyneum-root.crt
```

## Verification

- In the chat, "Mnemo-Coder" answers; the dashboard shows the loaded model under
  "KI".
- In VS Code: Continue's chat answers, grey suggestions appear while typing.
- Without a key, `/ollama/` returns "401 Schlüssel fehlt oder ist falsch" (key
  missing or wrong).

## Common problems

- **401:** wrong key or `Bearer ` forgotten.
- **Certificate error in VS Code:** check `caBundlePath` (file from step 2).
- **Slow:** the chat model and Mnemo-Coder share the GPU; switching between them
  unloads the other one (a few seconds).

## Technical background

- Ollama is bound only to `127.0.0.1:11434` (`compose/ki/ollama.yml`); host
  tools and containers reach it as before.
- The proxy checks the key (`MNEMO_OLLAMA_KEY` from `config/mnemo/proxy.env`,
  not in Git; Caddyfile snippet `dashboard`).
