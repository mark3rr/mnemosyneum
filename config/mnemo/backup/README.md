# config/mnemo/backup

Konfiguration des Backup-Managers (ADR-0079), bearbeitet über
<https://mnemo-knowledge.local/backup>.

| Datei | Inhalt | Git |
|---|---|---|
| `connections.json` | Verbindungen (Typ, Host, Benutzer, Ordner, Optionen) | ja |
| `jobs.json` | Jobs (Richtung, Ordner, Zeitplan, Optionen) | ja |
| `sites.json` | Seiten zum Veröffentlichen (Ziel, Quelle, Modus) | ja |
| `settings.json` | erlaubte lokale Bereiche, Standardordner | ja |
| `known_hosts` | gelernte SSH-Host-Keys der SFTP-Verbindungen | ja |
| `secrets/` | Passwörter, SSH-Schlüssel, **Verschlüsselungsschlüssel** | **nein** |

Die Schlüssel verschlüsselter Jobs zusätzlich in Vaultwarden ablegen
(Seite → Job → „Schlüssel anzeigen“) -- `secrets/` liegt nur auf diesem
Server und ist bei einem Totalausfall mit weg.
