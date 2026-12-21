# Runbook: mcpo — the MCP tools in the local Open WebUI chat

Abort-safe build plan for Codex. Each step is small and ends with a commit + a
mirror sync, so an interruption at any point leaves a consistent repo and the
next step is obvious. Goal: give the **local** Open WebUI chat the existing safe
MCP tools (`wissen_fragen`, `wissen_suchen`, `web_suchen`, `web_seite_lesen`,
`system_status`) via mcpo (MCP→OpenAPI), **without** sending anything to a cloud
and **without** adding the private tools ruled out in ADR-0191.

Context: the MCP server is `scripts/mcp/mnemo_mcp.py` (stdio, ADR-0186/0188/0190).
mcpo spawns that stdio server and serves it as OpenAPI over HTTP. Decision and
rationale: ADR-0191.

> **Status 21.12.2026: steps 1–3 and 5 are DONE and verified** —
> `compose/ki/mcpo.yml` (digest-pinned), the installer baustein `mcpo`
> (`mnemo bausteine hinzufuegen mcpo`), the `.gitignore` for `mcpo.env`, and the
> wiki section exist; the service was run end-to-end (openapi + real tool calls).
> **Only step 4 is left: the manual Open WebUI admin OpenAPI entry.** The steps
> below are kept as the record and for a from-scratch rebuild.

## Overall steps (Gesamtschritte)

1. Pin an mcpo container image (owner provides / confirms).
2. Add the `mcpo` compose baustein, wired into `ai-network`, no published port.
3. Gate it in the installer (optional baustein) + supply `MNEMO_API_KEY`.
4. Add the OpenAPI tool server in the Open WebUI admin (owner, manual).
5. Docs: wiki DE/EN, ADR addendum, TODO; run the translation check.

Nothing here exposes new data: mcpo serves only the tools the stdio server
already offers.

## Step 1 — pin the image

- Choose an mcpo image (e.g. `ghcr.io/open-webui/mcpo`) and pin it by **digest**,
  with a date tag **≥ 1 week old** — same rule as every other image
  (`compose/ki/searxng.yml`, `werkzeuge.yml`). Needs the owner's OK (new image)
  and network to pull once.
- No repo change yet. This step is only "image chosen + digest noted".

## Step 2 — the compose baustein

Create `compose/ki/mcpo.yml` modeled on `compose/ki/werkzeuge.yml`:

- `container_name: mcpo`, the pinned image from step 1, `restart: unless-stopped`.
- **Network wiring (important):**
  - Join `ai-network` so Open WebUI reaches it as `mcpo:8000` (no published port).
  - mcpo runs `mnemo_mcp.py` **inside** the container, so that server must reach
    the backends. SearXNG is in `ai-network` → `MNEMO_SEARXNG=http://searxng:8080`.
    The Ask API (5060) and Job API (5070) run on the **host**, so add
    `extra_hosts: ["host.docker.internal:host-gateway"]` and set
    `MNEMO_ASK_URL=http://host.docker.internal:5060`,
    `MNEMO_JOB_URL=http://host.docker.internal:5070`.
  - `MNEMO_API_KEY` from an `env_file` (a key in `config/mnemo/api-clients.json`,
    like the Telegram bridge; the file stays 0600, gitignored).
- Mount the repo read-only so the container sees `scripts/mcp/mnemo_mcp.py`
  (e.g. `../../scripts/mcp:/srv/mcp:ro`), and set mcpo's command to run
  `python3 /srv/mcp/mnemo_mcp.py` (stdlib only — no extra deps needed).
- `cap_drop: [ALL]`, a healthcheck on mcpo's `/docs` or `/openapi.json`,
  `logging` caps — copy the shape from `werkzeuge.yml`.
- **Verify:** `docker compose -p ki -f compose/ki/mcpo.yml config` parses; after
  `up -d`, `curl -s http://127.0.0.1:<mapped>/openapi.json` from inside the
  ai-network (or `docker exec openwebui wget -qO- http://mcpo:8000/openapi.json`)
  lists the five tools.
- **Commit** `compose/ki/mcpo.yml`; **sync** the mirror.

## Step 3 — installer gate + key

- In `scripts/install/mnemosyneum-install.sh`, add `mcpo` as an optional baustein
  (same case-statement pattern the Telegram unit uses): bring the container up
  only when its `env_file` with `MNEMO_API_KEY` exists, so it stays inert
  otherwise. Add an `mcpo` entry wherever the bausteine list lives
  (`mnemo bausteine`).
- **Verify:** `bash -n scripts/install/mnemosyneum-install.sh`; a dry run shows
  "übersprungen" without the key file.
- **Commit** + **sync**.

## Step 4 — Open WebUI admin (manual, owner)

- In Open WebUI → Admin → Settings → Tools (OpenAPI servers), add
  `http://mcpo:8000` (inside the ai-network). This is a UI action, not a file —
  document it; there is no seed file for it here. Enable the tools for the owner.
- **Verify:** in the chat, the five tools appear and `web_suchen` returns hits.
- No repo change; note completion in the handoff.

## Step 5 — docs

- Extend `docs/wiki/04-betrieb/mcp-server.md` (+ `docs/en/…`) with a "Local chat
  via mcpo" section describing steps 2–4. Keep the DE/EN pair in sync.
- Add a short ADR addendum (or a new ADR) recording the image digest and the
  host-gateway wiring. Tick the MCP v2 item in `docs/TODO.md`.
- **Verify:** `python3 scripts/check-uebersetzungen.py` is all-current.
- **Commit** + **sync**; update `developer-kit/CONTEXT.md`.

## Do NOT

- Do not add reminders/location-map/knowledge-map tools to the MCP server
  (ADR-0191: private/admin-only; mcpo would carry them into the chat's model).
- Do not publish an mcpo port to the host/LAN — ai-network only.
- Do not commit the `env_file` with the key.
