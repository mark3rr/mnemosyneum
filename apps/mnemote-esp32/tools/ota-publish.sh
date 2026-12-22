#!/bin/sh
# Publish a built Mnemote firmware for Wi-Fi updates (docs/en/ota.md).
#
# Usage: tools/ota-publish.sh <home-assistant-config-dir>
#   e.g. tools/ota-publish.sh /path/to/homeassistant/config
#
# Copies firmware/touch-controller/build/touch-controller.bin to
#   <config>/www/mnemote/mnemote.bin
# and writes the version (firmware/touch-controller/version.txt) to
#   <config>/www/mnemote/version.txt  -- written LAST, so a panel never sees
# a new version before the matching image is complete.
# Panels check every 6 hours (and 1 minute after boot).
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
CONF=${1:?usage: ota-publish.sh <home-assistant-config-dir>}
BIN="$HERE/firmware/touch-controller/build/touch-controller.bin"
VER=$(tr -d ' \r\n' < "$HERE/firmware/touch-controller/version.txt")
[ -f "$BIN" ] || { echo "no build found: $BIN (run idf.py build first)" >&2; exit 1; }
DEST="$CONF/www/mnemote"
mkdir -p "$DEST"
cp "$BIN" "$DEST/mnemote.bin.tmp" && mv "$DEST/mnemote.bin.tmp" "$DEST/mnemote.bin"
printf '%s\n' "$VER" > "$DEST/version.txt.tmp" && mv "$DEST/version.txt.tmp" "$DEST/version.txt"
echo "published Mnemote $VER -> $DEST"
