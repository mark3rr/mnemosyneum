# Backups

Was von deinem Mnemosyneum aktuell gesichert ist — und was (noch) nicht.

---

## Ziel

Nach diesem Artikel weißt du genau, welche Daten bei einem Ausfall des
Servers verloren wären und welche nicht.

---

## Voraussetzungen

Keine besonderen Voraussetzungen.

---

## Schritt-für-Schritt-Anleitung

1. **Die wichtigste Sicherung ist Git.** Das gesamte Projektverzeichnis
   `/Mnemosyneum` ist ein Git-Repository — jede Änderung an
   Dokumentation, Konfiguration, Wissensquellen, Themen und
   Wissensobjekten wird als eigener, nachvollziehbarer Stand
   gespeichert. Solange dieses Repository auch außerhalb des Servers
   existiert (z. B. auf GitHub oder einem anderen Rechner gespiegelt),
   sind diese Daten bei einem Totalausfall des Servers **nicht** weg.
2. **Was konkret durch Git gesichert ist:**
   - alle Wissensquellen (`knowledge/sources/`)
   - alle Themen (`knowledge/topics/`)
   - alle Curator-Registrierungen (`knowledge/curators/`)
   - alle öffentlichen Wissensobjekte (`knowledge/<sammlung>/`).
     **Nicht** in Git sind seit 1.12.2026 die privaten und persönlichen
     (Gesundheit, Befunde, importierte Chats, Claude-Sitzungen, ADR-0140).
     Sie sichert der vorbereitete Job „Wissen und eigene Gespräche
     sichern“ (Punkt 3a).
   - alle exportierten Automatisierungs-Abläufe (`workflows/`)
   - die gesamte Dokumentation, einschließlich dieses Wikis
   - der größte Teil der Home-Assistant-Konfiguration
3. **Zweite Sicherungsebene seit Sprint 021: tägliche Btrfs-Snapshots.**
   (Dazu kommt eine zweite Kopie von Fotos und Musik auf den
   Private-SSDs, unter `Private/backup-archive-media/{photos,music}/aktuell/`.
   Sie ist vom 20.07.2026; der Abgleich ist vorbereitet, siehe Punkt 3a.)
   `mnemosyneum-media-snapshot.timer` erstellt täglich einen
   schreibgeschützten Snapshot der gesamten `Archive`- und
   `Private`-Datenpools — deckt damit automatisch **alle**
   `Archive/appdata/`-Verzeichnisse mit ab, also die Datenbanken von
   Immich, Navidrome, Jellyfin und Vaultwarden, ohne dass für jeden
   Dienst einzeln ein Backup eingerichtet werden musste. Details:
   [Storage](../01-systemueberblick/storage.md),
   `docs/media/BACKUP_STRATEGY.md`.
3a. **Vorbereitet, noch ausgeschaltet (Stand 2.12.2026):** Auf der Seite
   Backup stehen drei Jobs bereit. Zum Einschalten den Job öffnen,
   **Aktiv** ankreuzen, speichern.
   - **Zweitkopie photos aktualisieren** (täglich 02:30) und **Zweitkopie
     music aktualisieren** (02:45): holen neue Dateien aus
     `Archive/media/` in die Zweitkopie, **nur hinzufügen**, es wird nie
     gelöscht. Vergleich nach Dateigröße (`--size-only`), weil die
     Zeitstempel der Juli-Kopie nicht übereinstimmen. Probelauf: Musik
     vollständig, bei den Fotos fehlen 6.634 Dateien (2,7 GB).
   - **Wissen und eigene Gespräche sichern** (täglich 03:15): spiegelt
     `knowledge/` und `docs/externe-quellen/` nach
     `Private/backup-mnemosyneum-wissen/`, ersetzte und gelöschte Dateien
     bleiben 30 Tage unter `versionen/`. Damit bekommen sie auch die
     Snapshots der Private-Platte.
   - **Noch offen:** eine verschlüsselte Kopie außer Haus. Dafür fehlt
     noch ein Ziel (Webspace, Cloud-Speicher).
4. **Was aktuell NICHT gesichert ist** (weder Git noch Snapshot,
   bewusst oder weil es sich automatisch nachbilden lässt):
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
   - **deine eigenen Dateien auf den `Private`-/`Public`-/`Archive`-
     Freigaben** (Fotos, Dokumente, alles, was du selbst dorthin
     kopierst) — der tägliche Snapshot (Punkt 3) schützt vor
     versehentlichem Löschen/Verändern, aber **nicht** vor einem
     Totalausfall beider Festplatten eines RAID1-Paars gleichzeitig
     oder einem Diebstahl/Brand — dafür wäre eine externe Kopie nötig,
     die aktuell nicht existiert. Details:
     `docs/architecture/PLATFORM_ARCHITECTURE_REVIEW.md` (Sprint 020).
5. **Ausnahme mit eigenem, engem Sicherungs-Mechanismus:** Die
   Zigbee-Funknetz-Sicherungsdatei (`coordinator_backup.json`) wird nach
   jedem Neustart des Zigbee-Dienstes manuell mit Git synchronisiert — das
   ist der einzige Fall, in dem eine sonst ausgeschlossene Laufzeit-Datei
   regelmäßig doch eingecheckt wird.
6. **Einmaliges Wartungs-Backup vor größeren Eingriffen.** Vor dem
   Sprint-031-Update wurde ein vollständiges Sicherungspaket angelegt
   (`/root/sprint031-backup-20260903-192111/`): ein portables
   `git bundle` des kompletten Repos (auch ohne Server-Zugang lesbar),
   ein kalter Tar der Home-Assistant-Konfiguration inkl. Verlaufsspeicher,
   ein Datenbank-Dump von Immich, sowie die genauen Programm-Versionen
   für einen exakten Rollback. Solche Pakete entstehen vor jeder
   riskanten Änderung und werden als Rollback-Netz eine Weile behalten,
   nicht sofort gelöscht (`developer-kit/OPERATIONS.md`). Für Home
   Assistant ist das Kalt-Backup-Verfahren im Artikel
   [Home Assistant](../02-dienste/home-assistant.md) als Kommando
   dokumentiert.

---

## Backup-Manager: Webspace sichern & externe Kopie (seit 2026-11-04)

Weboberfläche für beliebige Sicherungen nach außen und von außen:

- <https://mnemo-knowledge.local/backup> (im WLAN)
- <https://mnemo-knowledge.fritz.box/backup> (über VPN)
- <https://mnemosyneum.fritz.box:9443/backup> (Portadresse)

Gleicher API-Schlüssel wie die [Job API](../01-systemueberblick/job-api.md).
Alles ist optional und frei kombinierbar:

**1. Verbindung anlegen** – SFTP, FTP, FTPS, WebDAV (z. B. Nextcloud),
S3-kompatibel, lokaler Ordner/USB-Platte oder jeder andere rclone-Typ.
„Speichern & testen“ prüft sofort und zeigt die Ordner am Ziel. Bei SFTP
wird beim ersten Test der **SSH-Host-Key gespeichert**; meldet sich der
Server später mit einem anderen Schlüssel, schlägt jeder Lauf fehl, statt
Daten an einen falschen Server zu schicken.

**2. Job anlegen**, Richtung wählen:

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

Bausteine je Job: **Spiegeln** oder **nur hinzufügen**, **Versionierung**
(ersetzte/gelöschte Dateien landen in `versionen/<zeit>/`, Aufbewahrung in
Tagen), Ausschlussmuster, Bandbreitenlimit, **Zeitplan** (manuell,
stündlich, täglich, wöchentlich, monatlich). „Probelauf“ zeigt, was
passieren würde, ohne etwas zu ändern. Pro Job: Status, nächster Lauf,
Live-Protokoll, Abbrechen.

**3. Wiederherstellen** (Sende-Jobs): Job → „Protokoll & mehr“ →
aktuellen Stand oder eine Version in einen *neuen, leeren* Ordner
zurückholen (standardmäßig `Archive/backups/_wiederherstellung/`).
Es wird nie etwas überschrieben.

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
`config/mnemo/backup/` (Verbindungen, Jobs, Host-Keys in Git; Passwörter
und Schlüssel in `secrets/`, **nicht** in Git). Zeitpläne prüft
`mnemosyneum-backup-scheduler.timer` alle 5 Minuten; jeder manuelle Lauf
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

```
git -C /Mnemosyneum status
git -C /Mnemosyneum log -1
```
zeigt einen sauberen, aktuellen Stand — und du weißt, ob dieser Stand
auch außerhalb des Servers vorliegt (z. B. auf GitHub gespiegelt).

---

## Typische Fehler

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

Entfällt — dieser Artikel beschreibt nur den aktuellen Stand, er
verändert nichts.

---

## Dienst-Referenz

### Zweck

Übergreifende Sicherungsstrategie — kein einzelner Dienst, sondern
zwei Mechanismen (Git + Btrfs-Snapshots), die zusammen den Großteil
der Plattform abdecken.

### Architektur und Einordnung

Siehe Schritte 1–5 oben für die vollständige Aufteilung. Volle
technische Details: `docs/media/BACKUP_STRATEGY.md`,
`docs/architecture/DISASTER-RECOVERY.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| Mechanismus 1 | Git (Konfiguration, Dokumentation, Wissenssystem) |
| Mechanismus 2 | `mnemosyneum-media-snapshot.timer` (täglich, Btrfs-Snapshots von `Archive`/`Private`) |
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

Timer-Status: `systemctl status mnemosyneum-media-snapshot.timer`.

### Updateprozess

Entfällt — Shell-Skript, kein Container-Image.

### Wartungsaufgaben

Gelegentlich prüfen, dass der Timer noch läuft und Snapshots tatsächlich
entstehen (`btrfs subvolume list`).

### Troubleshooting

Siehe „Typische Fehler" oben.

### Bekannte Einschränkungen

Keine externe Kopie (Offsite-Backup) für die Datenpools — siehe Punkt 4
oben.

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

**Hinweis:** Eine vollständige, verbindliche Sicherungsstrategie für die
in Schritt 4 genannten, aktuell ungesicherten Daten ist ein offener,
bereits dokumentierter Punkt in der Entwicklerdokumentation
(`docs/TODO.md`) — dieses Wiki beschreibt den heutigen Stand, nicht das
Ziel.
