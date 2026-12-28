# Navidrome

Dein Musik-Streaming-Server — der Ersatz für iTunes/Apple Music.

---

## Ziel

Nach diesem Artikel kannst du Navidrome im Browser oder mit einer
mobilen App öffnen und deine Musikbibliothek durchsuchen und
abspielen.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Browser: `https://<Server-IP>:4443/` (gleiches
   Zertifikat-Verhalten wie bei allen anderen Diensten hier — einmalig
   "Trotzdem fortfahren" bestätigen).
2. Mit deinem Navidrome-Konto anmelden.
3. Künstler, Alben oder Playlists durchsuchen, Titel anklicken zum
   Abspielen.

**Auf dem iPhone/mit CarPlay:** Navidrome selbst hat keine eigene App,
funktioniert aber mit jeder Subsonic-kompatiblen App (z. B. play:Sub,
Amperfy) — dort als Server einfach dieselbe Adresse
(`https://<Server-IP>:4443/`) mit deinem Navidrome-Konto eintragen.

---

## Erfolgskontrolle

Ein Titel spielt im Browser oder in der App tatsächlich ab.

---

## Typische Fehler

- **Seite lädt nicht:** Dienst prüfen, siehe
  [Systemübersicht](../01-systemueberblick/systemuebersicht.md) und
  `docs/architecture/NAVIDROME.md` (technische Referenz).
- **Ein Titel fehlt:** Ältere, im iTunes Store vor ca. 2009 gekaufte
  Titel können kopiergeschützt (DRM) sein und lassen sich technisch
  nicht abspielen — betrifft einen Teil des migrierten Altbestands,
  siehe `docs/media/MUSIC_MIGRATION_REPORT.md`.
- **Kein Cover-Bild bei einem Album:** Nicht jede alte Datei hat ein
  eingebettetes Cover — kein Fehler, betrifft einen Teil des
  Altbestands.
- **Playlists aus iTunes fehlen:** Playlists wurden bei der Migration
  (noch) nicht automatisch übernommen — offener Punkt, siehe
  `docs/TODO.md`.

---

## Rückgängig machen

Nichts an den Originaldateien wird durch die Nutzung von Navidrome
verändert — die Musikbibliothek ist read-only eingebunden.

---

## Dienst-Referenz

### Zweck

Musik-Streaming-Server (Subsonic-API-kompatibel) für den migrierten
iTunes-Musikbestand — Ersatz für iTunes/Apple Music als lokale
Bibliothek.

### Architektur und Einordnung

Ein einzelner Container, eingebettete SQLite-Datenbank, liest aus einer
per Symlink deduplizierten Musikbibliothek (`music-merged`, siehe
ADR-0057). Volle Architektur: `docs/architecture/NAVIDROME.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://mnemo-musik.local/` (seit Sprint 025) — alte Adresse `https://192.168.178.10:4443/` funktioniert weiterhin |
| Ports | `:4443` (extern), intern `4533` (nur `127.0.0.1`) |
| Compose-Datei | `compose/medien/navidrome.yml` |
| Containername | `navidrome` |
| Image | `deluan/navidrome` (Digest-gepinnt, siehe Compose-Datei) |
| Netzwerke | `medien-network` |
| Datenverzeichnisse | `Archive/appdata/navidrome/data` |
| Bind Mounts / Volumes | `Archive/media/music-merged` → `/music` (read-only), `Archive/media/music` → `/music-source` (read-only, Symlink-Zielauflösung) |

### Backup und Wiederherstellung

Täglicher Btrfs-Snapshot des `Archive`-Pools deckt die
Navidrome-Datenbank (Playlists, Bewertungen) automatisch ab. Details:
`docs/media/BACKUP_STRATEGY.md`, [Wiederherstellung](../04-betrieb/wiederherstellung.md).

### Benutzerverwaltung

Eigenes Navidrome-Benutzerkonto, beim Ersteinrichten von einem
Administrator angelegt.

### Passwortverwaltung

Zukünftig über [Vaultwarden](vaultwarden.md) verwaltet. Nie im
Klartext in diesem Wiki.

### Nutzungsstatistik

Abgeschaltet. Navidrome meldet sonst einmal am Tag anonyme Zahlen an seine
Entwickler, zum Beispiel die Größe der Sammlung und die Einstellungen. Der
Schalter steht in der Compose-Datei: `ND_ENABLEINSIGHTSCOLLECTOR=false`.

### API-Keys

Kein eigener API-Key im Einsatz. Subsonic-kompatible Apps nutzen
Benutzername/Passwort direkt — Verweis auf Vaultwarden, niemals ein
Wert im Klartext.

### Reverse-Proxy- und TLS-Konfiguration

`mnemo-proxy` terminiert TLS auf `:4443`, reicht an `navidrome:4533`
weiter. Siehe [TLS/Zertifikate](../04-betrieb/tls-zertifikate.md).

### Abhängigkeiten

Keine anderen Container — eigenständiger Dienst mit eingebetteter
Datenbank. `mnemo-proxy` muss laufen, um von außen erreichbar zu sein.

### Healthcheck

Docker-Healthcheck aktiv (`docker ps --filter name=navidrome`).

### Updateprozess

```bash
docker compose -p medien -f compose/medien/navidrome.yml pull
docker compose -p medien -f compose/medien/navidrome.yml up -d
```

### Wartungsaufgaben

Keine regelmäßigen manuellen Aufgaben.

### Troubleshooting

Siehe „Typische Fehler" oben; `docs/architecture/NAVIDROME.md` für
technische Fehlersuche.

### Bekannte Einschränkungen

Playlists aus iTunes nicht automatisch übernommen (s. o.).

---

## Weiterführende Artikel

- [Immich](immich.md) — dasselbe Prinzip für Fotos
- [Jellyfin](jellyfin.md) — dasselbe Prinzip für Filme/Kurse
- [Music Assistant](music-assistant.md) — spielt die Navidrome-Bibliothek auf Lautsprechern im Haus ab (eigener Lesebenutzer)
- `docs/architecture/NAVIDROME.md` — vollständige technische
  Betriebsdokumentation (Konfiguration, Backup, Wiederherstellung)
- `docs/media/TESTMIGRATION_REPORT.md` — Prüfergebnisse der
  Testmigration
- ADR-0057 (Sprint 021, Grundsatzentscheidung Immich/Navidrome)
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
