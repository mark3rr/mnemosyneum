#!/usr/bin/env bash
# =============================================================================
# strudel-einrichten.sh -- Strudel (TidalCycles im Browser) lokal bereitstellen
# -----------------------------------------------------------------------------
# Zweck:  Holt das @strudel/repl-Bundle von npm und legt es neben die Seite
#         services/system/mnemo-tools/dashboard/strudel/index.html. Der Proxy
#         liefert dann /strudel/ als lokale TidalCycles-Oberflaeche aus
#         (ADR-0202). Kein externer CDN -- nur das Bundle wird einmal geladen.
# Lauf:   scripts/install/strudel-einrichten.sh   (idempotent; --force erneuert)
# Hinweis: Das Bundle (~5 MB Fremdcode, MIT) ist gitignored und NICHT im Paket;
#         die Seite index.html bleibt versioniert. Synths laufen offline;
#         Klangbibliotheken (Samples) laedt Strudel bei Bedarf von GitHub.
# Abhaeng.: curl, tar, Internet (registry.npmjs.org).
# =============================================================================
set -euo pipefail

VERSION="1.4.0"                                   # bewusst gepinnt
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ZIEL="$REPO/services/system/mnemo-tools/dashboard/strudel"
TARBALL="https://registry.npmjs.org/@strudel/repl/-/repl-$VERSION.tgz"

if [ "${1:-}" != "--force" ] && [ -f "$ZIEL/index.mjs" ]; then
  echo "strudel-einrichten: Bundle bereits vorhanden ($ZIEL). --force erneuert."
  exit 0
fi

mkdir -p "$ZIEL"
tmp="$(mktemp -d)"
echo "strudel-einrichten: lade @strudel/repl@$VERSION ..."
curl -fsSL "$TARBALL" -o "$tmp/repl.tgz"
tar xzf "$tmp/repl.tgz" -C "$tmp"

# Nur das fertige dist uebernehmen; index.html (unsere Seite) nicht ueberschreiben.
find "$ZIEL" -mindepth 1 ! -name index.html -exec rm -rf {} + 2>/dev/null || true
cp -r "$tmp/package/dist/." "$ZIEL/"
rm -rf "$tmp"

echo "strudel-einrichten: fertig -> $ZIEL  ($(du -sh "$ZIEL" | cut -f1))"
echo "  Oberflaeche: https://<server>/strudel/  (Kachel \"TidalCycles\")"
