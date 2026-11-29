# Migrations-Checkliste

Diese Checkliste ist als wiederverwendbares Template gedacht. Sie wurde
bisher zweimal angewendet: zuerst für Home Assistant (KGS-0006, unten unter
"Anwendung 1"), dann für den gesamten KI-Stack (KGS-0007, unten unter
"Anwendung 2").

---

# Anwendung 1: Home Assistant (KGS-0006)

Migration von Home Assistant von der eigenständigen Struktur
`/HomeAssistant` in die Repository-Struktur
(`services/smarthome/homeassistant/config`).

## Vorbereitung

- [x] Architektur festgelegt (Ziel: `services/smarthome/homeassistant/config`, siehe ADR-0006)
- [x] Zielverzeichnis erstellt
- [x] Compose-Datei vorbereitet (`compose/smarthome/homeassistant.yml`, bereits seit KGS-0004 im Repo vorhanden)
- [x] Backup vorhanden (`/HomeAssistant/config-backup-20260714-220213.tar.gz`, Integrität geprüft)
- [ ] Git-Status sauber — **nicht erfüllt**: Repository enthielt zu Beginn bereits unabhängige, nicht mit dieser Migration zusammenhängende Änderungen (`compose/ki/ollama.yml`, Zigbee2MQTT-Daten, `developer-kit/`, `git/`, `services/smarthome/mosquitto/data/`). Diese wurden bewusst nicht angefasst und sind nicht Teil des vorgeschlagenen Commits dieser Migration.

---

## Migration

- [x] Dienst stoppen (`docker stop homeassistant`, sauber, Exit-Code 0)
- [x] Konfiguration kopieren (`rsync -a`, verifiziert: identische Dateianzahl/-größe, Checksummen von DB/secrets.yaml/configuration.yaml stimmen überein)
- [x] Compose-Datei aktivieren (`docker compose -f compose/smarthome/homeassistant.yml up -d`)
- [x] Volumes prüfen (`docker inspect` bestätigt Mount aus `services/smarthome/homeassistant/config`)
- [x] Dienst starten

---

## Test

- [x] Weboberfläche erreichbar (HTTP 200 auf Port 8123)
- [x] Logs fehlerfrei (keine "Error setting up" / "Config entry ... failed"-Einträge; vorbestehende, migrationsunabhängige Meldungen wie `ring_doorbell` "Unknown kind" und das `assume_offline`-Flackern des EcoFlow-Status-Sensors treten identisch bereits vor der Migration auf, siehe Recorder-DB-Historie)
- [x] Konfiguration übernommen (`custom_components`, `configuration.yaml`, `automations.yaml`, `.storage`, Datenbank vollständig migriert)
- [x] Funktion getestet (EcoFlow-STREAM-Datenpipeline empfängt nach dem Neustart sofort wieder Daten, `mqtt_connected: true`)

---

## Abschluss

- [ ] Git Commit — vorbereitet (siehe Commit-Vorschlag), Ausführung steht noch aus
- [x] Dokumentation aktualisiert (`docs/SYSTEM.md`, `docs/DECISIONS.md` ADR-0006, diese Checkliste)
- [ ] Alte Struktur archiviert — **bewusst zurückgestellt**: `/HomeAssistant` (inkl. Backup-Archiv) bleibt vorerst als Rollback-Sicherung unangetastet erhalten. Entfernen erst nach eigenständiger Freigabe, siehe ADR-0006.

---

# Anwendung 2: KI-Stack (KGS-0007)

Migration von Ollama, Open WebUI, Qdrant und n8n von der eigenständigen
Struktur `/AI` in die Repository-Struktur (`services/ki/`,
`compose/ki/ollama.yml`).

## Vorbereitung

- [x] Architektur festgelegt (Ziel: `services/ki/{ollama,openwebui,qdrant,n8n}`, Bind-Mounts analog zu `services/smarthome/*`, siehe ADR-0012)
- [x] Zielverzeichnisse bereits vorhanden (leere Scaffold-Struktur unter `services/ki/`, seit 27.06. im Repo)
- [x] Analyse vor Eingriff: laufende Container/Volumes/Projekt-Labels vollständig erfasst — dabei bereits bestehenden Split-Brain entdeckt (`n8n` lief schon als Projekt `ki`, `ollama`/`openwebui`/`qdrant` noch als Projekt `ai`)
- [x] Backup vorhanden (`/root/ai-migration-backup-20260715-191739/`, 9,8 GB: alle 13 Docker-Volumes + `/AI/ollama.yml` + `/AI/openwebui/data` als Tarballs)
- [x] Git-Status sauber vor Beginn der Migrations-Commits (vorherige Sprints bereits committet)

---

## Migration

- [x] Daten nicht-destruktiv kopiert (`rsync -a`, Original-Volumes/-Verzeichnisse zu diesem Zeitpunkt unangetastet gelassen)
- [x] Kopie verifiziert: identische Dateianzahl, identische Größen, identische MD5-Checksummen (`database.sqlite` für n8n, `webui.db` für Open WebUI)
- [x] Compose-Datei umgestellt (`compose/ki/ollama.yml`: benannte Docker-Volumes durch Bind-Mounts auf `services/ki/...` ersetzt, Open-WebUI-Volumes aus der Live-Datei nachgezogen)
- [x] Alte Container gestoppt (`docker compose -f /AI/ollama.yml -p ai down`, Volumes dabei nicht entfernt)
- [x] Stack komplett aus dem Repository gestartet (`docker compose -f compose/ki/ollama.yml -p ki up -d`); `n8n` (bereits Projekt `ki`) wurde von Compose in-place übernommen, nicht dupliziert
- [x] Volumes geprüft (`docker inspect` bestätigt Bind-Mounts aus `services/ki/*` für alle vier Container)

---

## Test

- [x] Ollama: GPU-Erkennung bestätigt (`library=CUDA`, `compute=7.5`, GTX 1660)
- [x] Ollama: Modellstart + reale Inferenz (`ollama run llama3:latest`, korrekte Antwort, VRAM-Nutzung via `nvidia-smi` bestätigt)
- [x] Ollama: Modell-Kontinuität (`ollama list` zeigt weiterhin `qwen3:8b` und `llama3:latest`)
- [x] Open WebUI: HTTP 200, erreicht Ollama intern über `ai-network`, Nutzerkonto erhalten (`SELECT count(*) FROM user` = 1)
- [x] n8n: HTTP 200, `n8n list:workflow` zeigt weiterhin `Knowledge-Curator-V1`
- [x] Qdrant: Version-Endpoint antwortet, Collection-Liste konsistent leer (wie vor der Migration)
- [x] Nach Entfernen der alten Volumes/`/AI`: alle vier Container liefen ohne Unterbrechung weiter (unveränderte Uptime), erneuter Funktionstest aller vier Dienste erfolgreich

---

## Abschluss

- [x] Alte Docker-Volumes entfernt (alle 13, nach Backup + Verifikation)
- [x] Altes `/AI`-Verzeichnis entfernt (nach Backup + Verifikation)
- [x] `.gitignore` um `services/ki/{ollama,qdrant/storage,n8n/data,openwebui/data}` ergänzt (Laufzeit-/Credential-Daten, analog ADR-0006)
- [x] Dokumentation aktualisiert (`docs/SYSTEM.md`, `docs/DECISIONS.md` ADR-0012, `docs/TODO.md`, diese Checkliste)
- [ ] Backup-Archiv (`/root/ai-migration-backup-20260715-191739/`, 9,8 GB) entfernen — **bewusst zurückgestellt**, gleiches Vorgehen wie beim `/HomeAssistant`-Backup: bleibt als Rollback-Sicherung erhalten, bis sich die migrierte Umgebung über einen längeren Zeitraum bewährt hat (siehe `docs/TODO.md`)