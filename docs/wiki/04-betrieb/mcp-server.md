# MCP-Server: Mnemosyneum als Werkzeug für KI-Clients

🇬🇧 [English](../../en/wiki/04-betrieb/mcp-server.md) · 🇩🇪 **Deutsch**

Der MCP-Server stellt Mnemosyneum-Fähigkeiten über das **Model Context Protocol**
bereit. MCP-fähige Clients (der lokale Chat über mcpo, Claude Desktop, Claude
Code, der Mac) nutzen damit **eine einheitliche Schnittstelle** statt je
Fähigkeit eine eigene Anbindung.

## Werkzeuge (nur lesend)

- **wissen_fragen** – stellt eine Frage an die Wissensbasis und gibt die Antwort
  mit Quellen zurück.
- **wissen_suchen** – listet passende Quellen zu einer Suchanfrage (ohne Antwort).
- **web_suchen** – sucht live im Web über die eigene Suchmaschine (SearXNG) und
  gibt Titel, Adresse und Auszug zurück. Kein externes Konto, nichts wird
  gespeichert; für aktuelle/externe Fragen außerhalb der Wissensbasis.
- **web_seite_lesen** – holt eine öffentliche Webseite und gibt ihren lesbaren
  Text zurück (ohne JavaScript). Mit SSRF-Schutz: private/lokale Adressen sind
  blockiert. Zum Nachlesen eines Treffers aus `web_suchen`.
- **system_status** – Live-Zustand des Servers: CPU, RAM, GPUs, Container.

Es wird nichts verändert. Karte und Erinnerungen folgen später.

## Anbinden

Der Server läuft über **stdio**: der Client startet den Prozess und spricht über
Standard-Ein/Ausgabe. Start:

```
python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py
```

Zwei Umgebungsvariablen setzt der Client dabei:

- `MNEMO_API_KEY` – ein Schlüssel aus `config/mnemo/api-clients.json` (für die
  Wissens-Werkzeuge). Ohne ihn liefern nur `web_suchen` und `system_status` Daten.
- optional `MNEMO_ASK_URL` / `MNEMO_JOB_URL` / `MNEMO_SEARXNG`, falls Ask-Dienst,
  Job-API bzw. die Suchmaschine nicht lokal auf `127.0.0.1:5060`, `:5070` bzw.
  `:8888` laufen.

**Lokal (gleicher Server, z. B. Open WebUI über mcpo oder Claude Code):** den
Befehl oben mit gesetztem `MNEMO_API_KEY` als MCP-Server eintragen.

**Vom Mac/Claude Desktop:** den Server über SSH starten, da er die lokalen
Dienste des Servers erreichen muss, z. B. als Befehl
`ssh mnemosyneum "MNEMO_API_KEY=… python3 /Mnemosyneum/scripts/mcp/mnemo_mcp.py"`.

Technik und Entscheidung: ADR-0186. Der verwandte **Mac-Status über MCP** ist in
[Mac über MCP](mac-mcp.md) beschrieben.
