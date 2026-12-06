#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up local image generation (ComfyUI, Qwen-Image + FLUX.1 schnell; ADR-0143, ADR-0150)
# -----------------------------------------------------------------------------
# Usage:   sudo scripts/bilder-einrichten.sh        (idempotent, safe to repeat)
# Called:  by the installer (phase AI) on hosts with an NVIDIA GPU, or by hand.
# Does:    1. folders for models/outputs (data disk, owner = container user 64040)
#          2. downloads the FLUX checkpoint once (~17 GB, Apache 2.0) and, on GPUs
#             with >= 22 GB, Qwen-Image (~32 GB, Apache 2.0; the standard model)
#          3. builds and starts the comfyui container (compose/ki/bilder.yml)
#          4. installs and starts the image bridge (mnemo-bild-bridge.service)
#          5. venv for the SVG vectorizer (/opt/mnemo-vektor: pillow, numpy, scipy, vtracer; ADR-0152)
#          6. switches on image generation in Open WebUI (openwebui_seed_config.py)
# Needs:   NVIDIA GPU with >= 16 GB (FLUX fp8; Qwen-Image fp8 needs ~20 GB, so only
#          from 22 GB on -- below that the bridge uses FLUX), Docker with NVIDIA runtime.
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

# Qwen-Image (ADR-0150): model, text encoder, VAE and the 8-step Lightning LoRA;
# plus Qwen-Image-Edit-2511 with its LoRA (ADR-0155, "Bild per Text ändern", ~21 GB).
# Same file names the bridge expects (scripts/rag/image_server.py, QWEN_FILES).
VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
QWEN_HF="https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files"
if [ "${VRAM_MB:-0}" -ge 22000 ]; then
  mkdir -p "$MODELS/diffusion_models" "$MODELS/text_encoders" "$MODELS/vae" "$MODELS/loras"
  while read -r ziel url mindest; do
    if [ ! -f "$MODELS/$ziel" ] || [ "$(stat -c %s "$MODELS/$ziel")" -lt "$mindest" ]; then
      say "lade $(basename "$ziel") (Fortsetzen möglich) ..."
      curl -fL -C - -o "$MODELS/$ziel" "$url"
    fi
  done <<EOF_QWEN
diffusion_models/qwen_image_fp8_e4m3fn.safetensors $QWEN_HF/diffusion_models/qwen_image_fp8_e4m3fn.safetensors 20000000000
text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors $QWEN_HF/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors 9000000000
vae/qwen_image_vae.safetensors $QWEN_HF/vae/qwen_image_vae.safetensors 250000000
loras/Qwen-Image-Lightning-8steps-V1.0.safetensors https://huggingface.co/lightx2v/Qwen-Image-Lightning/resolve/main/Qwen-Image-Lightning-8steps-V1.0.safetensors 1600000000
diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors https://huggingface.co/Comfy-Org/Qwen-Image-Edit_ComfyUI/resolve/main/split_files/diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors 20000000000
loras/Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning/resolve/main/Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors 800000000
EOF_QWEN
  say "Qwen-Image vorhanden (Standardmodell)"
else
  say "Grafikkarte mit ${VRAM_MB:-?} MB -- Qwen-Image übersprungen, Bilder mit FLUX"
fi

# Sharpening after a photo edit (ADR-0167): Real-ESRGAN x2 (BSD-3, 64 MB). A
# PyTorch file -- checked by SHA-256 because .pth is a pickle format; ComfyUI
# loads it as weights only. The bridge leaves the step out while it is missing.
UPSCALER="$MODELS/upscale_models/RealESRGAN_x2plus.pth"
UPSCALER_SHA256="49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb"
if [ ! -f "$UPSCALER" ]; then
  mkdir -p "$MODELS/upscale_models"
  say "lade Hochskalierer Real-ESRGAN x2 ..."
  curl -fL -o "$UPSCALER.part" https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth
  if echo "$UPSCALER_SHA256  $UPSCALER.part" | sha256sum -c --quiet; then
    mv "$UPSCALER.part" "$UPSCALER"
  else
    rm -f "$UPSCALER.part"; say "Prüfsumme des Hochskalierers stimmt nicht -- übersprungen"
  fi
fi

# --- 3. Container ------------------------------------------------------------
MNEMO_COMFYUI_DIR="$DIR" MNEMO_COMFYUI_MODELS="$MODELS" docker compose -p ki -f "$REPO/compose/ki/bilder.yml" up -d --build

# --- 4. Image bridge ---------------------------------------------------------
install -m 0644 "$REPO/scripts/systemd/mnemo-bild-bridge.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mnemo-bild-bridge.service

# --- 5. SVG vectorizer (ADR-0152) ------------------------------------------
# Own venv: the bridge stays standard-library only and calls
# scripts/rag/vektorisieren.py with this interpreter (VEKTOR_PYTHON in image_server.py).
VEKTOR_VENV=/opt/mnemo-vektor
if ! "$VEKTOR_VENV/bin/python" -c "import vtracer, numpy, scipy, PIL" 2>/dev/null; then
  say "richte Vektorisierer ein ($VEKTOR_VENV) ..."
  python3 -m venv "$VEKTOR_VENV"
  "$VEKTOR_VENV/bin/pip" install -q pillow numpy scipy vtracer
fi
systemctl restart mnemo-bild-bridge.service

# --- 6. Open WebUI -----------------------------------------------------------
python3 "$REPO/scripts/openwebui_seed_config.py" >/dev/null && say "Open WebUI: Bilderzeugung eingeschaltet"
say "fertig -- in Open WebUI: Eingabezeile -> Integrationen -> Bild generieren"
