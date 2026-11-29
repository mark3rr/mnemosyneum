// Vorlage für eigene Dashboard-Kacheln (Installer kopiert sie nach
// dashboard-custom.js, falls diese noch nicht existiert).
//
// So legst du eine Kachel an:
//   1. Datei services/system/mnemo-tools/dashboard/dashboard-custom.js öffnen.
//   2. Einen Block { name, description, icon, url } in die Liste einfügen.
//   3. Speichern -- kein Neustart nötig, das Dashboard lädt die Datei bei
//      jedem Öffnen frisch (Caddy: Cache-Control no-cache).
//
// Felder:
//   name         Kachel-Titel (Pflicht). Enthält er z. B. "Pi-hole", "OctoPrint",
//                "Backup", "Wiki", bekommt die Kachel ein passendes Liniensymbol.
//   description  Untertitel (optional).
//   icon         Emoji als Symbol, wenn kein Liniensymbol passt (optional).
//   url          Zieladresse (Pflicht für eigene Kacheln). Öffnet in neuem Fenster.
//                Tipp: IP-Adresse statt Gerätename, dann geht es auch über VPN.
//                Für Dienste auf dem Mnemosyneum selbst: "{host}" -- wird durch den
//                Namen ersetzt, unter dem das Dashboard aufgerufen wurde,
//                z. B. url: "http://{host}:880/" (OpenMediaVault).
//   local/vpn/port  statt url: drei Adressen je nach Zugangsweg (wie die
//                Kern-Kacheln in dashboard-config.js) -- nur für Dienste auf
//                dem Mnemosyneum selbst nötig.
(window.DASHBOARD_CONFIG = window.DASHBOARD_CONFIG || { services: [] }).services.push(
  // {
  //   name: "Router",
  //   description: "FRITZ!Box",
  //   icon: "📶",
  //   url: "http://192.168.178.1/",
  // },
);
