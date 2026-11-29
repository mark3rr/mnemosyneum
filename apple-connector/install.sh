#!/usr/bin/env bash
# Sets up the Mnemosyneum Apple Connector for the current macOS user:
# checks for required tools, writes a starter config.yaml, generates
# and registers an SSH key, and optionally loads the LaunchAgent.
#
# Nothing here needs Xcode, a code-signing identity, or an Apple
# Developer account -- every tool used ships with macOS itself except
# `jq` (see README.md "Dependencies").
#
# Safe to re-run: every step below is a no-op if already done.

set -euo pipefail

SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$HOME/Library/Application Support/MnemosyneumConnector"
CONFIG_FILE="$CONFIG_DIR/config.yaml"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_NAME="com.mnemosyneum.connector.plist"

echo "Mnemosyneum Apple Connector -- Setup"
echo "===================================="
echo

if [ "$(uname)" != "Darwin" ]; then
    echo "This connector only runs on macOS. Aborting." >&2
    exit 1
fi

missing=0
for tool in rsync ssh ssh-keygen ssh-add osascript security curl scutil launchctl; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Missing required tool: $tool (expected to ship with macOS)" >&2
        missing=1
    fi
done
if ! command -v jq >/dev/null 2>&1; then
    echo "Missing required tool: jq -- install it with: brew install jq" >&2
    missing=1
fi
if [ "$missing" = 1 ]; then
    exit 1
fi
echo "All required tools found."
echo

mkdir -p "$CONFIG_DIR"
if [ ! -f "$CONFIG_FILE" ]; then
    cp "$SCRIPT_ROOT/config.example.yaml" "$CONFIG_FILE"
    echo "Wrote a starter config to: $CONFIG_FILE"
    echo "Open it in a text editor, adjust the values for your setup"
    echo "(especially icloud_drive.folders), then re-run this script."
    exit 0
fi
echo "Using existing config: $CONFIG_FILE"
echo

export MNEMO_CONNECTOR_CONFIG="$CONFIG_FILE"
# shellcheck source=lib/config.sh
source "$SCRIPT_ROOT/lib/config.sh"

ssh_identity="$(config_nested_scalar mnemosyneum ssh identity_file)"
ssh_identity="${ssh_identity/#\~/$HOME}"
if [ ! -f "$ssh_identity" ]; then
    echo "Generating SSH key pair at $ssh_identity ..."
    mkdir -p "$(dirname "$ssh_identity")"
    ssh-keygen -t ed25519 -f "$ssh_identity" -C "mnemosyneum-apple-connector" -N ""
    echo
    echo "Add this PUBLIC key to the 'apple-connector' account's"
    echo "~/.ssh/authorized_keys on your Mnemosyneum server, then press Enter:"
    echo
    cat "$ssh_identity.pub"
    echo
    read -r -p "Press Enter once the key has been added on the server... " _
else
    echo "Found existing SSH key: $ssh_identity"
fi
ssh-add --apple-use-keychain "$ssh_identity" 2>/dev/null || ssh-add "$ssh_identity"
echo

echo "Next: grant Automation access when macOS prompts for it"
echo "(System Settings > Privacy & Security > Automation), the first"
echo "time 'sync-photos' runs and tries to control Photos.app."
echo
echo "Store your Immich API key now with:"
echo "  $SCRIPT_ROOT/bin/mnemo-connector set-immich-key <key>"
echo

read -r -p "Load the LaunchAgent now, to sync automatically in the background? [y/N] " answer
if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
    interval_minutes="$(config_scalar sync fallback_interval_minutes)"
    [ -z "$interval_minutes" ] && interval_minutes=30
    interval_seconds=$((interval_minutes * 60))

    mkdir -p "$LAUNCH_AGENTS_DIR"
    sed -e "s#__SCRIPT_ROOT__#$SCRIPT_ROOT#g" \
        -e "s#__HOME__#$HOME#g" \
        -e "s#<integer>1800</integer>#<integer>${interval_seconds}</integer>#" \
        "$SCRIPT_ROOT/com.mnemosyneum.connector.plist" \
        > "$LAUNCH_AGENTS_DIR/$PLIST_NAME"

    launchctl unload "$LAUNCH_AGENTS_DIR/$PLIST_NAME" 2>/dev/null || true
    launchctl load "$LAUNCH_AGENTS_DIR/$PLIST_NAME"
    echo "LaunchAgent loaded -- syncing every $interval_minutes minutes."
else
    echo "Skipped. Run '$SCRIPT_ROOT/bin/mnemo-connector sync' by hand whenever you like,"
    echo "or re-run install.sh later to load the LaunchAgent."
fi

echo
echo "Setup complete. Try: $SCRIPT_ROOT/bin/mnemo-connector test-connection"
