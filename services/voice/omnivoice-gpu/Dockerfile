# =============================================================================
# OmniVoice with GPU -- derived from the pinned wyoming-piper omnivoice image.
#
# Why: the upstream image ships the CPU-only onnxruntime, so the OmniVoice LM
# graph needs ~18 s per sentence on the CPU (too slow as an answer voice).
# wyoming_piper already supports --use-cuda (CUDAExecutionProvider); it only
# lacks onnxruntime-gpu. The [cuda,cudnn] extras pull the CUDA runtime and
# cuDNN as pip wheels, which onnxruntime preloads itself -- no CUDA base image
# needed; the host only provides the NVIDIA driver (nvidia container runtime).
# Built by: compose/smarthome/sprache.yml (service wyoming-omnivoice).
# =============================================================================
FROM rhasspy/wyoming-piper:2.5.3-omnivoice@sha256:c738c44e36ed811bd3859a08d5b822201375ce65660061355bb11c520c0ca8a5

# Swap the CPU wheel for the GPU wheel. 1.22: the last line built for CUDA 12 --
# 1.31 requires CUDA 13, which the host driver 535 (CUDA 12.2) cannot run.
RUN /usr/src/.venv/bin/pip uninstall -y onnxruntime \
 && /usr/src/.venv/bin/pip install --no-cache-dir "onnxruntime-gpu[cuda,cudnn]==1.22.*"

# The CUDA/cuDNN pip wheels put their .so files under site-packages/nvidia/*/lib;
# onnxruntime's CUDA provider only finds them via the loader path (real error
# without this: "libcublasLt.so.12: cannot open shared object file").
ENV LD_LIBRARY_PATH=/usr/src/.venv/lib/python3.13/site-packages/nvidia/cublas/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/cuda_nvrtc/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/cuda_runtime/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/cudnn/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/cufft/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/curand/lib:/usr/src/.venv/lib/python3.13/site-packages/nvidia/nvjitlink/lib
