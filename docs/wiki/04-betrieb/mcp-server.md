# MCP-Server: Mnemosyneum als Werkzeug für KI-Clients

🇬🇧 [English](../../en/wiki/04-betrieb/mcp-server.md) · 🇩🇪 **Deutsch**

Der MCP-Server stellt Mnemosyneum-Fähigkeiten über das **Model Context Protocol**
bereit. MCP-fähige Clients (der lokale Chat über mcpo, Claude Desktop, Claude
Code, der Mac) nutzen damit **eine einheitliche Schnittstelle** statt je
Fähigkeit eine eigene Anbindung.

## Werkzeuge

- **wissen_fragen** – stellt eine Frage an die Wissensbasis und gibt die Antwort
  mit Quellen zurück.
- **wissen_suchen** – listet passende Quellen zu einer Suchanfrage (ohne Antwort).
- **web_suchen** – sucht live im Web über die eigene Suchmaschine (SearXNG) und
  gibt Titel, Adresse und Auszug zurück. Kein externes Konto, nichts wird
  gespeichert; für aktuelle/externe Fragen außerhalb der Wissensbasis.
- **web_seite_lesen** – holt eine öffentliche Webseite und gibt ihren lesbaren
  Text zurück (ohne JavaScript). Mit SSRF-Schutz: private/lokale Adressen sind
  blockiert. Zum Nachlesen eines Treffers aus `web_suchen`.
- **web_seite_rendern** – rendert eine öffentliche Seite **mit JavaScript** in
  einem echten Browser (auf dem Server) und gibt den sichtbaren Text zurück; für
  Seiten, die `web_seite_lesen` leer lässt. Ebenfalls mit SSRF-Schutz (jede
  Anfrage der Seite an private/lokale Adressen wird abgebrochen).
- **system_status** – Live-Zustand des Servers: CPU, RAM, GPUs, Container.

Diese Werkzeuge verändern nichts. Zwei weitere legen nur einen **Vorschlag** an, den
du in der iPhone-App bestätigst (ADR-0213, siehe
[Gemeinsame Werkzeuge](../02-dienste/werkzeuge.md)):

- **notiz_anlegen** – Notiz in Apple Notizen, nur in den Ordnern „Mnemo" und „Rezepte".
- **nachricht_senden** – iMessage über den Mac.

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

## Lokaler Chat über mcpo (ADR-0191)

Damit der **lokale** Open-WebUI-Chat dieselben Werkzeuge nutzt (Daten bleiben auf
dem Server, keine Cloud), läuft der stdio-Server hinter **mcpo** (MCP→OpenAPI):

1. **Baustein starten:** `mnemo bausteine hinzufuegen mcpo` legt einen eigenen
   `mcpo`-Schlüssel in `api-clients.json` an, schreibt `compose/ki/mcpo.env`
   (geheim, 0600, nicht in Git) und startet den Container `mcpo`. Er ist nur im
   `ai-network` erreichbar (`http://mcpo:8000`, kein veröffentlichter Port).
2. **Eintrag in Open WebUI — automatisch:** das Seed-Skript
   (`scripts/openwebui_seed_config.py`, vom Installer aufgerufen) trägt den
   OpenAPI-Server `http://mcpo:8000` ein, sobald mcpo konfiguriert ist (ADR-0191).
   Danach bietet der Chat `wissen_fragen`, `wissen_suchen`, `web_suchen`,
   `web_seite_lesen`, `system_status` und die beiden Vorschlags-Werkzeuge an. Falls du es später von
   Hand brauchst: Admin → Einstellungen → Werkzeuge → OpenAPI-Server
   `http://mcpo:8000` hinzufügen (ohne Authentifizierung).

Die privaten/verwalter-geschützten Quellen (Erinnerungen, Karte, Wissenskarte)
sind bewusst **nicht** dabei (ADR-0191).

Technik und Entscheidung: ADR-0186/0191. Der verwandte **Mac-Status über MCP** ist
in [Mac über MCP](mac-mcp.md) beschrieben.
