#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- set up the microWakeWord training environment
# -----------------------------------------------------------------------------
# File  : services/ki/wakeword/setup.sh (package template)
#         Rolled out by the installer to /Mnemosyneum/generated/wakeword/ and
#         run there. Creates the venv and fetches all training tools.
# Why   : the venv, the cloned repos and the models are REPRODUCIBLE and
#         therefore deliberately NOT in the package/Git (they live under generated/, gitignored).
#         This script restores them when needed.
# Runs  : once; ./venv/bin/python is then used by train_wakeword.py.
# =============================================================================
set -e
cd /Mnemosyneum/generated/wakeword

echo "[$(date +%H:%M)] venv anlegen"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip wheel

# microWakeWord source: included via "pip install -e" -> must be present
# locally. On a fresh installation the folder isn't there yet,
# so clone it here (was missing in the original version).
echo "[$(date +%H:%M)] microWakeWord holen"
[ -d microWakeWord ] || git clone -q https://github.com/kahrendt/microWakeWord.git
echo "[$(date +%H:%M)] microWakeWord + TensorFlow installieren"
./venv/bin/pip install -q -e ./microWakeWord
echo "[$(date +%H:%M)] Zusatzpakete (datasets, augmentations, mmap)"
./venv/bin/pip install -q datasets scipy "mmap-ninja" audiomentations pyyaml

echo "[$(date +%H:%M)] piper-sample-generator holen"
[ -d piper-sample-generator ] || git clone -q https://github.com/rhasspy/piper-sample-generator
echo "[$(date +%H:%M)] Torch (CPU) für die Beispielerzeugung"
./venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cpu
./venv/bin/pip install -q -r piper-sample-generator/requirements.txt 2>/dev/null || true
echo "[$(date +%H:%M)] LibriTTS-Stimmmodell (~eine Datei) laden"
[ -f piper-sample-generator/models/en_US-libritts_r-medium.pt ] || \
  wget -q -O piper-sample-generator/models/en_US-libritts_r-medium.pt \
  'https://github.com/rhasspy/piper-sample-generator/releases/download/v2.0.0/en_US-libritts_r-medium.pt'

# German Piper voices (models/de/*.onnx) generate the synthetic
# positive examples in train_wakeword.py. They are model files (no
# private data), but live under generated/ and are therefore not in the package.
# Give a hint if they are missing -- see LIESMICH.md.
if [ ! -d piper-sample-generator/models/de ] || \
   [ -z "$(ls piper-sample-generator/models/de/*.onnx 2>/dev/null)" ]; then
  echo "[$(date +%H:%M)] HINWEIS: deutsche Piper-Stimmen unter"
  echo "   piper-sample-generator/models/de/ fehlen -- siehe LIESMICH.md"
  echo "   (ohne sie kann train_wakeword.py keine synthetischen Beispiele bauen)."
fi
echo "[$(date +%H:%M)] FERTIG Setup"
