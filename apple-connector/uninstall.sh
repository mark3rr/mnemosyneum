#!/usr/bin/env bash
# Unloads and removes the LaunchAgent. Deliberately leaves config,
# logs, staged files, the SSH key, and the Keychain item in place --
# this is a "stop syncing" script, not a "delete my data" script. See
# the printed list below for what to remove by hand if you want those
# gone too.

set -euo pipefail

LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$LAUNCH_AGENTS_DIR/com.mnemosyneum.connector.plist"

if [ -f "$PLIST_PATH" ]; then
    launchctl unload "$PLIST_PATH" 2>/dev/null || true
    rm -f "$PLIST_PATH"
    echo "LaunchAgent removed."
else
    echo "No LaunchAgent was installed."
fi

cat <<'EOF'

Left in place -- remove by hand if you're fully uninstalling:
  - Config + logs: ~/Library/Application Support/MnemosyneumConnector,
    ~/Library/Logs/MnemosyneumConnector
  - SSH key: the identity_file path from your config.yaml
  - Keychain item for the Immich API key (Keychain Access.app -> search
    "mnemosyneum-connector-immich-api-key")
  - The 'apple-connector' account and authorized_keys entry on your
    Mnemosyneum server (server-side, not touched by this script)
EOF
