#!/usr/bin/env bash
# Copies files from configured iCloud Drive folders into Mnemosyneum.
# Reading a file's contents is itself the official, Apple-sanctioned
# way to trigger on-demand download of a not-yet-materialized iCloud
# file -- it's the same mechanism Finder and Quick Look rely on, not a
# private API. No entitlement, no extra tool beyond what macOS ships.
# See docs/architecture/APPLE-CONNECTOR.md, "iCloud Drive Sync" for the
# full strategy evaluation.
#
# Strictly additive: this script only ever reads from iCloud Drive and
# copies onward -- no delete, move, or modify call against anything
# under com~apple~CloudDocs/, ever.

icloud_drive_sync() {
    if ! config_bool icloud_drive enabled; then
        log_debug "icloud_drive: disabled in config, skipping"
        return 0
    fi

    local icloud_root staging_base
    icloud_root="$HOME/Library/Mobile Documents/com~apple~CloudDocs"
    staging_base="$HOME/Library/Application Support/MnemosyneumConnector/staging/icloud-drive"
    mkdir -p "$staging_base"

    config_icloud_folders | while IFS=$'\t' read -r source target; do
        [ -z "$source" ] && continue
        local source_path="$icloud_root/$source"
        local stage_path="$staging_base/$(printf '%s' "$source" | tr '/' '_')"

        if [ ! -d "$source_path" ]; then
            log_error "icloud_drive: source folder not found: $source_path"
            continue
        fi

        icloud_materialize "$source_path"

        mkdir -p "$stage_path"
        local rsync_excludes=()
        while IFS= read -r pattern; do
            [ -n "$pattern" ] && rsync_excludes+=(--exclude="$pattern")
        done < <(config_list icloud_drive exclude_patterns)
        rsync -aE "${rsync_excludes[@]}" "$source_path/" "$stage_path/"

        local transferred
        transferred="$(transfer_sync "$stage_path" "$target")"
        log_info "icloud_drive: '$source' -> '$target': $transferred file(s) transferred"
    done
}

# icloud_materialize <dir>
# Not-yet-downloaded iCloud files show up in the filesystem as
# ".<name>.icloud" zero-byte placeholders next to where the real file
# will appear. Reading one byte of the real path is enough to trigger
# materialization -- a plain POSIX read, nothing iCloud-specific about
# the syscall itself.
icloud_materialize() {
    local dir="$1"
    find "$dir" -name '.*.icloud' -print0 2>/dev/null \
        | while IFS= read -r -d '' placeholder; do
            local base real_path
            base="$(basename "$placeholder" .icloud)"
            real_path="$(dirname "$placeholder")/${base#.}"
            head -c 1 "$real_path" > /dev/null 2>&1 || true
        done
}
