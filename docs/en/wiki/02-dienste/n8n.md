# n8n

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/n8n.md)

The automation program that processes new knowledge in the background.

---

## Goal

After this article you know what n8n does, can open its interface and see how to
trigger processing manually.

---

## Requirements

The server is reachable (see [First steps](../00-einstieg/erste-schritte.md)).

---

## Step by step

1. **n8n in one sentence:** n8n runs automated flows ("workflows") – in
   Mnemosyneum mainly: discover new knowledge sources, process them with the AI
   and store them as checked knowledge objects (see
   [Curators](../03-wissenssystem/curatoren.md)). You normally don't need to
   operate n8n directly – it runs in the background.
2. Open in a browser: `https://<server-ip>:3443/` (or `https://mnemo-n8n.local/`).
3. After logging in you see a list of workflows, including
   `Knowledge-Pipeline-Controller` – the central flow that decides which
   knowledge source is processed next (see
   [Curators](../03-wissenssystem/curatoren.md)).
4. **Trigger processing manually** (normally not needed, but useful e.g. to test
   immediately whether a newly added source is detected): open the workflow
   `Knowledge-Pipeline-Controller` and click "Execute Workflow" at the top right.
   **One run processes at most 20 sources** – for everything pending, run
   `scripts/knowledge-pipeline-run.sh` on the server instead (works batch by
   batch and updates the search after each). A chat or document for which the AI
   model returns no valid result is skipped and retried on the next run.
5. **Follow a run:** "Executions" in the left menu lists every run with time and
   success/error; click an entry to see every single processing step.

---

## Verification

The n8n interface opens, and a manually started run of
`Knowledge-Pipeline-Controller` appears as a new entry under "Executions" with
status "Success".

---

## Common problems

- **A workflow run fails ("Error"):** click the failed entry under "Executions" –
  the step marked red shows the exact error. Most common cause: a newly added
  knowledge source or topic has a typo or a missing required field, see
  [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md),
  "Common problems".
- **A workflow can't be started manually and reports "Workflow is not active":**
  the workflow is saved but not "published". That's a technical step best left
  to a developer.

---

## Undo

A manual run can't be "undone" – it's finished before you see it. If a run
created a wrong knowledge object, see
[Knowledge objects](../03-wissenssystem/wissensobjekte.md), "Undo".

---

## Service reference

### Purpose

Background automation engine – turns new knowledge sources into knowledge
objects automatically (curator workflows).

### Architecture

One container with its own SQLite database; reads `docs/`/`knowledge/` and
writes to `generated/`.

### Fact sheet

| Field | Value |
|---|---|
| URL | `https://mnemo-n8n.local/` or `https://<server-ip>:3443/` (TLS) – there is no plain-text address `http://<server-ip>:5678/` any more |
| Ports | `127.0.0.1:5678` (only on the server itself) and via the proxy at `mnemo-n8n.local:443` / `:3443` (TLS) |
| Compose file | `compose/ki/ollama.yml` (shared) |
| Container name | `n8n` |
| Image | `n8nio/n8n` (digest-pinned) |
| Network | `ai-network` |
| Data directory | `services/ki/n8n/data` |
| Mounts | `docs/` (read-only), `knowledge/` (read-write), `generated/` (read-write) |

### Backup and restore

`services/ki/n8n/data` (workflows, credentials for n8n's own integrations) – see
[Backups](../04-betrieb/backups.md) for exactly what is covered.

### Users and passwords

Your own n8n account, created via the web UI; can also be kept in
[Vaultwarden](vaultwarden.md).

### API keys

Credentials stored inside n8n (e.g. for external integrations) – never put the
values themselves in documentation.

### Reverse proxy and TLS

Behind the Mnemosyneum proxy (`mnemo-n8n.local`, TLS). The old direct path on
`0.0.0.0:5678` without TLS is closed: port 5678 listens only on 127.0.0.1. None of
the bundled flows use webhooks; if you call your own webhooks from outside, use
the TLS address via the proxy.

### Dependencies

[Ollama](ollama.md) for AI-assisted workflow steps.

### Health check

Docker health check active (`/healthz`).

### Update process

```bash
docker compose -p ki -f compose/ki/ollama.yml pull n8n
docker compose -p ki -f compose/ki/ollama.yml up -d n8n
```

### Maintenance

Workflows must be "published" to run automatically (see above) – a developer
task.

### Troubleshooting

Known issue: `Knowledge-Pipeline-Controller` reports an activation error at
start (no active trigger); it doesn't affect manual or script-driven runs.

### Known limitations

The `Knowledge-Pipeline-Controller` trigger warning (see above).

---

## Further reading

- [Curators](../03-wissenssystem/curatoren.md) – what n8n automates here
- [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md)
