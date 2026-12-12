#!/usr/bin/env bash
# Builds the installable zip of the OctoPrint plugin "Mnemosyneum Theme" and puts it
# (1) where the dashboard offers downloads (/download/octoprint-mnemosyneum-theme.zip,
#     not in git) and (2) into dist/ next to this script, which is committed so the zip
#     can be downloaded straight from the git repository (link in README.md).
# Run it after every change to the plugin and commit dist/ together with the change.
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
mkdir -p dist
cp "$tmp/plugin.zip" dist/octoprint-mnemosyneum-theme.zip
mv "$tmp/plugin.zip" "$ziel"
echo "gebaut: $ziel und dist/octoprint-mnemosyneum-theme.zip"
