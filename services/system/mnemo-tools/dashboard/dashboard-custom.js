// Template for your own dashboard tiles (the installer copies it to
// dashboard-custom.js if that doesn't exist yet).
//
// How to add a tile:
//   1. Open the file services/system/mnemo-tools/dashboard/dashboard-custom.js.
//   2. Insert a block { name, description, icon, url } into the list.
//   3. Save -- no restart needed, the dashboard loads the file fresh
//      every time it opens (Caddy: Cache-Control no-cache).
//
// Fields:
//   name         tile title (required). If it contains e.g. "Pi-hole", "OctoPrint",
//                "Backup", "Wiki", the tile gets a matching line icon.
//   description  subtitle (optional).
//   name_en / description_en  English variants for the language switch (optional,
//                ADR-0136); without them the German text is shown in English mode too.
//   icon         emoji as icon if no line icon fits (optional).
//   url          target address (required for your own tiles). Opens in a new window.
//                Tip: IP address instead of device name, then it also works via VPN.
//                For services on the Mnemosyneum itself: "{host}" -- replaced by the
//                name under which the dashboard was opened,
//                e.g. url: "http://{host}:880/" (OpenMediaVault).
//   local/vpn/port  instead of url: three addresses depending on the access path (like the
//                core tiles in dashboard-config.js) -- only needed for services on
//                the Mnemosyneum itself.
(window.DASHBOARD_CONFIG = window.DASHBOARD_CONFIG || { services: [] }).services.push(
  // {
  //   name: "Router",
  //   description: "FRITZ!Box",
  //   icon: "📶",
  //   url: "http://192.168.178.1/",
  // },
);
