#!/usr/bin/env bash
# rsync -aE over SSH -- copy-only, `--delete` is never passed, so a
# file this connector already transferred is never removed remotely
# just because the local staging copy was cleaned up afterwards. This
# is the project's own established preference for bulk file transfer
# (host-level rsync over any Docker/bind-mount detour), applied here
# client-side.

# transfer_sync <local_dir> <remote_relative_path>
# Prints the number of files rsync reports as newly transferred.
transfer_sync() {
    local local_dir="$1" remote_path="$2"
    local ssh_user ssh_host identity_file

    ssh_user="$(config_nested_scalar mnemosyneum ssh user)"
    ssh_host="$(config_nested_scalar mnemosyneum ssh host)"
    identity_file="$(config_nested_scalar mnemosyneum ssh identity_file)"
    identity_file="${identity_file/#\~/$HOME}"

    mkdir -p "$local_dir"

    rsync -aE --itemize-changes --mkpath \
        -e "ssh -i \"$identity_file\" -o StrictHostKeyChecking=accept-new" \
        "$local_dir/" \
        "${ssh_user}@${ssh_host}:${remote_path}/" \
        2>&1 | tee -a "$LOG_DIR/connector.log" \
        | grep -c '^>f' || true
}
