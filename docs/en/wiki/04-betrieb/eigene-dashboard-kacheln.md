# Find services and organise dashboard tiles

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/eigene-dashboard-kacheln.md)

## Goal

Search for services, group your tiles and add devices such as a router,
3D printer or NAS to the dashboard.

## Find a service

1. Tap **Search services** at the top of the dashboard or press `/` in a browser.
2. Type a name or part of a description. **Photos** finds Immich, for
   example. Try **photos Immich** to narrow the results. Word order
   doesn't matter. German words like **Fotos** work in English too.
3. Open a tile. In a browser, press Enter to open a single match.
   Clear the search with **×** or `Esc`.

Search runs on your device. It includes custom tiles and looks inside
collapsed groups without opening them. The native iPhone and Apple Watch
apps have a search field under **Services**. Interaction on physical
Apple devices has not yet been verified.

## Add your own tiles

### Requirements

- Access to the repository on the server (`/Mnemosyneum`).
- The device's address. Replace the example address below with your own.

### Step by step

1. Open the file `services/system/mnemo-tools/dashboard/dashboard-custom.js` (if
   it's missing, the installer creates it from `dashboard-custom.example.js`; by
   hand: `cp dashboard-custom.example.js dashboard-custom.js`).
2. Add an entry to the list:
   ```js
   {
     name: "OctoPrint",
     description: "3D-Drucker",
     description_en: "3D printer",
     icon: "🖨️",
     url: "https://printer.example/",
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

**Tip:** Check that you can open the address over Wi-Fi and your VPN.
If you use a device name, both networks must be able to resolve it.

## Group tiles

1. Clear the search. On the web dashboard, tap **Edit groups** next to
   **Services**. If the button says **Reload groups**, tap it to fetch
   the saved layout again.
2. Tap **+ Group** or start with the eight groups in **Use suggestion**.
   Give each group a unique name. Repeated spaces count as one.
3. Choose a group next to each tile. Renaming or moving a group (↑ ↓)
   keeps its tiles together. Select **open** to expand a group by default.
   **✕** removes a group and keeps its tiles available.
4. Tap **Save** and enter the administrator key if prompted. Cancelling
   the key prompt leaves your draft open. **Cancel** or `Esc` in the
   editor discards it.

The groups apply to all devices (stored in
`config/mnemo/dashboard-gruppen.json`, outside the package). Each browser
remembers which groups are open. Unassigned tiles appear under **More**.
Without groups the dashboard shows all tiles in a grid.

## Verification

- Search for the new tile by name and open the device page.
- Clear the search. Previously collapsed groups stay closed.

## Common problems

- **No tile, dashboard without custom tiles:** typo in the file (missing comma,
  quotes). Check with
  `node -e "require('vm').runInNewContext(require('fs').readFileSync('dashboard-custom.js','utf8'),{window:{}})"`.
- **Server not found:** Check the address and whether the device is on.
- **Not secure:** HTTP sends data unencrypted. Use HTTPS if your device supports it.

## Technical background

`index.html` loads `dashboard-custom.js` optionally after `dashboard-config.js`
(core tiles). Custom entries use the field `url` (one fixed address for all access
paths); core tiles use `app` or `local`/`vpn`/`port` (see the comment in
`dashboard-config.js`).
