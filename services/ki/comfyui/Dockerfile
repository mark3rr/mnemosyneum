# =============================================================================
# Mnemosyneum -- ComfyUI image for local image generation (ADR-0143)
# -----------------------------------------------------------------------------
# Built by: compose/ki/bilder.yml (docker compose -p ki -f compose/ki/bilder.yml build)
# Used by:  scripts/rag/image_server.py (image bridge for Open WebUI, OpenAI
#           images API) -- nobody talks to ComfyUI directly; port 8188 only on
#           127.0.0.1 of the host.
# Model:    FLUX.1 schnell fp8 (Apache 2.0), single checkpoint file, downloaded
#           by scripts/bilder-einrichten.sh to Archive/appdata/comfyui/models.
#
# Versions pinned for reproducible builds:
#   ComfyUI v0.47.3, PyTorch 2.14.1 with CUDA 12.6. The host driver (535) only
#   ships CUDA 12.2, but CUDA 12.x runtimes run on any 12.x driver (minor
#   version compatibility) and PyTorch carries ready-built kernels for the L4
#   (sm_89), so no JIT is needed. Checked at first start (log "Device: cuda").
# =============================================================================
FROM python:3.12-slim

ARG COMFYUI_VERSION=v0.47.3
ARG TORCH_VERSION=2.14.1
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu126

# --- System packages: git for the checkout, libgl/ffmpeg libs some nodes need --
# gcc + libc6-dev: PyTorch 2.14 itself runs some ops through Triton, which builds
# small kernels with a C compiler at run time (Qwen-Image failed with "Failed to
# find C compiler", 2026-12-05). The kernels are cached under HOME (/data/user).
RUN apt-get update \
 && apt-get install -y --no-install-recommends git libgl1 libglib2.0-0 gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/*

# --- PyTorch first (largest layer, changes least often) -----------------------
RUN pip install --no-cache-dir torch==${TORCH_VERSION} torchvision --index-url ${TORCH_INDEX}

# --- ComfyUI itself ------------------------------------------------------------
RUN git clone --depth 1 --branch ${COMFYUI_VERSION} https://github.com/comfyanonymous/ComfyUI.git /opt/comfyui \
 && pip install --no-cache-dir -r /opt/comfyui/requirements.txt

# --- Unprivileged user (same id as the folders on the host, see bilder.yml) -----
RUN useradd --system --uid 64040 --home-dir /opt/comfyui --shell /usr/sbin/nologin comfy
USER comfy
WORKDIR /opt/comfyui

# Models, outputs and user data come from bind mounts. --disable-smart-memory:
# free GPU memory after each image instead of keeping the model cached -- the
# GPU belongs to the chat model (Ollama) the rest of the time.
CMD ["python", "main.py", "--listen", "0.0.0.0", "--port", "8188", "--disable-smart-memory", \
     "--output-directory", "/data/output", "--input-directory", "/data/input", \
     "--user-directory", "/data/user", "--disable-auto-launch"]
