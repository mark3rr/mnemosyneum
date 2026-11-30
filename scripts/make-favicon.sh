#!/usr/bin/env bash
# Generates the favicons of mnemo-start (dashboard) from favicon.svg:
#   favicon.ico (16/32/48 px, PNG entries) and apple-touch-icon.png (180 px,
#   without rounded corners -- iOS masks itself), plus the app icons of the
#   web app manifest (ADR-0105): icon-192.png, icon-512.png and
#   icon-maskable-512.png (logo scaled to ~74 % = within the
#   "safe zone", background borderless -- Android/Chromium crop).
# Rendering via headless Chromium (no additional dependency like
# ImageMagick/PIL needed). Usage: scripts/make-favicon.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/services/system/mnemo-tools/dashboard"
SVG="$DIR/favicon.svg"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

render() { # render <groesse> <ausgabe> [sed-ausdruck]
  local s="$1" out="$2" expr="${3:-}"
  {
    echo "<html><head><style>html,body{margin:0;background:transparent}svg{display:block;width:${s}px;height:${s}px}</style></head><body>"
    sed '/<!--/,/-->/d' "$SVG" | sed "${expr:-s/^//}"
    echo "</body></html>"
  } > "$TMP/r.html"
  chromium --headless=new --no-sandbox --disable-gpu --hide-scrollbars \
    --force-device-scale-factor=1 --default-background-color=00000000 \
    --window-size="$s,$s" --screenshot="$out" "file://$TMP/r.html" >/dev/null 2>&1
}

for s in 16 32 48; do render "$s" "$TMP/p$s.png"; done
render 180 "$DIR/apple-touch-icon.png" 's/rx="14"/rx="0"/'
render 192 "$DIR/icon-192.png"
render 512 "$DIR/icon-512.png"
render 512 "$DIR/icon-maskable-512.png" 's/rx="14"/rx="0"/; s/<path d="M32 7/<g transform="translate(32 32) scale(.74) translate(-32 -32)"><path d="M32 7/; s/<\/svg>/<\/g><\/svg>/'

python3 -I - "$TMP" "$DIR/favicon.ico" <<'PY'
import struct, sys
tmp, out = sys.argv[1], sys.argv[2]
sizes = [16, 32, 48]
datas = [open(f"{tmp}/p{s}.png", "rb").read() for s in sizes]
off = 6 + 16 * len(sizes); ents = b""
for s, d in zip(sizes, datas):
    ents += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(d), off); off += len(d)
open(out, "wb").write(struct.pack("<HHH", 0, 1, len(sizes)) + ents + b"".join(datas))
PY
echo "OK: $DIR/favicon.ico, apple-touch-icon.png, icon-192.png, icon-512.png, icon-maskable-512.png"
