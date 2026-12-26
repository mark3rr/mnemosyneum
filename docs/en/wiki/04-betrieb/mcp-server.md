# MCP server: Mnemosyneum as a tool for AI clients

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/mcp-server.md)

The MCP server exposes Mnemosyneum's capabilities over the **Model Context
Protocol**. MCP-capable clients (the local chat via mcpo, Claude Desktop, Claude
Code, the Mac) use **one shared interface** instead of a separate integration per
capability.

## Tools

- **wissen_fragen** – ask the knowledge base a question and get the answer with
  its sources.
- **wissen_suchen** – list matching sources for a query (without an answer).
- **web_suchen** – search the web live via the own search engine (SearXNG) and
  return title, address and a snippet. No external account, nothing is stored;
  for current/external questions outside the knowledge base.
- **web_seite_lesen** – fetch a public web page and return its readable text
  (without JavaScript). With SSRF protection: private/local addresses are
  blocked. For reading up on a hit from `web_suchen`.
- **web_seite_rendern** – render a public page **with JavaScript** in a real
  browser (on the server) and return the visible text; for pages that
  `web_seite_lesen` leaves empty. Also SSRF-protected (every request the page
  makes to a private/local address is aborted).
- **system_status** – live server state: CPU, RAM, GPUs, containers.

These tools change nothing. Two more only queue a **proposal** that you confirm in
the iPhone app (ADR-0213, see [Shared tools](../02-dienste/werkzeuge.md)):

- **notiz_anlegen** – a note in Apple Notes, only in the folders "Mnemo" and "Rezepte".
- **nachricht_senden** – an iMessage via the Mac.

## Connecting

The server speaks **stdio**: the client launches the process and talks over
standard in/out. Start:

```
python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py
```

The client sets two environment variables:

- `MNEMO_API_KEY` – a key from `config/mnemo/api-clients.json` (for the knowledge
  tools). Without it only `web_suchen` and `system_status` return data.
- optionally `MNEMO_ASK_URL` / `MNEMO_JOB_URL` / `MNEMO_SEARXNG` if the Ask
  service, Job API or the search engine do not run locally on `127.0.0.1:5060`,
  `:5070` and `:8888`.

**Local (same server, e.g. Open WebUI via mcpo or Claude Code):** register the
command above, with `MNEMO_API_KEY` set, as an MCP server.

**From the Mac/Claude Desktop:** start the server over SSH, since it must reach
the server's local services, e.g. as the command
`ssh mnemosyneum "MNEMO_API_KEY=… python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py"`.

## Local chat via mcpo (ADR-0191)

So the **local** Open WebUI chat can use the same tools (data stays on the server,
no cloud), the stdio server runs behind **mcpo** (MCP→OpenAPI):

1. **Start the building block:** `mnemo bausteine hinzufuegen mcpo` creates a
   dedicated `mcpo` key in `api-clients.json`, writes `compose/ki/mcpo.env`
   (secret, 0600, not in Git) and starts the `mcpo` container. It is reachable
   only inside the `ai-network` (`http://mcpo:8000`, no published port).
2. **Open WebUI entry — automatic:** the seed script
   (`scripts/openwebui_seed_config.py`, run by the installer) registers the
   OpenAPI server `http://mcpo:8000` as soon as mcpo is configured (ADR-0191).
   The chat then offers `wissen_fragen`, `wissen_suchen`, `web_suchen`,
   `web_seite_lesen`, `system_status` and the two proposal tools. If you ever need to add it by
   hand: Admin → Settings → Tools → add the OpenAPI server `http://mcpo:8000`
   (no authentication).

The private/admin-only sources (reminders, map, knowledge map) are deliberately
**not** included (ADR-0191).

Design and rationale: ADR-0186/0191. The related **Mac status over MCP** is
described in [Mac over MCP](mac-mcp.md).
