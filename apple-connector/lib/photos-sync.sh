#!/usr/bin/env bash
# Exports new/changed photos and videos from Apple Photos using
# Photos.app's own AppleScript "export ... using originals" command --
# the same code path Photos.app itself runs for File > Export >
# Unmodified Original, just automated via `osascript`. No PhotoKit, no
# Xcode, no compiled app of any kind. The only permission needed is
# macOS's own Automation consent prompt ("Terminal wants to control
# Photos"), granted once in System Settings > Privacy & Security >
# Automation.
#
# See docs/architecture/APPLE-CONNECTOR.md, "Apple Photos Sync" for the
# full strategy evaluation and an honest list of what still needs
# verification on a real Mac (this was written and reasoned about on a
# Linux host with no Photos library to test against).

photos_sync() {
    if ! config_bool photos enabled; then
        log_debug "photos: disabled in config, skipping"
        return 0
    fi

    local staging_dir remote_base device_name remote_path manifest state_file last_sync last_sync_epoch now

    staging_dir="$(config_scalar photos staging_dir)"; staging_dir="${staging_dir/#\~/$HOME}"
    remote_base="$(config_scalar photos remote_path)"
    device_name="$(config_scalar photos device_name)"
    [ -z "$device_name" ] && device_name="$(scutil --get ComputerName 2>/dev/null | tr ' ' '-')"
    remote_path="${remote_base}/${device_name}"
    manifest="$staging_dir/.mnemo-manifest.tsv"
    state_file="$staging_dir/.last_sync"

    mkdir -p "$staging_dir/photos"
    last_sync="1970-01-01 00:00:00"
    [ -f "$state_file" ] && last_sync="$(cat "$state_file")"
    last_sync_epoch="$(date -j -f '%Y-%m-%d %H:%M:%S' "$last_sync" '+%s')"
    now="$(date '+%Y-%m-%d %H:%M:%S')"

    log_info "photos: exporting items changed since $last_sync"
    : > "$manifest"
    if ! osascript "$SCRIPT_ROOT/applescript/export-photos.applescript" \
            "$staging_dir/photos" "$last_sync_epoch" "$manifest"; then
        log_error "photos: AppleScript export failed -- is Automation access granted to this script under System Settings > Privacy & Security > Automation > Photos?"
        return 1
    fi

    if [ ! -s "$manifest" ]; then
        log_info "photos: nothing new to sync"
        echo "$now" > "$state_file"
        return 0
    fi

    local transferred
    transferred="$(transfer_sync "$staging_dir/photos" "$remote_path")"
    log_info "photos: rsync transferred $transferred file(s) to $remote_path"

    local exclude_albums
    exclude_albums="$(config_list photos exclude_albums | paste -sd'|' -)"

    local synced=0 failed=0
    while IFS=$'\t' read -r rel_path apple_id albums created modified; do
        [ -z "$rel_path" ] && continue
        local file="$staging_dir/photos/$rel_path"
        local response immich_id
        response="$(immich_upload_asset "$file" "$apple_id" "$created" "$modified")"
        immich_id="$(printf '%s' "$response" | jq -r '.id // empty')"
        if [ -z "$immich_id" ]; then
            log_error "photos: upload failed for $rel_path: $response"
            failed=$((failed + 1))
            continue
        fi
        synced=$((synced + 1))

        if config_bool photos sync_albums && [ -n "$albums" ]; then
            local IFS=','
            for album_name in $albums; do
                if [ -n "$exclude_albums" ] && printf '%s' "$album_name" | grep -qE "^(${exclude_albums})$"; then
                    continue
                fi
                local album_id
                album_id="$(immich_ensure_album "$album_name")"
                [ -n "$album_id" ] && immich_add_to_album "$album_id" "$immich_id"
            done
        fi
    done < "$manifest"

    log_info "photos: $synced uploaded to Immich, $failed failed"
    echo "$now" > "$state_file"
}
