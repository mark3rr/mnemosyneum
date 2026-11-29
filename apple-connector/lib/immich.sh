#!/usr/bin/env bash
# Immich REST API client -- curl + jq, nothing else. Mirrors the
# API-first convention already used by every other Universal Interface
# Layer client (docs/architecture/UNIVERSAL-INTERFACE.md, ADR-0045).
# jq is the one dependency in this whole connector that doesn't ship
# with macOS itself (`brew install jq`) -- see README.md
# "Dependencies" for why that trade-off was made instead of hand-
# rolled JSON regexes.

_immich_host() { config_scalar mnemosyneum host; }
_immich_api_key() { keychain_get "$(config_scalar photos immich_api_key_keychain_service)"; }

# immich_upload_asset <file> <device_asset_id> <created_iso> <modified_iso>
# Prints the raw Immich JSON response on stdout.
immich_upload_asset() {
    local file="$1" device_asset_id="$2" created="$3" modified="$4"
    curl -sS -X POST "https://$(_immich_host)/api/assets" \
        -H "x-api-key: $(_immich_api_key)" \
        -F "assetData=@${file}" \
        -F "deviceAssetId=${device_asset_id}" \
        -F "deviceId=apple-connector" \
        -F "fileCreatedAt=${created}" \
        -F "fileModifiedAt=${modified}"
}

# immich_ensure_album <album_name>
# Prints the album's Immich id, creating the album first if needed.
immich_ensure_album() {
    local album_name="$1" host key album_id
    host="$(_immich_host)"; key="$(_immich_api_key)"

    album_id="$(curl -sS "https://${host}/api/albums" -H "x-api-key: ${key}" \
        | jq -r --arg name "$album_name" '.[] | select(.albumName == $name) | .id' | head -n1)"

    if [ -z "$album_id" ]; then
        album_id="$(curl -sS -X POST "https://${host}/api/albums" \
            -H "x-api-key: ${key}" -H "Content-Type: application/json" \
            -d "$(jq -n --arg name "$album_name" '{albumName: $name}')" \
            | jq -r '.id')"
    fi
    printf '%s' "$album_id"
}

immich_add_to_album() {
    local album_id="$1" asset_id="$2"
    curl -sS -X PUT "https://$(_immich_host)/api/albums/${album_id}/assets" \
        -H "x-api-key: $(_immich_api_key)" -H "Content-Type: application/json" \
        -d "$(jq -n --arg id "$asset_id" '{ids: [$id]}')" > /dev/null
}

immich_ping() {
    curl -sS --max-time 5 "https://$(_immich_host)/api/server/ping" 2>/dev/null | grep -q pong
}
