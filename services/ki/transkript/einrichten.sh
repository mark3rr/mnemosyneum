#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up the host transcript service
# -----------------------------------------------------------------------------
# File  : services/ki/transkript/einrichten.sh
# Purpose: creates the dedicated unprivileged user mnemo-transkript and
#         its workspace /var/lib/mnemo-transkript and makes sure
#         the Whisper model "small" is in this user's HF cache.
#         MUST run before mnemo-transkript.service, otherwise the unit fails
#         at "User=" or the missing model (the unit runs offline).
# Called: by the installer (scripts/install/mnemosyneum-install.sh, section
#         services) before the systemd unit loop. Idempotent.
# Deps  : Python package faster-whisper (the installer installs it anyway),
#         Internet ONLY the first time, if the model isn't in any
#         HF cache yet (then it is downloaded once from Hugging Face).
# ADR   : global rule "isolate third-party data strictly" -- own user.
# =============================================================================
set -euo pipefail

BENUTZER=mnemo-transkript
HEIM=/var/lib/mnemo-transkript
HF="$HEIM/.cache/huggingface"
MODELL="${TRANSKRIPT_MODELL:-small}"

# --- 1. Benutzer + Arbeitsbereich -------------------------------------------
if ! id "$BENUTZER" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir "$HEIM" --shell /usr/sbin/nologin "$BENUTZER"
fi
install -d -o "$BENUTZER" -g "$BENUTZER" -m 0750 "$HEIM"
install -d -o "$BENUTZER" -g "$BENUTZER" -m 0750 "$HF" "$HF/hub"

# --- 2. Whisper-Modell bereitstellen ----------------------------------------
# Erst versuchen, ein bereits vorhandenes "small"-Modell aus einem anderen
# Cache zu kopieren (schnell, offline). Sonst laedt faster-whisper es einmalig
# selbst (Internet noetig). Danach laeuft der Dienst dauerhaft offline.
ZIEL="$HF/hub/models--Systran--faster-whisper-$MODELL"
if [ ! -d "$ZIEL" ]; then
  for q in /root/.cache/huggingface/hub \
           /home/*/.cache/huggingface/hub \
           "$(dirname "$0")/../openwebui/data/cache/whisper/models"; do
    if [ -d "$q/models--Systran--faster-whisper-$MODELL" ]; then
      cp -a "$q/models--Systran--faster-whisper-$MODELL" "$HF/hub/" || true
      break
    fi
  done
  chown -R "$BENUTZER:$BENUTZER" "$HF"
fi
# If still not there: download once as the service user (Internet).
if [ ! -d "$ZIEL" ]; then
  sudo -u "$BENUTZER" env "HF_HOME=$HF" python3 -I -c \
    "from faster_whisper import WhisperModel; WhisperModel('$MODELL', device='cpu', compute_type='int8')" \
    || { echo "WARN: Whisper-Modell '$MODELL' konnte nicht bereitgestellt werden (kein Cache, kein Internet)"; exit 0; }
fi
echo "ok: Transkript-Dienst eingerichtet (Benutzer $BENUTZER, Modell $MODELL)"
