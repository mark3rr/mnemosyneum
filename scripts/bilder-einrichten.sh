#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up local image generation (ComfyUI + FLUX.1 schnell, ADR-0143)
# -----------------------------------------------------------------------------
# Usage:   sudo scripts/bilder-einrichten.sh        (idempotent, safe to repeat)
# Called:  by the installer (phase AI) on hosts with an NVIDIA GPU, or by hand.
# Does:    1. folders for models/outputs (data disk, owner = container user 64040)
#          2. downloads the FLUX checkpoint once (~17 GB, Apache 2.0)
#          3. builds and starts the comfyui container (compose/ki/bilder.yml)
#          4. installs and starts the image bridge (mnemo-bild-bridge.service)
#          5. switches on image generation in Open WebUI (openwebui_seed_config.py)
# Needs:   NVIDIA GPU with >= 16 GB (FLUX fp8), Docker with NVIDIA runtime.
# =============================================================================
set -euo pipefail

# --- Configuration -----------------------------------------------------------
REPO="$(cd "$(dirname "$0")/.." && pwd)"
# Same default as compose/ki/bilder.yml; override for other hosts.
DIR="${MNEMO_COMFYUI_DIR:-/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/appdata/comfyui}"
# Models on the system SSD: re-reading 17 GB from a HDD per image took ~80-110 s.
MODELS="${MNEMO_COMFYUI_MODELS:-/var/lib/mnemo-comfyui/models}"
MODEL_URL="https://huggingface.co/Comfy-Org/flux1-schnell/resolve/main/flux1-schnell-fp8.safetensors"
MODEL_FILE="$MODELS/checkpoints/flux1-schnell-fp8.safetensors"
MODEL_MIN_BYTES=16000000000   # a complete download is ~17.2 GB; smaller = broken/partial
CONTAINER_UID=64040

say() { echo "bilder-einrichten: $*"; }
[ "$(id -u)" = 0 ] || { say "bitte mit sudo ausführen"; exit 1; }
command -v nvidia-smi >/dev/null || { say "keine NVIDIA-GPU -- übersprungen"; exit 0; }

# --- 1. Folders --------------------------------------------------------------
mkdir -p "$MODELS/checkpoints" "$DIR/output" "$DIR/input" "$DIR/user"
chown -R "$CONTAINER_UID:$CONTAINER_UID" "$DIR/output" "$DIR/input" "$DIR/user"

# --- 2. Model (resumable) ----------------------------------------------------
if [ ! -f "$MODEL_FILE" ] || [ "$(stat -c %s "$MODEL_FILE")" -lt "$MODEL_MIN_BYTES" ]; then
  say "lade FLUX.1 schnell (~17 GB, Fortsetzen möglich) ..."
  curl -fL -C - -o "$MODEL_FILE" "$MODEL_URL"
fi
say "Modell vorhanden ($(du -h "$MODEL_FILE" | cut -f1))"

# --- 3. Container ------------------------------------------------------------
MNEMO_COMFYUI_DIR="$DIR" MNEMO_COMFYUI_MODELS="$MODELS" docker compose -p ki -f "$REPO/compose/ki/bilder.yml" up -d --build

# --- 4. Image bridge ---------------------------------------------------------
install -m 0644 "$REPO/scripts/systemd/mnemo-bild-bridge.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mnemo-bild-bridge.service

# --- 5. Open WebUI -----------------------------------------------------------
python3 "$REPO/scripts/openwebui_seed_config.py" >/dev/null && say "Open WebUI: Bilderzeugung eingeschaltet"
say "fertig -- in Open WebUI über das Bildsymbol in der Eingabezeile"
