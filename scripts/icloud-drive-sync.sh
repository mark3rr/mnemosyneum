#!/usr/bin/env bash
# iCloud Drive -> Archive/documents/iCloud-Drive, one-way (ADR-0092).
# Started by the timer mnemosyneum-icloud-drive-sync.timer or by the
# page /icloud (scripts/jobs/icloud_manager.py: drive_sync).
#
# `rclone sync` mirrors iCloud Drive; whatever is deleted or overwritten there
# lands via --backup-dir in iCloud-Drive-geloescht/<date>/ instead of
# disappearing. Nothing is ever written to iCloud.
set -u
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCHIVE=/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive
CONF="$REPO_ROOT/config/mnemo/icloud/rclone.conf"
RUN="$REPO_ROOT/generated/icloud"
LOG="$RUN/drive-sync.log"
RESULT="$RUN/drive-last.json"
mkdir -p "$RUN" "$ARCHIVE/documents/iCloud-Drive"

[ -f "$CONF" ] || { echo '{"ok": false, "error": "nicht eingerichtet"}' > "$RESULT"; exit 0; }

start=$(date +%s)
echo "=== $(date -Is) Abgleich startet" >> "$LOG"
rclone sync icloud: "$ARCHIVE/documents/iCloud-Drive" \
  --config "$CONF" \
  --backup-dir "$ARCHIVE/documents/iCloud-Drive-geloescht/$(date +%Y-%m-%d)" \
  --transfers 4 --checkers 8 --retries 3 --low-level-retries 10 \
  --stats 60s --stats-one-line --log-level INFO --log-file "$LOG"
rc=$?
end=$(date +%s)
err=""
[ $rc -ne 0 ] && err=$(grep -E "ERROR|CRITICAL|Failed" "$LOG" | tail -1 | cut -c1-300 | sed 's/"/\\"/g')
files=$(find "$ARCHIVE/documents/iCloud-Drive" -type f 2>/dev/null | wc -l)
bytes=$(du -sb "$ARCHIVE/documents/iCloud-Drive" 2>/dev/null | cut -f1)
chown -R 1000:100 "$ARCHIVE/documents/iCloud-Drive" "$ARCHIVE/documents/iCloud-Drive-geloescht" 2>/dev/null
printf '{"ok": %s, "rc": %d, "finished": %d, "seconds": %d, "files": %d, "bytes": %s, "error": "%s"}\n' \
  "$([ $rc -eq 0 ] && echo true || echo false)" "$rc" "$end" "$((end-start))" "$files" "${bytes:-0}" "$err" > "$RESULT"
echo "=== $(date -Is) Ende rc=$rc" >> "$LOG"
