# MCP server: Mnemosyneum as a tool for AI clients

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/mcp-server.md)

The MCP server exposes Mnemosyneum's capabilities over the **Model Context
Protocol**. MCP-capable clients (the local chat via mcpo, Claude Desktop, Claude
Code, the Mac) use **one shared interface** instead of a separate integration per
capability.

## Tools (read-only)

- **wissen_fragen** – ask the knowledge base a question and get the answer with
  its sources.
- **wissen_suchen** – list matching sources for a query (without an answer).
- **system_status** – live server state: CPU, RAM, GPUs, containers.

Nothing is changed. Map and reminders follow later.

## Connecting

The server speaks **stdio**: the client launches the process and talks over
standard in/out. Start:

```
python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py
```

The client sets two environment variables:

- `MNEMO_API_KEY` – a key from `config/mnemo/api-clients.json` (for the knowledge
  tools). Without it only `system_status` returns data.
- optionally `MNEMO_ASK_URL` / `MNEMO_JOB_URL` if the services do not run locally
  on `127.0.0.1:5060` and `:5070`.

**Local (same server, e.g. Open WebUI via mcpo or Claude Code):** register the
command above, with `MNEMO_API_KEY` set, as an MCP server.

**From the Mac/Claude Desktop:** start the server over SSH, since it must reach
the server's local services, e.g. as the command
`ssh mnemosyneum "MNEMO_API_KEY=… python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py"`.

Design and rationale: ADR-0186. The related **Mac status over MCP** is described
in [Mac over MCP](mac-mcp.md).
