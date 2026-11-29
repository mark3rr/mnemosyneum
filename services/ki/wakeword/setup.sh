#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- Einrichtung der microWakeWord-Trainingsumgebung
# -----------------------------------------------------------------------------
# Datei : services/ki/wakeword/setup.sh (Paket-Vorlage)
#         Wird vom Installer nach /Mnemosyneum/generated/wakeword/ ausgerollt und
#         dort ausgefuehrt. Legt das venv an und holt alle Trainings-Werkzeuge.
# Warum : Das venv, die geklonten Repos und die Modelle sind REPRODUZIERBAR und
#         daher bewusst NICHT im Paket/Git (liegen unter generated/, gitignored).
#         Dieses Skript stellt sie bei Bedarf wieder her.
# Lauf  : einmalig; ./venv/bin/python wird danach von train_wakeword.py genutzt.
# =============================================================================
set -e
cd /Mnemosyneum/generated/wakeword

echo "[$(date +%H:%M)] venv anlegen"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip wheel

# microWakeWord-Quelle: wird per "pip install -e" eingebunden -> muss lokal
# vorliegen. Bei einer frischen Installation ist der Ordner noch nicht da,
# deshalb hier klonen (fehlte in der urspruenglichen Fassung).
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

# Deutsche Piper-Stimmen (models/de/*.onnx) erzeugen die synthetischen
# Positiv-Beispiele in train_wakeword.py. Sie sind Modell-Dateien (keine
# privaten Daten), liegen aber unter generated/ und sind daher nicht im Paket.
# Hinweis geben, falls sie fehlen -- siehe LIESMICH.md.
if [ ! -d piper-sample-generator/models/de ] || \
   [ -z "$(ls piper-sample-generator/models/de/*.onnx 2>/dev/null)" ]; then
  echo "[$(date +%H:%M)] HINWEIS: deutsche Piper-Stimmen unter"
  echo "   piper-sample-generator/models/de/ fehlen -- siehe LIESMICH.md"
  echo "   (ohne sie kann train_wakeword.py keine synthetischen Beispiele bauen)."
fi
echo "[$(date +%H:%M)] FERTIG Setup"
