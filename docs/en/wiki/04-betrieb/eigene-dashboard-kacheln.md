# Custom dashboard tiles

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/eigene-dashboard-kacheln.md)

## Goal

Add your own tiles to the Mnemosyneum dashboard (mnemo-start or the Mnemosyneum
app) for devices and services on your home network that aren't part of
Mnemosyneum itself, e.g. Pi-hole, OctoPrint, router or NAS. The core tiles (chat,
wiki, Immich, …) stay unchanged.

## Requirements

- Access to the repository on the server (`/Mnemosyneum`), via SSH or a
  Claude/mnemo job.
- The device's address (ideally the fixed IP address from your router).

## Step by step

1. Open the file `services/system/mnemo-tools/dashboard/dashboard-custom.js` (if
   it's missing, the installer creates it from `dashboard-custom.example.js`; by
   hand: `cp dashboard-custom.example.js dashboard-custom.js`).
2. Add an entry to the list:
   ```js
   {
     name: "OctoPrint",
     description: "3D printer",
     icon: "🖨️",
     url: "http://192.168.178.20/",
   },
   ```
   - `name` – title of the tile (required). If it contains "Pi-hole", "OctoPrint",
     "Backup", "Wiki" etc., the tile automatically gets a matching line icon,
     otherwise `icon` is used.
   - `description` – subtitle (optional).
   - `name_en` / `description_en` – English variant for the language switch (optional).
   - `url` – target address (required), opens in a new window.
   - **Placeholder `{host}`** in `url`: replaced by the name under which the
     dashboard was opened (`mnemo-start.local`, your VPN name, the IP). For
     services on the server itself without a proxy route, e.g.
     `url: "http://{host}:880/"` (OpenMediaVault) – then it works both on Wi-Fi and
     via VPN.
3. Save. No restart needed: the dashboard loads the file fresh every time it
   opens. Reload the page or app once.

**Tip:** use IP addresses instead of device names – names only resolve if your DNS
knows them; with an IP the tile works on Wi-Fi and via VPN.

## Grouping tiles (collapsible)

Since ADR-0156 all tiles, core tiles included, can be put freely into named
groups that expand and collapse:

1. On the dashboard, tap **Gruppen bearbeiten** (edit groups) next to "Dienste".
2. **+ Gruppe** creates a group; set name, order (↑ ↓) and "offen" (expanded by
   default), ✕ deletes it. **Vorschlag übernehmen** (use suggestion) fills in a
   layout (AI & knowledge, creative, media, home, health & everyday, system)
   that you can change freely.
3. Below, every tile gets its group from a drop-down. Tiles without a group
   appear under "Weitere" (more).
4. **Speichern** (save; needs the administrator key of the job pages, usually
   already stored in the app).

The groups apply to all devices (stored in
`config/mnemo/dashboard-gruppen.json`, not in the package). Each device
remembers on its own which groups are open. Without groups the dashboard stays
a plain grid as before. The groups appear wherever the dashboard runs: in the
browser, in the web app and in the "Start" tab of the iPhone app.

## Verification

- The new tile appears at the end of the "Dienste" (services) list.
- Tapping it opens the device page in a new window.

## Common problems

- **No tile, dashboard without custom tiles:** typo in the file (missing comma,
  quotes). Check with
  `node -e "require('vm').runInNewContext(require('fs').readFileSync('dashboard-custom.js','utf8'),{window:{}})"`.
- **Tile opens nothing / "server not found":** device name used instead of an IP
  (see tip) or device switched off.
- **Note on http:** devices usually run without HTTPS; the browser then shows "not
  secure". That's uncritical on your home network.

## Technical background

`index.html` loads `dashboard-custom.js` optionally after `dashboard-config.js`
(core tiles). Custom entries use the field `url` (one fixed address for all access
paths); core tiles use `app` or `local`/`vpn`/`port` (see the comment in
`dashboard-config.js`).
