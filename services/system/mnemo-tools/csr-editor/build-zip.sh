#!/usr/bin/env bash
# Builds csr-editor.zip from the CSR editor's files, next to them, so it is downloadable
# straight from the tool (/csr-editor/csr-editor.zip), from git and from the package.
# The zip excludes itself and LIESMICH. Run after changing the editor; commit the zip.
# The unpacked editor needs to be SERVED (ES modules don't load via file://):
#   cd csr-editor && python3 -m http.server   ->  http://localhost:8000/
set -euo pipefail
cd "$(dirname "$0")"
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
