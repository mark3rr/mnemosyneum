#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- models for the sound library (ADR-0225)
# -----------------------------------------------------------------------------
# File  : scripts/ton-einrichten.sh   (as root; called by the installer, building
#         block "tonbibliothek"; can be repeated at any time)
# Purpose: the sound library also works without this script, on the processor and
#         with the small model of the transcript service. This fetches what makes it
#         quick and exact:
#           stimmen.onnx    tells the voices of one recording apart (26 MB)
#           whisper-turbo   writes down speech on the graphics card (1.6 GB), only
#                           if the voice assistant's GPU container is there
# Needs : services/ki/transkript/einrichten.sh first (user mnemo-transkript), curl.
# Safety: fixed versions, checksums are compared; the library itself then runs offline.
# =============================================================================
set -euo pipefail

BENUTZER=mnemo-transkript
ZIEL=/var/lib/mnemo-transkript/modelle
GPU_IMAGE=mnemo/whisper-gpu:local          # as in scripts/jobs/ton_manager.py

STIMMEN_URL=https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx
STIMMEN_SHA=ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b
TURBO_URL=https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
TURBO_SHA=e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da

id "$BENUTZER" >/dev/null 2>&1 || { echo "Erst services/ki/transkript/einrichten.sh ausführen"; exit 1; }
for programm in yt-dlp ffmpeg ffprobe curl; do
  command -v "$programm" >/dev/null || { echo "Es fehlt: $programm"; exit 1; }
done
install -d -o "$BENUTZER" -g "$BENUTZER" -m 0755 "$ZIEL"

# holen <address> <file> [checksum]: only a complete, checked file gets its final name.
holen() {
  [ -s "$2" ] && return 0
  curl -fsSL --retry 3 -o "$2.teil" "$1"
  if [ -n "${3:-}" ] && ! echo "$3  $2.teil" | sha256sum -c --quiet -; then
    rm -f "$2.teil"; echo "Prüfsumme falsch: $(basename "$2")"; exit 1
  fi
  mv "$2.teil" "$2"
}

holen "$STIMMEN_URL" "$ZIEL/stimmen.onnx" "$STIMMEN_SHA"

if docker image inspect "$GPU_IMAGE" >/dev/null 2>&1 && command -v nvidia-smi >/dev/null; then
  # Built beside the final folder: ton_manager.py takes an existing folder as complete.
  if [ ! -d "$ZIEL/whisper-turbo" ]; then
    mkdir -p "$ZIEL/whisper-turbo.teil"
    for datei in config.json preprocessor_config.json tokenizer.json vocabulary.json; do
      holen "$TURBO_URL/$datei" "$ZIEL/whisper-turbo.teil/$datei"
    done
    holen "$TURBO_URL/model.bin" "$ZIEL/whisper-turbo.teil/model.bin" "$TURBO_SHA"
    mv "$ZIEL/whisper-turbo.teil" "$ZIEL/whisper-turbo"
  fi
  echo "ok: Tonbibliothek erkennt Sprache auf der Grafikkarte"
else
  echo "ok: Tonbibliothek erkennt Sprache auf dem Prozessor (langsamer)"
fi
chown -R "$BENUTZER:$BENUTZER" "$ZIEL"
chmod -R u=rwX,go=rX "$ZIEL"
