#!/usr/bin/env bash
#
# scripts/backup-cleanup.sh
#
# Removes one-off host-level migration/operation backups
# (/root/<purpose>-backup-<timestamp>/, see developer-kit/OPERATIONS.md)
# once they are older than RETENTION_DAYS. Intended to be run daily by
# mnemosyneum-backup-cleanup.timer (see services/system/backup/), not
# invoked manually except for testing.
#
# Scope is deliberately narrow: only directories matching
# "ai-migration-backup-*" under /root, established by ADR-0012's
# /root/ai-migration-backup-20260715-191739/. Extend the glob (one line
# below) if a later migration adopts the same lifecycle; unrelated backups
# (e.g. /root/apt-sources-backup-*, ADR-0008) are out of scope and not
# touched by this script.
#
# Safe to run repeatedly: a no-op if nothing has aged past the retention
# period yet.
set -euo pipefail

RETENTION_DAYS="${RETENTION_DAYS:-14}"
SEARCH_DIR="/root"
PATTERN="ai-migration-backup-*"

log() { echo "[$(date -Iseconds)] $*"; }

log "Checking for $PATTERN older than ${RETENTION_DAYS}d under $SEARCH_DIR"

find "$SEARCH_DIR" -maxdepth 1 -mindepth 1 -type d -name "$PATTERN" -mtime "+${RETENTION_DAYS}" -print0 |
while IFS= read -r -d '' dir; do
  log "Removing expired backup: $dir"
  rm -rf -- "$dir"
done

log "Done"
