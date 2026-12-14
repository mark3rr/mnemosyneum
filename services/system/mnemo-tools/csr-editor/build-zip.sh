#!/usr/bin/env bash
# Builds csr-editor.zip from the CSR editor's files, next to them, so it is downloadable
# straight from the tool (/csr-editor/csr-editor.zip), from git and from the package.
# The zip excludes itself and build-zip.sh. Run after changing the editor; commit the zip.
#
# Two ways to use the download:
#  - The ZIP holds the real source (one file per function). It must be SERVED, because
#    browsers don't load ES modules via file://:  python3 -m http.server -> localhost:8000
#  - csr-editor-standalone.html (also in the ZIP, and offered on the page) bundles
#    everything into ONE file that runs by double-click, offline, no server, no Python.
#    It is rebuilt here first so it always matches the current source.
set -euo pipefail
cd "$(dirname "$0")"
# Keep the single-file version in sync with the source before packing.
python3 build-standalone.py
rm -f csr-editor.zip
python3 - <<'PY'
import os, zipfile
aus = {"csr-editor.zip", "build-zip.sh"}
with zipfile.ZipFile("csr-editor.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk("."):
        dirs.sort()
        for f in sorted(files):
            p = os.path.normpath(os.path.join(root, f))
            if p in aus or p.startswith(".git"):
                continue
            z.write(p, os.path.join("csr-editor", p))
print("gebaut: csr-editor.zip")
PY
