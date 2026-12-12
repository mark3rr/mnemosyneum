#!/usr/bin/env bash
# Builds the installable zip of the OctoPrint plugin "Mnemosyneum Theme" and puts it
# where the dashboard offers downloads (/download/octoprint-mnemosyneum-theme.zip).
# Install in OctoPrint: Settings -> Plugin Manager -> Get More -> "... from an uploaded file".
set -euo pipefail
cd "$(dirname "$0")"
ziel="../../services/system/mnemo-tools/dashboard/download/octoprint-mnemosyneum-theme.zip"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/OctoPrint-MnemosyneumTheme"
cp -r setup.py octoprint_mnemosyneum_theme "$tmp/OctoPrint-MnemosyneumTheme/"
find "$tmp" -name "__pycache__" -prune -exec rm -rf {} +
(cd "$tmp" && python3 -m zipfile -c plugin.zip OctoPrint-MnemosyneumTheme)
mv "$tmp/plugin.zip" "$ziel"
echo "gebaut: $ziel"
