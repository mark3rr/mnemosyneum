# Immich

Deine Foto- und Videobibliothek — der Ersatz für Apple Fotos.

---

## Ziel

Nach diesem Artikel kannst du Immich öffnen, deine Fotos in der
Timeline durchsuchen und weißt, wo Karte, Gesichter und Alben zu
finden sind.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Browser: `https://<Server-IP>:2443/`. Der Browser warnt
   beim ersten Besuch, dass das Zertifikat nicht von einer öffentlichen
   Stelle stammt — normal bei einem Heimserver ohne Internet-Domain,
   auf "Trotzdem fortfahren"/"Erweitert" klicken (dasselbe Zertifikat
   wie bei Open WebUI und den anderen Diensten hier).
2. Mit deinem Immich-Konto anmelden (beim allerersten Mal von einem
   Administrator eingerichtet).
3. Timeline (Startseite): alle Fotos/Videos chronologisch nach
   Aufnahmedatum sortiert.
4. Über die Seitenleiste erreichst du: Karte (Fotos mit
   GPS-Standort), Gesichter (automatisch erkannte Personen, noch nicht
   benannt), Alben, Suche.

---

## Erfolgskontrolle

Du siehst in der Timeline echte Fotos aus deinem migrierten
NAS-Bestand, nicht nur eine leere Seite.

---

## Typische Fehler

- **Seite lädt nicht:** Dienst prüfen, siehe
  [Systemübersicht](../01-systemueberblick/systemuebersicht.md) und
  `docs/architecture/IMMICH.md` (technische Referenz).
- **Ein Foto steht an der falschen Stelle in der Timeline (z. B. ganz
  oben, obwohl es alt ist):** Bekannter Fall bei Fotos ohne
  auslesbares Aufnahmedatum in den Metadaten — Immich zeigt dann
  ersatzweise das Kopierdatum. Betrifft einen kleinen Teil des
  migrierten Bestands, siehe `docs/media/PHOTO_MIGRATION_REPORT.md`.
  Datum lässt sich in der Detailansicht des Fotos von Hand korrigieren.
- **Gesichter sind unbenannt:** Normal — Immich erkennt Gesichter
  automatisch, das Zuordnen zu einem Namen ist ein manueller Schritt
  (auf ein Gesicht klicken → Namen eingeben).

---

## Rückgängig machen

Nichts an den Originaldateien wird durch die Nutzung von Immich
verändert — die Fotobibliothek ist read-only eingebunden. Änderungen
in Immich (Alben, Namen, Bearbeitungen) betreffen nur die
Immich-eigene Datenbank.

---

## Dienst-Referenz

### Zweck

Timeline-basierte Foto-/Videobibliothek mit Gesichts-/Objekterkennung,
Kartenansicht und Suche — Ersatz für Apple Fotos/iCloud Photos für den
migrierten NAS-Fotobestand (Sprint 021).

### Architektur und Einordnung

Vier Container (API-Server, Machine-Learning-Dienst, Postgres mit
Vektorsuche, Redis-kompatibler Cache), gemeinsames Netzwerk mit
Navidrome und Jellyfin. Warum Immich statt PhotoPrism/Ente/Nextcloud
Memories gewählt wurde und die vollständige technische Architektur:
`docs/architecture/IMMICH.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://mnemo-fotos.local/` (seit Sprint 025) — alte Adresse `https://192.168.178.10:2443/` funktioniert weiterhin |
| Ports | `:2443` (extern, über `mnemo-proxy`), intern `2283` (nur `127.0.0.1`) |
| Compose-Datei | `compose/medien/immich.yml` |
| Containername | `immich-server`, `immich-machine-learning`, `immich-postgres`, `immich-redis` |
| Image | `ghcr.io/immich-app/immich-server:release`, `ghcr.io/immich-app/immich-machine-learning:release`, `ghcr.io/immich-app/postgres:14-vectorchord0.4.3-pgvectors0.2.0`, `docker.io/valkey/valkey:9` |
| Netzwerke | `medien-network` (gemeinsam mit Navidrome, Jellyfin) |
| Datenverzeichnisse | `Archive/appdata/immich/{upload,model-cache,postgres}` |
| Bind Mounts / Volumes | `Archive/media/photos` → `/mnt/media/photos` (**read-only**, technisch erzwungen) |

### Backup und Wiederherstellung

Täglicher Btrfs-Snapshot des kompletten `Archive`-Pools deckt
`appdata/immich/postgres` (die einzige nicht aus Originalfotos
rekonstruierbare Datenquelle) automatisch mit ab. Details:
`docs/media/BACKUP_STRATEGY.md`, Wiederherstellungsschritte:
`docs/architecture/IMMICH.md`, Abschnitt „Wiederherstellung", und
[Wiederherstellung](../04-betrieb/wiederherstellung.md).

### Benutzerverwaltung

Eigenes Immich-Benutzerkonto (unabhängig vom restlichen System),
beim Ersteinrichten von einem Administrator angelegt.

### Passwortverwaltung

Zukünftig über Vaultwarden verwaltet, sobald dort eingerichtet — siehe
[Vaultwarden](vaultwarden.md). Nie im Klartext in diesem Wiki.

### API-Keys

Kein API-Key für diesen Dienst selbst im Einsatz (Web-UI-Login
genügt). Falls künftig ein Immich-API-Key für Automatisierung
gebraucht wird: Verweis auf `developer-kit/SECRETS.md`, niemals der
Wert selbst.

### Reverse-Proxy- und TLS-Konfiguration

`mnemo-proxy` (Caddy) terminiert TLS auf `:2443` und reicht an
`immich-server:2283` weiter. Gleiche selbstsignierte CA wie alle
anderen Dienste — siehe [TLS/Zertifikate](../04-betrieb/tls-zertifikate.md)
und `docs/architecture/TLS_ARCHITECTURE.md`.

### Abhängigkeiten

`immich-server` benötigt `immich-postgres` (Metadaten), `immich-redis`
(Job-Queue) und `immich-machine-learning` (Gesichts-/Objekterkennung)
— alle vier gemeinsam über `medien-network` erreichbar. `mnemo-proxy`
muss laufen, um von außen erreichbar zu sein.

### Healthcheck

Alle vier Container haben eigene Docker-Healthchecks (`docker ps
--filter name=immich`).

### Updateprozess

```bash
docker compose -p medien -f compose/medien/immich.yml pull
docker compose -p medien -f compose/medien/immich.yml up -d
```

### Wartungsaufgaben

Keine regelmäßigen manuellen Aufgaben — Snapshots und Healthchecks
laufen automatisch.

### Troubleshooting

Siehe „Typische Fehler" oben für Endnutzer-Probleme;
`docs/architecture/IMMICH.md`, Abschnitt „Häufige Probleme", für
technische Fehlersuche.

### Bekannte Einschränkungen

Aktuell nur eine Testbibliothek eingerichtet
(`docs/media/TESTMIGRATION_REPORT.md`) — die Vollmigration
(externe Bibliothek über den gesamten Fotobestand) ist ein offener
Punkt, siehe `docs/TODO.md`.

---

## Weiterführende Artikel

- [Navidrome](navidrome.md) — dasselbe Prinzip für Musik
- [Jellyfin](jellyfin.md) — dasselbe Prinzip für Filme/Kurse
- `docs/architecture/IMMICH.md` — vollständige technische
  Betriebsdokumentation (Konfiguration, Backup, Wiederherstellung)
- `docs/media/TESTMIGRATION_REPORT.md` — Prüfergebnisse der
  Testmigration
- ADR-0057 (Sprint 021, Grundsatzentscheidung Immich/Navidrome)
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
