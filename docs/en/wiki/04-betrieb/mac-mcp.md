# Check status on the Mac via MCP

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/mac-mcp.md)

The Model Context Protocol (MCP) lets a local AI client request two
status reports from the Mac app. Access is off by default.

## Set up access

1. In the Mac app’s main window, open **Einstellungen …** (Settings) **→ MCP**.
2. Turn on **Allow status access** and select **Copy MCP configuration**.
3. Add the `mnemosyneum` entry to your client’s MCP configuration and
   reconnect. The copied JSON uses `mcpServers`. It includes the local
   executable path and the `--mcp` argument. The client starts a separate
   process over `stdio`. This requires no extra port or app key.

## What can the client see?

- `mnemo_server_status` reads CPU and RAM usage, sample age, night shift
  state and, when available, running and total container counts from
  the configured server over HTTPS (`/v1/stats`).
- `mnemo_mac_sync_status` reports how long ago the last recorded iCloud
  Drive and Photos runs took place, in broad time ranges. A run can be
  incomplete. `unknown` means there is no usable timestamp.

Both tools take no arguments. They cannot return files or credentials
or start jobs. Use only trusted clients, as they can share the results.
Turn off **Allow status access** to revoke access.

The setup has yet to be verified with an external AI client.
