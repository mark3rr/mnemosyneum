# Backups

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/backups.md)

What of your Mnemosyneum is currently backed up – and what (not yet).

---

## Goal

After this article you know exactly which data would be lost if the server failed
and which wouldn't.

---

## Requirements

None.

---

## Step by step

1. **The most important backup is Git.** The whole project directory
   `/Mnemosyneum` is a Git repository – every change to documentation,
   configuration, knowledge sources, topics and knowledge objects is stored as its
   own traceable state. As long as this repository also exists outside the server
   (e.g. mirrored to another machine or an encrypted backup target), this data is
   **not** lost if the server fails completely.
2. **What exactly Git backs up:**
   - all knowledge sources (`knowledge/sources/`)
   - all topics (`knowledge/topics/`)
   - all curator registrations (`knowledge/curators/`)
   - all public knowledge objects (`knowledge/<collection>/`). Private and
     personal ones (health, findings, imported chats, Claude sessions) are **not**
     in Git since 2026-12-01 (ADR-0140); a backup job covers them (item 3a).
   - all exported automation flows (`workflows/`)
   - the whole documentation, including this wiki
   - most of the Home Assistant configuration
3. **Second layer: daily Btrfs snapshots** (if the data disks use Btrfs).
   `mnemosyneum-media-snapshot.timer` creates a daily read-only snapshot of the
   whole `Archive` and `Private` data pools – thereby automatically covering
   **all** `Archive/appdata/` directories, i.e. the databases of Immich, Navidrome,
   Jellyfin and Vaultwarden, without a separate backup per service. (On non-Btrfs
   disks the installer skips this timer.)
3a. **Prepared, still switched off:** the Backup page has ready-made jobs; to
   enable one, open it, tick **Active**, save.
   - **Refresh second copy photos / music** (daily): fetch new files from
     `Archive/media/` into the second copy under
     `Private/backup-archive-media/<folder>/aktuell/`, **add only**, compared by
     file size (`--size-only`).
   - **Back up knowledge and own conversations** (daily): mirrors `knowledge/`
     and `docs/externe-quellen/` to the private disk, replaced/deleted files kept
     30 days under `versionen/`.
   - **Still open:** an encrypted off-site copy (needs a target).
4. **What is currently NOT backed up** (neither Git nor snapshot, deliberately or
   because it can be recreated):
   - downloaded AI models (Ollama) – can be downloaded again any time, see
     [Ollama](../02-dienste/ollama.md)
   - the content of the Qdrant database – rebuilds completely from the knowledge
     objects (see [Knowledge objects](../03-wissenssystem/wissensobjekte.md) and
     [Qdrant](../02-dienste/qdrant.md))
   - n8n's own credentials and the history of past automation runs
   - your Open WebUI account and chat history
   - Home Assistant credentials (`secrets.yaml`) and the internal history store
     (`.storage/`)
   - **the reverse proxy's TLS certificate authority** – if lost, it regenerates
     automatically and every device must trust it again, see
     [TLS/certificates](tls-zertifikate.md)
   - **your own files on the `Private`/`Public`/`Archive` shares** – the daily
     snapshot (point 3) protects against accidental deletion/changes, but **not**
     against the loss of both disks of a RAID1 pair at once or theft/fire – that
     needs an external copy (see "Backup manager" below).
5. **Exception with its own narrow mechanism:** the Zigbee network backup file
   (`coordinator_backup.json`) is synced to Git manually after each restart of the
   Zigbee service – the only case where an otherwise excluded runtime file is
   checked in regularly.
6. **One-off maintenance backup before larger changes.** Before risky changes a
   full backup package is created: a portable `git bundle` of the complete repo
   (readable even without server access), a cold tar of the Home Assistant
   configuration including the history store, a database dump of Immich, and the
   exact program versions for an exact rollback. For Home Assistant the cold backup
   procedure is documented as a command in [Home Assistant](../02-dienste/home-assistant.md).

---

## Backup manager: backing up a web space & external copies

Web interface for any backups to and from the outside:

- `https://mnemo-knowledge.local/backup` (on Wi-Fi)
- your VPN name for the same service
- `https://<server-ip>:9443/backup` (port address)

Same API key as the Job API. Everything is optional and freely combinable:

**1. Create a connection** – SFTP, FTP, FTPS, WebDAV (e.g. Nextcloud),
S3-compatible, a local folder/USB disk or any other rclone type. "Speichern &
testen" (save & test) checks immediately and shows the folders at the target. For
SFTP, the **SSH host key is stored** on the first test; if the server later
presents a different key, every run fails instead of sending data to the wrong
server.

**2. Create a job**, choose the direction:

- **Fetch** (connection → Mnemosyneum), e.g. your website. Target by default
  `Archive/backups/<job>/aktuell/` (so it's also in the daily Btrfs snapshot).
  Optionally a **MySQL dump via SSH** before each run
  (`datenbank/<db>-<time>.sql.gz`) – only works if the host allows real SSH
  commands, not just SFTP.
- **Send** (Mnemosyneum → connection): any source folders plus quick picks, e.g.
  **Git repository as a bundle** (complete history, closes the gap "repo only
  exists on the server"), configuration, Home Assistant, app data, private files.
  Optionally **encrypted** (rclone crypt: contents and file names – the host only
  sees gibberish).

**Choosing and creating folders:** for target folders (locally when fetching, on
the connection when sending and publishing), "Durchsuchen" (browse) opens a folder
list. **"＋ Neuer Ordner hier"** (new folder here) creates a subfolder in the
currently open folder and takes you into it – then "✓ diesen Ordner wählen"
(choose this folder). Locally this only works within the allowed areas (Archive,
Private, Public).

Building blocks per job: **mirror** or **add only**, **versioning** (replaced/
deleted files go to `versionen/<time>/`, retention in days), exclude patterns,
bandwidth limit, **schedule** (manual, hourly, daily, weekly, monthly). "Probelauf"
(dry run) shows what would happen without changing anything. Per job: status, next
run, live log, cancel.

**3. Restore** (send jobs): job → "Protokoll & mehr" → bring back the current state
or a version into a *new, empty* folder (by default
`Archive/backups/_wiederherstellung/`). Nothing is ever overwritten.

### ⚠️ The key of encrypted jobs

Without it the external backup is worthless – and otherwise it exists only on this
server. The page therefore shows a warning until you've done "Schlüssel anzeigen"
(show key) → stored it in **Vaultwarden** → confirmed.

### Emergency: restoring without Mnemosyneum

On any computer with [rclone](https://rclone.org/downloads/) (the values are in the
Vaultwarden note):

```bash
export RCLONE_CONFIG_ZIEL_TYPE=sftp RCLONE_CONFIG_ZIEL_HOST=<host> \
       RCLONE_CONFIG_ZIEL_USER=<user> \
       RCLONE_CONFIG_ZIEL_PASS=$(rclone obscure '<sftp-password>')
export RCLONE_CONFIG_TRESOR_TYPE=crypt \
       RCLONE_CONFIG_TRESOR_REMOTE=ZIEL:<remote from the note> \
       RCLONE_CONFIG_TRESOR_PASSWORD=$(rclone obscure '<password>') \
       RCLONE_CONFIG_TRESOR_PASSWORD2=$(rclone obscure '<password2>')
rclone lsf TRESOR:aktuell/                       # look at the content
rclone copy TRESOR:aktuell/ ./restored           # fetch everything
git clone ./restored/git-repository/mnemosyneum.bundle Mnemosyneum
```

(With `filename_encryption: off`, additionally set
`RCLONE_CONFIG_TRESOR_FILENAME_ENCRYPTION=off`.) Tested for real: decrypting with
only these values, without the backup manager.

### Technical summary

`scripts/jobs/backup_manager.py` (logic + command line:
`python3 scripts/jobs/backup_manager.py list|run <job> [--dry-run]|due|test <connection>|restore …`),
endpoints `/v1/backup/*` in the Job API. Configuration in `config/mnemo/backup/`
(connections, jobs, host keys; passwords and keys in `secrets/`, **not** in Git).
`mnemosyneum-backup-scheduler.timer` checks schedules every 5 minutes; every
manual run is its own `mnemo-backup-*` systemd unit (keeps running even if the
browser is closed). Status/logs: `generated/backup/`.

---

## iCloud as a source

iCloud photos and iCloud Drive can be fetched to Mnemosyneum automatically without
a Mac – one-way, nothing changes in iCloud. Guide:
[Fetching iCloud photos and iCloud Drive](icloud-sync.md).

---

## Publishing pages: small websites directly to a web space

Same page (`/backup`), top section **"Seiten veröffentlichen"** (publish pages).
Unlike a backup job, files land **directly** in the target folder (no `aktuell/`
subfolder, no encryption) – exactly as the web server should serve them.

1. **New page:** name, connection (e.g. SFTP to the web space), target folder
   (e.g. `html/wedding`, via "Durchsuchen"), source:
   - **Upload from the phone** – a ZIP file (unpacked; if everything is in a single
     top folder, it's dropped automatically) and/or single files. Several files of
     one upload form a new version; the last 3 versions stay on the server.
   - **Folder on Mnemosyneum** – e.g. a page created in the repo or under
     `Private/`.
2. **Mode:** "Hochladen & überschreiben" (upload & overwrite – default, nothing is
   deleted on the web space) or "Spiegeln" (mirror – deletes on the web space what
   is missing in the source; only with a target folder, never in the web space's
   root).
3. **Preview:** shows new, changed and (when mirroring) to-be-deleted files before
   anything happens.
4. **Publish now:** first the complete previous target folder is backed up on the
   server (up to 500 MB, `publish_backup_limit_mb` in
   `config/mnemo/backup/settings.json`), then uploaded; live log on the page.
5. **Undo:** restores exactly the state before the last publication (the last 5
   backups are kept).

Note FTP/FTPS: these connections deliver no checksums – a changed file of the same
size may count as "unchanged"; then tick "Alle Dateien neu hochladen" (re-upload
all files).

Technically: `scripts/jobs/publish_manager.py` (uses connections and rclone control
from `backup_manager.py`), endpoints `/v1/backup/sites/*`, pages in
`config/mnemo/backup/sites.json`, uploads/backups under `generated/publish/<page>/`
(not in Git).

### Notification on errors

If a backup run fails, Mnemosyneum sends a push notification "Backup
fehlgeschlagen" with job name and error text to all registered devices; tapping it
opens the backup page. Setup: [Mnemosyneum app on the iPhone](../00-einstieg/mnemosyneum-app.md),
"Switch on notifications".

## Verification

```
git -C /Mnemosyneum status
git -C /Mnemosyneum log -1
```
shows a clean, current state – and you know whether this state also exists outside
the server.

---

## Common problems

- **Assuming "everything is in Git" means "everything is backed up":** only true for
  the data listed in step 2. Credentials, AI models and database contents
  deliberately aren't included.
- **The server itself is the only place where the Git repository exists:** then the
  "backed-up" half is gone too after a total hardware failure. A Git repository only
  protects against accidental changes/deletions, not against losing the whole disk,
  unless there's a copy outside the server.

---

## Undo

Not applicable – this article only describes the current state and changes nothing.

---

## Service reference

### Purpose

Overall backup strategy – not a single service, but two mechanisms (Git + Btrfs
snapshots) that together cover most of the platform, plus the backup manager for
external copies.

### Fact sheet

| Field | Value |
|---|---|
| Mechanism 1 | Git (configuration, documentation, knowledge system) |
| Mechanism 2 | `mnemosyneum-media-snapshot.timer` (daily Btrfs snapshots of `Archive`/`Private`) |
| Script | `scripts/btrfs-snapshot.sh` |
| Timer unit | `services/system/backup/mnemosyneum-media-snapshot.{service,timer}` |

### Health check

Timer status: `systemctl status mnemosyneum-media-snapshot.timer`.

### Maintenance

Check now and then that the timer still runs and snapshots are actually created
(`btrfs subvolume list`).

### Known limitations

No automatic external copy (offsite backup) of the data pools unless you set up a
send job in the backup manager – see point 4 above.

---

## Further reading

- [Restore](wiederherstellung.md) – how to get a running server again from what
  exists
- [iCloud sync](icloud-sync.md)
