#!/usr/bin/env bash
# MediaWiki backup (ADR-0025).
#
# Dumps the MariaDB database and the uploaded-images directory to a
# timestamped, host-level backup directory, following the same convention
# as prior migration backups (developer-kit/OPERATIONS.md:
# /root/<purpose>-backup-<timestamp>/). Wiki *content* is regenerable at
# any time by re-running scripts/wiki-publish.py from docs/wiki/ (Git is
# the source of truth, ADR-0026) -- this backup exists for uploaded
# images and any manual MediaWiki-side configuration that Git doesn't
# capture, plus fast disaster recovery without waiting on a full re-publish.
#
# Usage: scripts/backup-mediawiki.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TIMESTAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/mediawiki-backup-${TIMESTAMP}"

source <(grep -v '^#' "$REPO_ROOT/compose/wiki/.env")

mkdir -p "$BACKUP_DIR"

echo "backup-mediawiki: dumping database to ${BACKUP_DIR}/mediawiki.sql.gz"
docker exec mediawiki-db sh -c \
  "mariadb-dump -u root -p'${MEDIAWIKI_DB_ROOT_PASSWORD}' '${MEDIAWIKI_DB_NAME}'" \
  | gzip > "${BACKUP_DIR}/mediawiki.sql.gz"

echo "backup-mediawiki: archiving uploaded images to ${BACKUP_DIR}/images.tar.gz"
tar -czf "${BACKUP_DIR}/images.tar.gz" -C "$REPO_ROOT/services/wiki/mediawiki" images

echo "backup-mediawiki: copying LocalSettings.php"
cp "$REPO_ROOT/services/wiki/mediawiki/LocalSettings.php" "${BACKUP_DIR}/LocalSettings.php"

echo "backup-mediawiki: done -> ${BACKUP_DIR}"
