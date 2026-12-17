# Status auf dem Mac per MCP abfragen

🇬🇧 [English](../../en/wiki/04-betrieb/mac-mcp.md) · 🇩🇪 **Deutsch**

Über das Model Context Protocol (MCP) kann ein lokaler KI-Client zwei
Statusabfragen an die Mac-App stellen. Der Zugriff ist zunächst ausgeschaltet.

## Einrichten

1. Öffne im Hauptfenster der Mac-App **Einstellungen … → MCP**.
2. Schalte **Statuszugriff erlauben** ein und wähle **MCP-Konfiguration kopieren**.
3. Übernimm den Eintrag `mnemosyneum` in die MCP-Konfiguration deines
   Clients und verbinde ihn neu. Der kopierte JSON-Block verwendet
   `mcpServers`. Er enthält den lokalen Programmpfad und das Argument
   `--mcp`. Der Client startet damit einen eigenen Prozess über `stdio`.
   Ein zusätzlicher Port oder ein App-Schlüssel ist dafür nicht nötig.

## Welche Daten bekommt der Client?

- `mnemo_server_status` liest über HTTPS vom eingestellten Server
  (`/v1/stats`) die CPU- und RAM-Auslastung, das Alter der Messung,
  den Zustand der Nachtschicht und, falls verfügbar, die Anzahl
  laufender und aller Container.
- `mnemo_mac_sync_status` zeigt in Zeitspannen, wie lange die letzten
  erfassten Läufe für iCloud Drive und Fotos zurückliegen. Ein Lauf
  kann unvollständig sein. `unknown` bedeutet, dass eine verwertbare
  Zeitangabe fehlt.

Beide Werkzeuge arbeiten ohne Parameter. Sie geben weder Dateien noch
Zugangsdaten aus und können keine Aufträge starten. Verwende nur
vertrauenswürdige Clients, denn sie können Antworten weitergeben.
Zum Widerruf schalte **Statuszugriff erlauben** wieder aus.

Der Ablauf mit einem externen KI-Client ist noch nicht geprüft.
