#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up 3D from photos (ADR-0119)
# -----------------------------------------------------------------------------
# File    : scripts/3d-aus-fotos/einrichten.sh
# Usage   : sudo scripts/3d-aus-fotos/einrichten.sh            # everything (idempotent)
#           sudo scripts/3d-aus-fotos/einrichten.sh --ohne-bau # don't rebuild the images
# Caller  : installer, phase "stacks" (scripts/install/mnemosyneum-install.sh)
# Requires: Docker with Compose; NVIDIA container toolkit only for GPU operation
#
# Steps (each is skipped if already done):
#   1. system user mnemo-3d (UID/GID 64030, no login, no home) --
#      the same fixed number is "user:" in compose/ki/3d-aus-fotos.yml
#   2. workspace ${MNEMO_3D_DIR:-/var/lib/mnemo-3d}: auftraege/ (0700,
#      mnemo-3d only) and modelle/ -- OUTSIDE the repo and all backups
#   3. build the images (base images pinned by digest; takes long the first
#      time: OpenMVS is compiled, PyTorch is several GB)
#   4. download the model weights (one-off service 3d-modelle, about 1.9 GB) -- the
#      weights never belong in the installation package
#   5. start the worker services (without network)
#   6. short Trivy report of both images (ADR-0112), if trivy is installed
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
BASIS="${MNEMO_3D_DIR:-/var/lib/mnemo-3d}"
DIENST_ID=64030
COMPOSE_DATEI=compose/ki/3d-aus-fotos.yml
BAUEN=1
[ "${1:-}" = "--ohne-bau" ] && BAUEN=0

ok()   { echo "  ✓ $*"; }
info() { echo "  · $*"; }
fehler() { echo "  ✗ $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fehler "bitte mit sudo ausführen"
cd "$REPO"

# Without an NVIDIA GPU append the CPU overlay (like the installer, ADR-0110)
DATEIEN=(-f "$COMPOSE_DATEI")
if ! { command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1 \
       && docker info 2>/dev/null | grep -q 'Runtimes:.*nvidia'; }; then
  DATEIEN+=(-f compose/ki/3d-aus-fotos.cpu.yml)
  info "keine nutzbare NVIDIA-GPU -- 'Schnell' rechnet auf dem Prozessor"
fi
dc() { docker compose -p ki "${DATEIEN[@]}" "$@"; }

# --- 1. User -----------------------------------------------------------------
if ! getent passwd mnemo-3d >/dev/null; then
  if getent passwd "$DIENST_ID" >/dev/null || getent group "$DIENST_ID" >/dev/null; then
    fehler "UID/GID $DIENST_ID ist schon vergeben -- in compose/ki/3d-aus-fotos.yml und hier anpassen"
  fi
  groupadd --system --gid "$DIENST_ID" mnemo-3d
  useradd --system --uid "$DIENST_ID" --gid "$DIENST_ID" --no-create-home \
          --home-dir /nonexistent --shell /usr/sbin/nologin mnemo-3d
  ok "Systembenutzer mnemo-3d angelegt (UID $DIENST_ID)"
else
  [ "$(id -u mnemo-3d)" = "$DIENST_ID" ] || fehler "mnemo-3d hat nicht UID $DIENST_ID"
  ok "Systembenutzer mnemo-3d vorhanden"
fi

# --- 2. Workspace ------------------------------------------------------------
install -d -m 0755 -o root -g root "$BASIS"
install -d -m 0700 -o "$DIENST_ID" -g "$DIENST_ID" "$BASIS/auftraege"
install -d -m 0755 -o "$DIENST_ID" -g "$DIENST_ID" "$BASIS/modelle"
ok "Arbeitsbereich $BASIS (auftraege 0700, nur mnemo-3d)"

# --- 3. Images ---------------------------------------------------------------
if [ "$BAUEN" = 1 ] || ! docker image inspect mnemosyneum/3d-schnell:triposr-107cefd mnemosyneum/3d-genau:openmvs-2.3.0 >/dev/null 2>&1; then
  info "baue Images (beim ersten Mal 20-40 min) …"
  dc build 3d-schnell 3d-genau
  ok "Images gebaut"
else
  ok "Images vorhanden (--ohne-bau)"
fi

# --- 4. Models ---------------------------------------------------------------
if [ -f "$BASIS/modelle/triposr/model.ckpt" ] && [ -f "$BASIS/modelle/u2net/u2net.onnx" ]; then
  ok "Modellgewichte vorhanden"
else
  info "lade Modellgewichte (ca. 1,9 GB) …"
  dc --profile einrichten run --rm 3d-modelle
  ok "Modellgewichte geladen"
fi

# --- 5. Services -------------------------------------------------------------
dc up -d 3d-schnell 3d-genau
ok "Dienste mnemo-3d-schnell und mnemo-3d-genau laufen (ohne Netzwerk)"

# --- 6. Trivy (report only) --------------------------------------------------
if command -v trivy >/dev/null; then
  for img in mnemosyneum/3d-schnell:triposr-107cefd mnemosyneum/3d-genau:openmvs-2.3.0; do
    zahlen=$(trivy image --quiet --scanners vuln --severity CRITICAL,HIGH --format json "$img" 2>/dev/null \
      | python3 -c 'import sys,json
d=json.load(sys.stdin); v=[x["Severity"] for r in d.get("Results",[]) for x in r.get("Vulnerabilities") or []]
print(f"{v.count(\"CRITICAL\")} kritisch / {v.count(\"HIGH\")} hoch")' 2>/dev/null || echo "Prüfung fehlgeschlagen")
    info "Trivy $img: $zahlen"
  done
fi
info "Seite: Dashboard-Kachel '3D aus Fotos' (/3d) -- Nachweis der Trennung: sudo scripts/3d-aus-fotos/isolation-check.py"
