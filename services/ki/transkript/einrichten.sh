#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- Einrichtung des Host-Transkript-Dienstes
# -----------------------------------------------------------------------------
# Datei : services/ki/transkript/einrichten.sh
# Zweck : Legt den eigenen, unprivilegierten Benutzer mnemo-transkript und
#         dessen Arbeitsbereich /var/lib/mnemo-transkript an und stellt sicher,
#         dass das Whisper-Modell "small" im HF-Cache dieses Benutzers liegt.
#         MUSS vor mnemo-transkript.service laufen, sonst scheitert die Unit
#         an "User=" bzw. am fehlenden Modell (die Unit laeuft offline).
# Aufruf: vom Installer (scripts/install/mnemosyneum-install.sh, Abschnitt
#         services) vor der systemd-Unit-Schleife. Idempotent.
# Abh.  : Python-Paket faster-whisper (installiert der Installer ohnehin),
#         Internet NUR beim ersten Mal, falls das Modell noch nirgends im
#         HF-Cache liegt (dann wird es einmalig von Hugging Face geladen).
# ADR   : globale Regel "Fremde Daten strikt abkapseln" -- eigener Benutzer.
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
# Falls immer noch nicht da: als Dienstbenutzer einmalig laden (Internet).
if [ ! -d "$ZIEL" ]; then
  sudo -u "$BENUTZER" env "HF_HOME=$HF" python3 -I -c \
    "from faster_whisper import WhisperModel; WhisperModel('$MODELL', device='cpu', compute_type='int8')" \
    || { echo "WARN: Whisper-Modell '$MODELL' konnte nicht bereitgestellt werden (kein Cache, kein Internet)"; exit 0; }
fi
echo "ok: Transkript-Dienst eingerichtet (Benutzer $BENUTZER, Modell $MODELL)"
