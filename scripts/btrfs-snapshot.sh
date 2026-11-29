#!/usr/bin/env bash
# Daily Btrfs snapshots for the Archive and Private data pools
# (Sprint 021, docs/media/BACKUP_STRATEGY.md, Stufe 1).
#
# Creates one read-only snapshot per pool per day, then applies a
# grandfather-father-son retention: keep all snapshots from the last 7
# days; beyond that, keep Sunday snapshots for 4 weeks (weekly) and
# 1st-of-month snapshots for 12 months (monthly); delete everything
# else. Snapshots protect against accidental deletion/overwrite on the
# same pool -- they do NOT protect against a whole-device or
# whole-pool failure (that's RAID1, already in place) or site loss
# (that's Stufe 3, offsite, not yet implemented).
#
# Usage: scripts/btrfs-snapshot.sh
set -euo pipefail

ARCHIVE_ROOT="/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc"
PRIVATE_ROOT="/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066"
TODAY="$(date +%Y-%m-%d)"

snapshot_pool() {
  local pool_root="$1" subvol_name="$2" label="$3"
  local snap_dir="$pool_root/.snapshots"
  local target="$snap_dir/${label}-${TODAY}"

  mkdir -p "$snap_dir"

  if [ -d "$target" ]; then
    echo "btrfs-snapshot: $target already exists, skipping creation"
  else
    echo "btrfs-snapshot: creating $target"
    btrfs subvolume snapshot -r "$pool_root/$subvol_name" "$target"
  fi

  # Retention: iterate existing snapshots for this label, decide keep/delete.
  local now_epoch snap_epoch age_days snap_date dow dom
  now_epoch=$(date -d "$TODAY" +%s)

  for snap in "$snap_dir/${label}-"*; do
    [ -d "$snap" ] || continue
    snap_date="$(basename "$snap" | sed "s/^${label}-//")"
    snap_epoch=$(date -d "$snap_date" +%s 2>/dev/null) || continue
    age_days=$(( (now_epoch - snap_epoch) / 86400 ))
    dow=$(date -d "$snap_date" +%u)   # 1=Mon .. 7=Sun
    dom=$(date -d "$snap_date" +%d)   # day of month, 01..31

    if [ "$age_days" -le 7 ]; then
      continue   # keep: within daily retention window
    elif [ "$age_days" -le 28 ] && [ "$dow" = "7" ]; then
      continue   # keep: weekly (Sunday) snapshot within 4 weeks
    elif [ "$age_days" -le 366 ] && [ "$dom" = "01" ]; then
      continue   # keep: monthly (1st-of-month) snapshot within 12 months
    else
      echo "btrfs-snapshot: deleting expired snapshot $snap (age ${age_days}d)"
      btrfs subvolume delete "$snap"
    fi
  done
}

snapshot_pool "$ARCHIVE_ROOT" "Archive" "archive"
snapshot_pool "$PRIVATE_ROOT" "Private" "private"

echo "btrfs-snapshot: done"
