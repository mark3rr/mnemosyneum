# Backups

🇬🇧 [English](../../en/wiki/04-betrieb/backups.md) · 🇩🇪 **Deutsch**

Das [Installationspaket](installationspaket.md) enthält **keine
eingerichteten Backup-Jobs oder Verbindungen**. Öffne im Dashboard
**Backup → Jobs**. Eine leere Liste bedeutet, dass der Backup-Manager
auf diesem Server noch keine Aufträge hat.

---

## Ziel

Prüfe, welche Daten deine Sicherungen abdecken. Stelle anschließend
eine Kopie in einem getrennten Ordner wieder her und vergleiche sie
mit dem Original.

---

## Voraussetzungen

Für den Backup-Manager brauchst du Zugriff auf das Dashboard und den
API-Schlüssel der Job API. Prüfe vor dem ersten Lauf, ob das vorgesehene
Laufwerk eingebunden ist und genug freien Platz hat. Für persönliche
Daten brauchst du einen Zielordner mit entsprechend eingeschränktem Zugriff.

---

## Schritt-für-Schritt-Anleitung

1. **Git-Stand prüfen.** Wenn du Git nutzt, enthält ein Commit die
   dafür ausgewählten Dateien. Lokale Änderungen und ignorierte Dateien
   brauchen eine eigene Sicherung. Bewahre eine Kopie des Repositorys
   außerhalb des Servers geschützt auf. Das öffentliche Repository
   enthält den bereinigten Paketinhalt, keine persönliche Sicherung.
2. **Das Entwicklungsrepository erfasst unter anderem**
   - alle Wissensquellen (`knowledge/sources/`)
   - alle Themen (`knowledge/topics/`)
   - alle Curator-Registrierungen (`knowledge/curators/`)
   - öffentliche Wissensobjekte (`knowledge/<sammlung>/`). Für private
     Objekte und importierte Gespräche brauchst du einen eigenen
     Sicherungsauftrag (ADR-0140).
   - alle exportierten Automatisierungs-Abläufe (`workflows/`)
   - die gesamte Dokumentation, einschließlich dieses Wikis
   - der größte Teil der Home-Assistant-Konfiguration
3. **Tägliche Btrfs-Snapshots.** Bei eingerichteten Btrfs-Datenpools
   erstellt `mnemosyneum-media-snapshot.timer` täglich schreibgeschützte
   Snapshots von `Archive` und `Private`. Sie erfassen auch die Daten
   unter `Archive/appdata/`. Prüfe für Datenbanken zusätzlich das
   Wiederherstellungsverfahren des jeweiligen Dienstes.
4. **Prüfe den Schutz dieser Daten gesondert.** Er hängt von deinen
   Speicherorten und Aufträgen ab.
   - heruntergeladene KI-Modelle (Ollama) — lassen sich jederzeit erneut
     herunterladen, siehe [Ollama](../02-dienste/ollama.md)
   - der Inhalt der Qdrant-Datenbank — baut sich vollständig aus den
     Wissensobjekten neu auf (seit Sprint 020 verifiziert
     funktionsfähig, siehe [Wissensobjekte](../03-wissenssystem/wissensobjekte.md)
     und [Qdrant](../02-dienste/qdrant.md))
   - n8n-eigene Zugangsdaten und der Verlauf bisheriger Automatisierungsläufe
   - dein Open-WebUI-Konto und der Chatverlauf
   - Home-Assistant-Zugangsdaten (`secrets.yaml`) und der interne
     Verlaufsspeicher (`.storage/`)
   - **die TLS-Zertifizierungsstelle des Reverse Proxy** — bei Verlust
     erzeugt sich diese automatisch neu, jedes Gerät muss dann neu
     vertrauen, siehe [TLS/Zertifikate](tls-zertifikate.md)
   - **eigene Dateien auf den Freigaben**. Prüfe, welche Ordner die
     Snapshots einschließen. Gegen den Verlust des ganzen Systems hilft
     eine zusätzliche, räumlich getrennte Sicherung.
5. **Ausnahme mit eigenem, engem Sicherungs-Mechanismus:** Die
   Zigbee-Funknetz-Sicherungsdatei (`coordinator_backup.json`) wird nach
   jedem Neustart des Zigbee-Dienstes manuell mit Git synchronisiert — das
   ist der einzige Fall, in dem eine sonst ausgeschlossene Laufzeit-Datei
   regelmäßig doch eingecheckt wird.
6. **Wartungs-Backup vor größeren Eingriffen.** Sichere vor einer
   riskanten Änderung die betroffenen Daten, die Konfiguration und die
   Programmversionen. Prüfe die Sicherung und bewahre sie für den
   Rückweg auf (`developer-kit/OPERATIONS.md`). Für Home
   Assistant ist das Kalt-Backup-Verfahren im Artikel
   [Home Assistant](../02-dienste/home-assistant.md) als Kommando
   dokumentiert.

---

## Sicherungen im Backup-Manager einrichten

Öffne **Dashboard → Backup** (`/backup`).

**1. Verbindungen → Neue Verbindung.** Wähle SFTP, FTP, FTPS, WebDAV,
S3-kompatiblen Speicher, einen lokalen Ordner, eine USB-Platte oder einen
anderen rclone-Typ. **Speichern & testen** prüft die Verbindung und zeigt
die Ordner am Ziel. Der erste SFTP-Test speichert den SSH-Host-Key.
Spätere Läufe scheitern, wenn der Server einen anderen Schlüssel meldet.

**2. Jobs → Neuer Job.** Wähle die Richtung.

- **Holen** (Verbindung → Mnemosyneum), z. B. deine Website. Ziel standardmäßig
  `Archive/backups/<job>/aktuell/` (liegt damit auch im täglichen
  Btrfs-Snapshot). Optional **MySQL-Dump per SSH** vor jedem Lauf
  (`datenbank/<db>-<zeit>.sql.gz`) – geht nur, wenn der Hoster echte
  SSH-Befehle erlaubt, nicht nur SFTP.
- **Senden** (Mnemosyneum → Verbindung): beliebige Quellordner plus
  Schnellauswahl, z. B. **Git-Repository als Bundle** (komplette
  Historie, schließt die Lücke „Repo existiert nur auf dem Server“),
  Konfiguration, Home Assistant, App-Daten, private Dateien. Optional
  **verschlüsselt** (rclone crypt: Inhalte und Dateinamen, der Hoster
  sieht nur Datensalat).

**Ordner wählen und anlegen:** Bei Zielordnern (lokal beim Holen, auf
der Verbindung beim Senden und beim Veröffentlichen) öffnet
„Durchsuchen" eine Ordnerliste. Mit **„＋ Neuer Ordner hier"** legst du
im gerade geöffneten Ordner einen Unterordner an und bist danach direkt
darin -- dann „✓ diesen Ordner wählen". Lokal geht das nur innerhalb der
erlaubten Bereiche (Archive, Private, Public).

**3. Modus und Aufbewahrung auswählen.**

| Einstellung | Wirkung am Ziel |
|---|---|
| Nur hinzufügen (`copy`) | Behält zusätzliche Dateien. Eine geänderte Datei kann die gleichnamige Kopie ersetzen. |
| Spiegeln (`sync`) | Entfernt aus `aktuell/` auch Dateien, die an der Quelle fehlen. Verwende einen eigenen Zielordner je Job. |
| Versionierung | Bewahrt ersetzte oder gelöschte Dateien unter `versionen/<zeit>/` für die eingestellte Anzahl Tage auf. |

Bei `--size-only` zählt allein die Dateigröße. Inhaltsänderungen bei
gleicher Größe können unentdeckt bleiben.

**4. Erst testen, dann den Zeitplan einschalten.** Lass **Aktiv** zunächst
aus und wähle **Speichern → Probelauf → Protokoll & mehr**. Der Probelauf
schreibt ein Protokoll und aktualisiert den Status. Er erstellt keine
Sicherung. Prüfe Quelle, Ziel und geplante Löschungen. Wähle dann **Jetzt
ausführen**. Kontrolliere **letzter Erfolg** und teste die Wiederherstellung.
Wähle erst danach **Bearbeiten → Zeitplan → Aktiv → Speichern**.
Der Zeitgeber kann einen bereits fälligen Lauf beim nächsten Durchgang nachholen.

### Wiederherstellung prüfen

1. Wähle einen neuen, leeren Ordner in einem erlaubten Bereich außerhalb
   der Quelle und des Sicherungsziels. Beschränke den Zugriff bei privaten Daten.
2. Bei **Senden** öffne **Protokoll & mehr → Wiederherstellen**.
   **Aktueller Stand** holt die ganze aktuelle Kopie. Eine datierte Version
   enthält nur Dateien, die dieser Lauf ersetzt oder gelöscht hat.
   Gib den Zielordner an und wähle **Wiederherstellen**. Prüfe danach
   **Protokoll der Wiederherstellung**. Der Backup-Manager lehnt einen
   bereits gefüllten Zielordner ab.
3. Bei **Holen** liegt die Kopie schon lokal. Kopiere zum Test ausgewählte
   Dateien aus `aktuell/` in den leeren Ordner.
4. Öffne die zurückgeholten Dateien und vergleiche für unveränderte
   Originale die SHA-256-Prüfsummen. Behalte die Originale, bis du das
   Ergebnis geprüft hast.


### ⚠️ Der Schlüssel verschlüsselter Jobs

Ohne ihn ist das externe Backup wertlos – und er liegt sonst nur auf
diesem Server. Die Seite zeigt deshalb so lange eine Warnung, bis du
„Schlüssel anzeigen“ → in **Vaultwarden** abgelegt → bestätigt hast.

### Notfall: Wiederherstellen ohne Mnemosyneum

Auf einem beliebigen Rechner mit [rclone](https://rclone.org/downloads/)
(die Werte stehen in der Vaultwarden-Notiz):

```bash
export RCLONE_CONFIG_ZIEL_TYPE=sftp RCLONE_CONFIG_ZIEL_HOST=<host> \
       RCLONE_CONFIG_ZIEL_USER=<benutzer> \
       RCLONE_CONFIG_ZIEL_PASS=$(rclone obscure '<sftp-passwort>')
export RCLONE_CONFIG_TRESOR_TYPE=crypt \
       RCLONE_CONFIG_TRESOR_REMOTE=ZIEL:<remote aus der Notiz> \
       RCLONE_CONFIG_TRESOR_PASSWORD=$(rclone obscure '<password>') \
       RCLONE_CONFIG_TRESOR_PASSWORD2=$(rclone obscure '<password2>')
rclone lsf TRESOR:aktuell/                       # Inhalt ansehen
rclone copy TRESOR:aktuell/ ./wiederhergestellt  # alles holen
git clone ./wiederhergestellt/git-repository/mnemosyneum.bundle Mnemosyneum
```

(Bei `filename_encryption: off` zusätzlich
`RCLONE_CONFIG_TRESOR_FILENAME_ENCRYPTION=off` setzen.) Real getestet:
Entschlüsseln nur mit diesen Angaben, ohne den Backup-Manager.

### Technik in Kürze

`scripts/jobs/backup_manager.py` (Logik + Kommandozeile:
`python3 scripts/jobs/backup_manager.py list|run <job> [--dry-run]|due|test <verbindung>|restore …`),
Endpunkte `/v1/backup/*` in der Job API. Konfiguration in
`config/mnemo/backup/`. Halte lokale Verbindungen, persönliche Pfade,
Protokolle und den Ordner `secrets/` aus Veröffentlichungen heraus.
Die Zeitpläne prüft `mnemosyneum-backup-scheduler.timer` ungefähr alle
fünf Minuten. Jeder über die Weboberfläche gestartete Lauf
ist eine eigene `mnemo-backup-*`-systemd-Unit (läuft weiter, auch wenn
der Browser zu ist). Status/Protokolle: `generated/backup/`. Siehe
ADR-0079.

---

## iCloud als Quelle (seit 2026-11-06)

iCloud-Fotos und iCloud Drive lassen sich ohne Mac automatisch aufs
Mnemosyneum holen -- einseitig, in der iCloud wird nichts verändert.
Anleitung: [iCloud-Fotos und iCloud Drive holen](icloud-sync.md).

---

## Seiten veröffentlichen: kleine Websites direkt auf den Webspace (seit 2026-11-04)

Gleiche Seite (`/backup`), oberster Abschnitt **„Seiten veröffentlichen"**.
Anders als ein Backup-Job landen die Dateien hier **direkt** im
Zielordner (kein `aktuell/`-Unterordner, keine Verschlüsselung) -- genau
so, wie der Webserver sie ausliefern soll.

1. **Neue Seite:** Name, Verbindung (z. B. SFTP zum Webspace),
   Zielordner (z. B. `html/hochzeit`, per „Durchsuchen"), Quelle:
   - **Upload vom Handy** -- eine ZIP-Datei (wird entpackt; liegt alles in
     einem einzigen Oberordner, wird dieser automatisch weggelassen) und/
     oder einzelne Dateien. Mehrere Dateien eines Vorgangs ergeben einen
     neuen Stand; die letzten 3 Stände bleiben auf dem Server.
   - **Ordner auf dem Mnemosyneum** -- z. B. eine Seite, die im Repo oder
     unter `Private/` entsteht.
2. **Modus:** „Hochladen & überschreiben" (Standard, am Webspace wird
   nichts gelöscht) oder „Spiegeln" (löscht am Webspace, was in der
   Quelle fehlt; nur mit Zielordner, nie im Startordner des Webspace).
3. **Vorschau:** zeigt neue, geänderte und (beim Spiegeln) zu löschende
   Dateien, bevor etwas passiert.
4. **Jetzt veröffentlichen:** vorher wird der komplette bisherige
   Zielordner auf den Server gesichert (bis 500 MB,
   `publish_backup_limit_mb` in `config/mnemo/backup/settings.json`),
   dann hochgeladen; Protokoll live auf der Seite.
5. **Rückgängig:** stellt exakt den Stand vor der letzten
   Veröffentlichung wieder her (die letzten 5 Sicherungen bleiben).

Hinweis FTP/FTPS: diese Verbindungen liefern keine Prüfsummen -- eine
geänderte Datei gleicher Größe kann als „unverändert" gelten; dann
„Alle Dateien neu hochladen" anhaken.

Technisch: `scripts/jobs/publish_manager.py` (nutzt Verbindungen und
rclone-Ansteuerung von `backup_manager.py`), Endpunkte
`/v1/backup/sites/*` (Upload als Rohdaten mit `X-Filename`/
`X-Upload-Session`, vom Rate-Limit ausgenommen), Seiten in
`config/mnemo/backup/sites.json` (Git), Uploads/Sicherungen unter
`generated/publish/<seite>/` (nicht in Git). Siehe ADR-0081.

### Benachrichtigung bei Fehlern (seit 2026-11-11)

Schlägt ein Backup-Lauf fehl, schickt das Mnemosyneum eine
Push-Mitteilung „Backup fehlgeschlagen" mit Job-Name und Fehlertext an
alle angemeldeten Geräte; ein Tipp darauf öffnet die Backup-Seite.
Einrichten: [Mnemosyneum-App auf dem iPhone](../00-einstieg/mnemosyneum-app.md),
Abschnitt „Mitteilungen einschalten".

## Erfolgskontrolle

Prüfe in **Backup → Jobs** die Zeitangaben **letzter Erfolg** und
**nächster**. **Probelauf OK** bestätigt nur die Vorschau. Erst ein
erfolgreicher echter Lauf aktualisiert **letzter Erfolg**. Wiederhole
die Wiederherstellungsprobe nach Änderungen an Quelle oder Ziel.

---

## Typische Fehler

- **Ein OMV-Datenträger ist nicht eingebunden.** Prüfe in OpenMediaVault
  die beteiligten Laufwerke. Für lokale OMV-Pfade unter
  `/srv/dev-disk-by-uuid-…` bricht der Backup-Manager vor der Übertragung
  ab, wenn der Datenträger fehlt. Starte den Job nach dem Einbinden erneut.
  Für eine Wiederherstellung brauchst du den Sicherungsdatenträger und
  das gewählte Ziel. Das ursprüngliche Quelllaufwerk darf fehlen.
- **Annahme, "es ist doch alles in Git" heißt "es ist alles gesichert":**
  Nur zutreffend für die in Schritt 2 gelistete Daten. Zugangsdaten, KI-
  Modelle und Datenbankinhalte fallen bewusst nicht darunter.
- **Der Server selbst ist der einzige Ort, an dem das Git-Repository
  existiert:** Dann ist auch die "gesicherte" Hälfte bei einem
  Hardware-Totalausfall weg. Ein Git-Repository sichert nur gegen
  versehentliche Änderungen/Löschungen, nicht gegen den Verlust der
  gesamten Festplatte, solange es keine Kopie außerhalb des Servers gibt.

---

## Rückgängig machen

Öffne beim Job **Bearbeiten**, entferne den Haken bei **Aktiv** und
wähle **Speichern**. Damit pausieren künftige Zeitplanläufe. Vorhandene
Kopien bleiben erhalten. Einen laufenden Auftrag kannst du über
**Abbrechen** anhalten.

---

## Dienst-Referenz

### Zweck

Git verwaltet Projektstände. Btrfs-Snapshots halten frühere Dateistände
fest. Der Backup-Manager erstellt zusätzliche Kopien nach Zeitplan.

### Architektur und Einordnung

Siehe Schritte 1–5 oben für die vollständige Aufteilung. Volle
technische Details: `docs/media/BACKUP_STRATEGY.md`,
`docs/architecture/DISASTER-RECOVERY.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| Mechanismus 1 | Git (Konfiguration, Dokumentation, Wissenssystem) |
| Mechanismus 2 | `mnemosyneum-media-snapshot.timer` (täglich, Btrfs-Snapshots von `Archive`/`Private`) |
| Mechanismus 3 | `mnemosyneum-backup-scheduler.timer` (fällige Aufträge im Backup-Manager) |
| Compose-Datei | Entfällt — kein Docker-Dienst, systemd-Timer |
| Skript | `scripts/btrfs-snapshot.sh` |
| Timer-Unit | `services/system/backup/mnemosyneum-media-snapshot.{service,timer}` |

### Backup und Wiederherstellung

Siehe [Wiederherstellung](wiederherstellung.md) für den umgekehrten
Weg (aus dem Vorhandenen wieder einen laufenden Server bekommen).

### Benutzerverwaltung / Passwortverwaltung / API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Entfällt.

### Abhängigkeiten

Btrfs-RAID1-Pools müssen funktionsfähig sein (Snapshot-Mechanismus
selbst nutzt Btrfs-Bordmittel, kein separater Dienst).

### Healthcheck

Prüfe die Zeitgeber mit `systemctl status mnemosyneum-media-snapshot.timer`
und `systemctl status mnemosyneum-backup-scheduler.timer`. Ein aktiver
Zeitgeber allein belegt keinen erfolgreichen Sicherungslauf.

### Updateprozess

Entfällt — Shell-Skript, kein Container-Image.

### Wartungsaufgaben

Gelegentlich prüfen, dass der Timer noch läuft und Snapshots tatsächlich
entstehen (`btrfs subvolume list`).

### Troubleshooting

Siehe „Typische Fehler" oben.

### Bekannte Einschränkungen

Lokale Kopien am selben Standort sind bei Brand oder Diebstahl gemeinsam
gefährdet. Richte dafür eine verschlüsselte Kopie außer Haus ein.

---

## Weiterführende Artikel

- [Wiederherstellung](wiederherstellung.md) — wie du aus dem Vorhandenen
  wieder einen laufenden Server bekommst
- [Storage](../01-systemueberblick/storage.md) — die gesicherten
  Datenpools im Detail
- [Docker](../01-systemueberblick/docker.md)
- [Glossar](../05-referenz/glossar.md) — Begriff "Repository"
- `docs/media/BACKUP_STRATEGY.md`, `docs/architecture/DISASTER-RECOVERY.md`
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
