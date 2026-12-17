# Backups

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/backups.md)

The [installation package](installationspaket.md) comes with **no preset
backup jobs or connections**. Open **Backup → Jobs** on the dashboard.
An empty list means the backup manager has no jobs on this server yet.

---

## Goal

Check which data your backups cover. Then restore a copy into a separate
folder and compare it with the original.

---

## Requirements

You need dashboard access and a Job API key. Before the first run, check
that the intended disk is mounted and has enough free space. For personal
data, choose a destination with restricted access.

---

## Step by step

1. **Check the Git revision.** If you use Git, each commit contains
   the files selected for that revision. Local changes and ignored files
   need a separate backup. Keep a protected copy of the repository away
   from the server. The public repository contains only the cleaned
   package files.
2. **The development repository includes**
   - all knowledge sources (`knowledge/sources/`)
   - all topics (`knowledge/topics/`)
   - all curator registrations (`knowledge/curators/`)
   - public knowledge objects (`knowledge/<collection>/`). Private objects
     and imported conversations need a separate backup job (ADR-0140).
   - all exported automation flows (`workflows/`)
   - the whole documentation, including this wiki
   - most of the Home Assistant configuration
3. **Daily Btrfs snapshots.** On configured Btrfs pools,
   `mnemosyneum-media-snapshot.timer` creates daily read-only snapshots
   of `Archive` and `Private`, including the files in `Archive/appdata/`.
   For databases, also check how each service restores its data.
4. **Check the following data separately.** Coverage depends on your
   storage locations and backup jobs.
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
   - **your files on shared drives**. Check which folders your snapshots
     include. A separate off-site copy helps if you lose the entire system.
5. **Exception with its own narrow mechanism:** the Zigbee network backup file
   (`coordinator_backup.json`) is synced to Git manually after each restart of the
   Zigbee service – the only case where an otherwise excluded runtime file is
   checked in regularly.
6. **Maintenance backup before major changes.** Back up the affected
   data, configuration and software versions before a risky change.
   Verify the backup and keep it available for rollback
   (`developer-kit/OPERATIONS.md`). For Home Assistant the cold backup
   procedure is documented as a command in [Home Assistant](../02-dienste/home-assistant.md).

---

## Set up backups in the backup manager

Open **Dashboard → Backup** (`/backup`).

**1. Connections → New connection.** Choose SFTP, FTP, FTPS, WebDAV (e.g.
Nextcloud), S3-compatible storage, a local folder, a USB disk or another
rclone type. **Save & test** checks the connection and lists the folders at
the target. The first SFTP test stores the SSH host key. Later runs fail
if the server presents a different key.

**2. Jobs → New job.** Choose the direction.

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

**3. Choose the mode and retention period.**

| Setting | Effect at the target |
|---|---|
| Add only (`copy`) | Keeps extra files. A changed file can replace an existing copy with the same name. |
| Mirror (`sync`) | Removes files from `aktuell/` when they disappear from the source. Use a separate target folder for each job. |
| Versioning | Keeps replaced or deleted files in `versionen/<time>/` for the specified number of days. |

With `--size-only`, the comparison uses file size alone. It can miss
changes that leave the size unchanged.

**4. Test before enabling the schedule.** Leave **Active** unchecked.
Select **Save → Trial run → Log & more**. The trial run records a log and
updates the status. It creates no backup. Check the source, destination
and planned deletions. Select **Run now**, check **last success** and
test a restore. Then choose **Edit → Schedule → Active → Save**.
The scheduler can pick up an overdue job on its next pass.

### Test a restore

1. Choose a new, empty folder in an allowed location outside both the
   source and the backup destination. Restrict access to private data.
2. For **Send**, open **Log & more → Wiederherstellen** (restore).
   **Current state** retrieves the full current copy. A dated version
   includes only files replaced or deleted by that run. Enter the target
   folder and select **Wiederherstellen**. Check **Restore log**.
   The backup manager rejects a target folder that already contains files.
3. For **Fetch**, the copy is already local. Copy a sample of files from
   `aktuell/` into the empty folder.
4. Open the recovered files and compare SHA-256 checksums for originals
   that have stayed unchanged. Keep the originals until you have verified
   the result.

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
endpoints `/v1/backup/*` in the Job API. Configuration in `config/mnemo/backup/`.
Keep local connections, personal paths, logs and the `secrets/` folder
out of published files. `mnemosyneum-backup-scheduler.timer` checks schedules
roughly every five minutes. Each run started in the web interface has its own
`mnemo-backup-*` systemd unit (keeps running even if the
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

Under **Backup → Jobs**, check **last success** and **next**.
**Trial run OK** confirms the preview only. A successful real run
updates **last success**. Repeat the restore test after changing the
source or destination.

---

## Common problems

- **An OMV drive is not mounted.** Check the relevant drives in
  OpenMediaVault. For local OMV paths under `/srv/dev-disk-by-uuid-…`,
  the backup manager stops before transferring data if the drive is
  missing. Mount it and run the job again. A restore needs the backup
  drive and your chosen destination. The original source drive can be
  missing.
- **Assuming "everything is in Git" means "everything is backed up":** only true for
  the data listed in step 2. Credentials, AI models and database contents
  deliberately aren't included.
- **The server itself is the only place where the Git repository exists:** then the
  "backed-up" half is gone too after a total hardware failure. A Git repository only
  protects against accidental changes/deletions, not against losing the whole disk,
  unless there's a copy outside the server.

---

## Undo

Select **Edit** on the job, clear **Active** and select **Save**.
This pauses future scheduled runs and leaves existing copies in place.
Select **Cancel** to stop a running job.

---

## Service reference

### Purpose

Git records project revisions. Btrfs snapshots retain earlier file states.
The backup manager creates additional copies on a schedule.

### Fact sheet

| Field | Value |
|---|---|
| Mechanism 1 | Git (configuration, documentation, knowledge system) |
| Mechanism 2 | `mnemosyneum-media-snapshot.timer` (daily Btrfs snapshots of `Archive`/`Private`) |
| Mechanism 3 | `mnemosyneum-backup-scheduler.timer` (due jobs in the backup manager) |
| Script | `scripts/btrfs-snapshot.sh` |
| Timer unit | `services/system/backup/mnemosyneum-media-snapshot.{service,timer}` |

### Health check

Check both timers with `systemctl status mnemosyneum-media-snapshot.timer`
and `systemctl status mnemosyneum-backup-scheduler.timer`. Check the
job results separately to confirm that the backups succeeded.

### Maintenance

Check now and then that the timer still runs and snapshots are actually created
(`btrfs subvolume list`).

### Known limitations

A fire or theft can affect all local copies at the same site. Keep an
encrypted copy off site.

---

## Further reading

- [Restore](wiederherstellung.md) – how to get a running server again from what
  exists
- [iCloud sync](icloud-sync.md)
