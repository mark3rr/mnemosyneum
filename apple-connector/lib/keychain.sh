#!/usr/bin/env bash
# Thin wrapper around macOS's own `security` CLI -- ships with every
# Mac, no extra tool, no code to sign. This is the ONE secret this
# connector stores outside of ssh-agent: the Immich API key. The SSH
# key itself is handled separately (a real key file on disk, unlocked
# via `ssh-add --apple-use-keychain`, see install.sh) because that's
# Apple's own documented ssh + Keychain integration and needs no
# custom wrapper at all.
#
# See docs/architecture/APPLE-CONNECTOR.md, "Security Considerations".

keychain_get() {
    local service="$1"
    security find-generic-password -a "$USER" -s "$service" -w 2>/dev/null
}

keychain_set() {
    local service="$1" value="$2"
    security add-generic-password -a "$USER" -s "$service" -w "$value" -U
}

keychain_delete() {
    local service="$1"
    security delete-generic-password -a "$USER" -s "$service" >/dev/null 2>&1 || true
}
