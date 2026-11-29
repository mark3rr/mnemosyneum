# Wiederherstellung

Was zu tun ist, wenn etwas kaputtgegangen ist oder versehentlich
überschrieben wurde.

---

## Ziel

Nach diesem Artikel weißt du, wie du eine versehentlich geänderte oder
gelöschte Datei zurückholst und wie du nach einem Totalausfall wieder
einen laufenden Server bekommst.

---

## Voraussetzungen

- Für einzelne Dateien: Zugang zum Server und Grundverständnis von
  [Backups](backups.md) (was überhaupt in Git gesichert ist).
- Für einen Totalausfall: eine Kopie des Git-Repositorys außerhalb des
  Servers (siehe [Backups](backups.md)).

---

## Schritt-für-Schritt-Anleitung

### Eine einzelne Datei wiederherstellen (z. B. ein versehentlich
überschriebenes Wissensobjekt)

1. Prüfen, was sich geändert hat:
   ```
   git status
   git diff -- <pfad-zur-datei>
   ```
2. Die Datei auf den zuletzt gespeicherten Stand zurücksetzen:
   ```
   git checkout HEAD -- <pfad-zur-datei>
   ```
   **Achtung:** Das verwirft jede Änderung an dieser Datei seit dem
   letzten Commit unwiderruflich. Bei Unsicherheit vorher
   `git diff` genau ansehen.

### Der ganze Server ist ausgefallen (Hardware-Defekt, versehentlich
gelöschtes Verzeichnis)

**Für die vollständige, ausführliche Schritt-für-Schritt-Anleitung
(inklusive bekannter Stolperfallen bei APT-Quellen und GPU-Treibern)
siehe `docs/architecture/DISASTER-RECOVERY.md`.** Die Kurzfassung:

1. Neue Hardware/Installation vorbereiten (Debian 12, OpenMediaVault,
   Docker, Docker Compose — siehe `developer-kit/DOCKER.md` für
   Entwickler-Details).
2. Das Git-Repository aus der externen Kopie an denselben Ort holen:
   `/Mnemosyneum`.
   **Am einfachsten ab hier:** den Installer nutzen -- er erledigt die
   Schritte 3 bis 4a und mehr (siehe
   [Mnemosyneum installieren](../00-einstieg/installation.md)). Vorher
   die gesicherten `.env`- und Schlüsseldateien zurückkopieren, damit der
   Installer keine neuen Passwörter erzeugt.
3. Alle Dienst-Gruppen starten, in dieser Reihenfolge (siehe
   [Docker](../01-systemueberblick/docker.md)):
   ```
   docker compose -f compose/ki/ollama.yml -p ki up -d
   docker compose -f compose/smarthome/homeassistant.yml -p smarthome up -d
   docker compose -f compose/smarthome/zigbee2mqtt.yml -p smarthome up -d
   docker compose -f compose/smarthome/mosquitto.yml -p smarthome up -d
   docker compose -f compose/wiki/mediawiki.yml -p wiki up -d
   docker compose -f compose/medien/immich.yml -p medien up -d
   docker compose -f compose/medien/navidrome.yml -p medien up -d
   docker compose -f compose/medien/jellyfin.yml -p medien up -d
   docker compose -f compose/security/vaultwarden.yml -p security up -d
   docker compose -f compose/system/proxy.yml -p system up -d
   ```
4. KI-Modelle erneut herunterladen (waren nicht Teil der Git-Sicherung,
   siehe [Backups](backups.md)):
   ```
   docker exec ollama ollama pull qwen3:8b
   docker exec ollama ollama pull bge-m3
   ```
4a. Open-WebUI-Konfiguration für deutsche Standardkommunikation seeden
   (Sprint 019, ADR-0055) — `services/ki/openwebui/data/webui.db` ist
   wie die KI-Modelle nicht Teil der Git-Sicherung, ein frischer
   Container startet also ohne deutsches Standardmodell, deutsche
   Prompt-Vorschläge oder den RAG-Filter-Sprachhinweis:
   ```
   python3 scripts/openwebui_seed_config.py
   ```
   Sicher erneut ausführbar (idempotent); siehe
   `docs/architecture/GERMAN-LANGUAGE-DEFAULTS.md`.
5. Zugangsdaten, die nicht in Git lagen (Home-Assistant-`secrets.yaml`,
   `compose/wiki/.env`, n8n-Zugangsdaten, Open-WebUI-Konto, die
   Ask-API-Schlüssel unter `config/mnemo/`), müssen neu angelegt bzw.
   aus einer eigenen, separaten Notiz wiederhergestellt werden — die
   vollständige Liste mit Erzeugungs-/Wiederherstellungsweg steht in
   `developer-kit/SECRETS.md`.
6. Host-seitige Einrichtung, die nicht in Git liegt: den `mnemo`-Befehl
   verlinken (`docs/architecture/COMMAND-CENTER.md`, "Installation")
   und, falls Sprachsteuerung/Kommandozentrum genutzt werden sollen,
   die Claude-Code-CLI installieren und anmelden
   (`docs/architecture/DISASTER-RECOVERY.md`, Phase 7).
7. Mit [Systemübersicht](../01-systemueberblick/systemuebersicht.md)
   prüfen, ob wieder alles läuft, oder direkt `mnemo doctor` ausführen.

---

## Erfolgskontrolle

- Einzelne Datei: `git diff -- <pfad>` zeigt keine Abweichung mehr.
- Ganzer Server: `docker ps` zeigt alle sieben Programme mit Status `Up`
  (siehe [Systemübersicht](../01-systemueberblick/systemuebersicht.md)),
  und Home Assistant bzw. Open WebUI lassen sich im Browser öffnen.

---

## Typische Fehler

- **`git checkout HEAD -- <datei>` auf die falsche Datei angewendet:**
  Vorher unbedingt `git diff` prüfen — dieser Schritt lässt sich selbst
  nicht rückgängig machen, wenn zwischenzeitlich weitergearbeitet wurde.
- **Nach der Wiederherstellung fehlen KI-Modelle oder Zugangsdaten:**
  Erwartet, siehe Schritt 4/5 — das ist kein Fehler der
  Wiederherstellung, sondern der aktuell noch bestehenden Lücke in den
  [Backups](backups.md).
- **"permission denied" beim Zugriff auf `knowledge/`-Dateien nach einem
  Neuaufbau:** Der Besitzer der Dateien stimmt nicht mit dem Benutzer
  überein, den n8n intern verwendet:
  ```
  chown -R 1000:1000 knowledge/
  ```

---

## Rückgängig machen

Ein `git checkout HEAD -- <datei>` selbst lässt sich nicht direkt
rückgängig machen — wurde vor diesem Schritt bereits committet, findest
du den vorherigen Stand über `git log -- <datei>` und kannst gezielt zu
einem bestimmten früheren Commit zurückgehen.

---

## Weiterführende Artikel

- [Backups](backups.md) — was überhaupt wiederherstellbar ist
- [Docker](../01-systemueberblick/docker.md)
- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md) — der
  Namenszusammenstoß-Fall, der Anlass für den ersten Abschnitt oben war
