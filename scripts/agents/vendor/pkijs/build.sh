#!/usr/bin/env bash
# =============================================================================
# build.sh -- rebuild pkijs-asn1js.bundle.mjs (PKI.js + asn1js as one ES module)
# -----------------------------------------------------------------------------
# For local-agent projects that need X.509/CSR handling without network
# (scripts/agents/lokal.sh, MNEMO_AGENT_PROJEKT): the agent cannot run npm, so
# the bundle is prepared here and copied into the project's vendor/ folder.
# Needs node + npm with network. Versions are pinned; LICENSES/ is refreshed.
# Built first on 2026-12-12 for the CSR editor test (ADR-0141 addendum).
# =============================================================================
set -euo pipefail
ziel="$(cd "$(dirname "$0")" && pwd)"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
npm init -y >/dev/null
npm install --silent --no-audit --no-fund pkijs@3.2.4 asn1js@3.0.5 esbuild@0.24.0
printf 'export * as pkijs from "pkijs";\nexport * as asn1js from "asn1js";\n' > eintrag.mjs
npx esbuild eintrag.mjs --bundle --format=esm --platform=neutral --main-fields=module,main \
  --target=es2020 --legal-comments=eof --outfile="$ziel/pkijs-asn1js.bundle.mjs"
rm -rf "$ziel/LICENSES"; mkdir -p "$ziel/LICENSES"
for p in pkijs asn1js pvtsutils pvutils bytestreamjs tslib @noble/hashes; do
  v=$(node -p "require('./node_modules/$p/package.json').version")
  cp node_modules/$p/LICENSE* "$ziel/LICENSES/${p//[@\/]/-}-$v.txt"
done
echo "gebaut: $ziel/pkijs-asn1js.bundle.mjs"
