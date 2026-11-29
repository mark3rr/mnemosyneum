# Jellyfin

Dein Video-Mediaserver — für Filme, Kurse und persönliche Aufnahmen.

---

## Status

**Eingerichtet, mit Inhalten befüllt (Sprint 023).** Die Infrastruktur
läuft seit Sprint 022 (inklusive Hardwarebeschleunigung für flüssiges
Streaming). Wichtig zu wissen: der große alte iTunes-Filme-/Serien-
Bestand ist zu 88 GB mit Apple-Kopierschutz (FairPlay-DRM) versehen und
kann **technisch nicht** in Jellyfin abgespielt werden — das ist keine
fehlende Einrichtung, sondern eine echte Verschlüsselung, für die nur
autorisierte Apple-Geräte den Schlüssel haben. Details und die
vollständige Liste: `docs/architecture/JELLYFIN_MEDIENMIGRATION.md`.

Tatsächlich in Jellyfin verfügbar: 2 Filme ("Waltz with Bashir",
"Helvetica"), eine neue Kurse-Bibliothek (3 Kurse, 74 Lektionen —
zwei Unity-Programmierkurse und ein Regex-Crashkurs, die im alten
Import versehentlich als "Heimvideos"/"Serien" einsortiert waren), und
3 persönliche Aufnahmen.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Bibliotheken aktivieren (dein Teil)

Die Inhalte liegen bereits bereit, aber das Anlegen der Bibliotheken in
der Weboberfläche selbst musst du einmalig selbst tun (Claude meldet
sich nicht mit deinen Zugangsdaten an):

1. `https://<Server-IP>:7443/web/#/dashboard/libraries` öffnen, mit
   deinem Admin-Konto anmelden.
2. "Mediathek hinzufügen" — vier Bibliotheken anlegen:
   - **Filme** → Ordner `/media/movies`
   - **Serien** → Ordner `/media/tv` (aktuell leer, kannst du auch
     später anlegen)
   - **Kurse** → Ordner `/media/courses` (am besten als "Serien"-Typ,
     dann zählt Jellyfin Fortschritt pro Lektion mit)
   - **Heimvideos** → Ordner `/media/home-videos`
3. Kurz warten, bis der Metadaten-Scan durchgelaufen ist.

Genaue Screenshots/Schritte: `docs/architecture/JELLYFIN.md`,
Abschnitt "Benutzerverwaltung / Bibliothekseinrichtung".

---

## Warum fehlen meine alten Filme/Serien?

Fast der komplette alte iTunes-Bestand (11 Filme, 18 Serien, 88 GB) ist
mit Apples FairPlay-Kopierschutz verschlüsselt — das betrifft nur
Käufe aus dem alten iTunes Store, nicht deine eigenen Aufnahmen. Diese
Dateien bleiben unangetastet an ihrem ursprünglichen Ort liegen und
sind weiterhin über die Apple-TV-App (auf einem autorisierten Apple-
Gerät) ansehbar — nur eben nicht über Jellyfin. Es gibt keinen
legitimen Weg, das zu ändern (recherchiert, siehe
`docs/architecture/JELLYFIN_MEDIENMIGRATION.md`, Abschnitt 4) — Claude
umgeht keinen Kopierschutz, auch nicht bei eigenem, rechtmäßig
gekauftem Inhalt. Falls du zu einzelnen Titeln eine eigene DVD/
Blu-ray besitzt, wäre ein eigenes Einlesen dieser Disc rechtlich
unproblematisch — das wäre dann ein Schritt für dich selbst.

---

## Warum getrennt von Immich/Navidrome?

Deine persönlichen Fotos/Videos liegen in **Immich**, deine Musik in
**Navidrome** (beide seit Sprint 021). Jellyfin ist für Filme, Kurse
und ähnliche Video-Inhalte gedacht, die dort nicht hingehören — jeder
Dienst macht eine Sache gut, statt ein Dienst alles gleichzeitig zu
versuchen.

---

## Typische Fehler

- **Bibliothek bleibt leer:** Prüfen, ob du die Bibliotheken schon wie
  oben beschrieben angelegt hast — ein Ordner mit Dateien allein
  erzeugt noch keine Jellyfin-Bibliothek.
- **Ein bestimmter Film/eine Serie fehlt:** Sehr wahrscheinlich der
  DRM-Fall oben, nicht vergessen worden.
- **Video ruckelt:** Hardwarebeschleunigung (NVENC) ist bereits
  konfiguriert; bei Problemen `docs/architecture/JELLYFIN.md`,
  Abschnitt "Häufige Probleme" konsultieren.

---

## Dienst-Referenz

### Zweck

Video-Mediaserver mit Transcoding-Unterstützung für Filme, Kurse und
persönliche Aufnahmen.

### Architektur und Einordnung

Ein Container, Hardware-Transcoding über die Host-GPU (NVENC/NVDEC),
Bibliotheken als deduplizierter Symlink-Baum auf einen
Sprint-021-iTunes-Import. Volle Architektur:
`docs/architecture/JELLYFIN.md`, Migrationsdetails/DRM-Befund:
`docs/architecture/JELLYFIN_MEDIENMIGRATION.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://mnemo-video.local/` (seit Sprint 025) — alte Adresse `https://192.168.178.10:7443/` funktioniert weiterhin |
| Ports | `:7443` (extern), intern `8096` (nur `127.0.0.1`) |
| Compose-Datei | `compose/medien/jellyfin.yml` |
| Containername | `jellyfin` |
| Image | `jellyfin/jellyfin:latest` |
| Netzwerke | `medien-network` |
| Datenverzeichnisse | `Archive/appdata/jellyfin/{config,cache}` |
| Bind Mounts / Volumes | `Archive/media/{movies,tv,courses,home-videos}` (read-only) + `Archive/media/music/iTunes21012015` → `/video-source` (read-only, Symlink-Zielauflösung) |

### Backup und Wiederherstellung

Täglicher Btrfs-Snapshot deckt `appdata/jellyfin/config` (Konten,
Bibliothekskonfiguration) automatisch ab. Symlink-Bäume sind aus dem
Quellimport jederzeit neu erzeugbar
(`scripts/build-jellyfin-library-tree.py`). Details:
`docs/architecture/JELLYFIN.md`, Abschnitt „Wiederherstellung".

### Benutzerverwaltung

Admin-Konto vom Nutzer selbst über den Ersteinrichtungs-Assistenten
angelegt — Claude meldet sich nie mit Nutzeranmeldedaten an.

### Passwortverwaltung

Zukünftig über [Vaultwarden](vaultwarden.md) verwaltet. Nie im
Klartext in diesem Wiki.

### API-Keys

Kein API-Key für den Normalbetrieb nötig (Web-UI-Login genügt).

### Reverse-Proxy- und TLS-Konfiguration

`mnemo-proxy` terminiert TLS auf `:7443`, reicht an `jellyfin:8096`
weiter. Siehe [TLS/Zertifikate](../04-betrieb/tls-zertifikate.md).

### Abhängigkeiten

Host-GPU (NVIDIA GTX 1660) für Hardware-Transcoding. `mnemo-proxy`
muss laufen, um von außen erreichbar zu sein.

### Healthcheck

Docker-Healthcheck aktiv (`docker ps --filter name=jellyfin`).

### Updateprozess

```bash
docker compose -p medien -f compose/medien/jellyfin.yml pull
docker compose -p medien -f compose/medien/jellyfin.yml up -d
```

Nach einem NVIDIA-Treiber-Update: CDI-Spec neu generieren, siehe
`docs/architecture/JELLYFIN.md`.

### Wartungsaufgaben

Vier Bibliotheken (Filme/Serien/Kurse/Heimvideos) müssen einmalig in
der Weboberfläche angelegt werden — siehe Abschnitt oben.

### Troubleshooting

Siehe „Typische Fehler" oben; `docs/architecture/JELLYFIN.md` für
technische Fehlersuche (inkl. DRM-Erkennung, NVENC-Diagnose).

### Bekannte Einschränkungen

88,2 GB des ursprünglichen Filme-/Serienbestands sind FairPlay-DRM-
geschützt und nicht abspielbar (s. o.). „Serien"-Bibliothek aktuell
ohne Inhalt.

---

## Weiterführende Artikel

- `docs/architecture/JELLYFIN.md` — vollständige technische
  Betriebsdokumentation
- `docs/architecture/JELLYFIN_MEDIENMIGRATION.md` — vollständiges
  Inventar, DRM-Befund, Kategorisierung
- [Vaultwarden](vaultwarden.md) — ebenfalls neu in Sprint 022
- [Immich](immich.md), [Navidrome](navidrome.md) — für Fotos/Musik
- ADR-0058 (Sprint-022-Infrastruktur), ADR-0059 (Sprint-023-Medienmigration)
- `docs/architecture/SPRINT-022-ABSCHLUSSBERICHT.md`,
  `docs/architecture/SPRINT-023-ABSCHLUSSBERICHT.md`
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
