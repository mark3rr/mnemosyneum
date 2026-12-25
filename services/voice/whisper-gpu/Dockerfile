# =============================================================================
# Wyoming faster-whisper with GPU -- derived from the pinned upstream image.
#
# Why: on the CPU the "medium-int8" model needs ~4 s for a short command
# (compose/smarthome/sprache.yml). ctranslate2 4.8 in the upstream image can
# already run on CUDA; it only lacks cuBLAS 12 and cuDNN 9. Those come as pip
# wheels -- no CUDA base image needed, the host only provides the NVIDIA driver
# (same pattern as services/voice/omnivoice-gpu).
# Built by: compose/smarthome/sprache.yml (service wyoming-whisper).
# Hosts without NVIDIA: sprache.cpu.yml switches back to the upstream image.
# =============================================================================
FROM rhasspy/wyoming-whisper:3.8.1@sha256:ba6fcb6056ebe237d15a325381763a80af2fc8fcedaa04f6a714a7375eb20d80

# CUDA 12 line: the host driver 535 (CUDA 12.2) cannot run CUDA 13 libraries.
RUN /usr/src/.venv/bin/pip install --no-cache-dir "nvidia-cublas-cu12==12.*" "nvidia-cudnn-cu12==9.*"

# ctranslate2 finds the wheel libraries only via the loader path (otherwise:
# "Library libcublas.so.12 is not found or cannot be loaded").
ENV LD_LIBRARY_PATH=/usr/src/.venv/lib/python3.11/site-packages/nvidia/cublas/lib:/usr/src/.venv/lib/python3.11/site-packages/nvidia/cudnn/lib

# ADR-0211: never log recognised speech. Upstream logs the full transcript at
# INFO (`dispatch_handler.py`: `_LOGGER.info(text)`), which put fragments of
# household conversations in plaintext into `docker logs` (privacy). Patch that
# one line to log only the length at DEBUG -- no spoken text at INFO, while the
# content-free duration/VAD lines (faster_whisper logger) stay for diagnosis.
RUN sed -i 's|^\(\s*\)_LOGGER\.info(text)$|\1_LOGGER.debug("transcript: %d chars", len(text))  # ADR-0211: never log recognised speech|' \
        /usr/src/wyoming_faster_whisper/dispatch_handler.py \
    && grep -q 'transcript: %d chars' /usr/src/wyoming_faster_whisper/dispatch_handler.py \
    && find /usr/src/wyoming_faster_whisper -name '*.pyc' -delete
