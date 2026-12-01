#!/bin/bash
# =============================================================================
# gpu-fan-control.sh -- regelt den Lüfter der passiv gekühlten NVIDIA L4
# nach GPU-Temperatur statt nach CPU-Temperatur.
#
# Läuft als:   mnemosyneum-gpu-fan.service (Dauerdienst, root)
# Braucht:     nvidia-smi; Kernelmodul nct6687 (DKMS-Paket "nct6687d",
#              github.com/Fred78290/nct6687d) für den Nuvoton NCT6687D des
#              MSI B550M PRO-VDH. Der mitgelieferte Treiber nct6683 kann
#              nur lesen, nicht regeln.
# Hintergrund: Die L4 hat keinen eigenen Lüfter; der 3D-gedruckte Aufsatz mit
#              Noctua 60 mm hängt an SYS_FAN1. Die BIOS-Kurve folgt der CPU,
#              die L4 lag deshalb ohne Last schon bei 62 °C (2026-12-01).
# =============================================================================
set -u

# --- Einstellungen (per Umgebung überschreibbar, siehe Unit) -----------------
PWM_CHANNEL="${GPU_FAN_PWM:-3}"      # 3 = "System Fan #1" (per Test ermittelt)
TEMP_LOW="${GPU_FAN_TEMP_LOW:-45}"   # bis hier Mindestdrehzahl
TEMP_HIGH="${GPU_FAN_TEMP_HIGH:-75}" # ab hier Vollgas (L4 drosselt ab ~85 °C)
PWM_MIN="${GPU_FAN_PWM_MIN:-90}"     # ~35 %: Noctua läuft sicher an, kaum hörbar
PWM_MAX=255
INTERVAL=5                           # Sekunden; Kühlkörper reagiert träge
BIOS_AUTO=2                          # pwmN_enable: 1 = manuell, 2 = BIOS-Kurve

# --- Lüfterchip finden ------------------------------------------------------
# Die hwmon-Nummer ändert sich je nach Ladereihenfolge, daher über den Namen.
find_hwmon() {
  local h
  for h in /sys/class/hwmon/hwmon*; do
    [ "$(cat "$h/name" 2>/dev/null)" = nct6687 ] && { echo "$h"; return 0; }
  done
  return 1
}

HWMON=$(find_hwmon) || { echo "nct6687 nicht gefunden (Modul geladen?)" >&2; exit 1; }
PWM="$HWMON/pwm$PWM_CHANNEL"

# Beim Beenden die Regelung ans BIOS zurückgeben, damit der Lüfter nie auf
# einem alten manuellen Wert stehen bleibt.
restore_bios() { echo "$BIOS_AUTO" > "${PWM}_enable"; }
trap 'restore_bios; exit 0' TERM INT
trap restore_bios EXIT

echo 1 > "${PWM}_enable"

# --- Kurve: linear zwischen TEMP_LOW und TEMP_HIGH ---------------------------
pwm_for_temp() {
  local t=$1
  if   [ "$t" -le "$TEMP_LOW" ];  then echo "$PWM_MIN"
  elif [ "$t" -ge "$TEMP_HIGH" ]; then echo "$PWM_MAX"
  else echo $(( PWM_MIN + (t - TEMP_LOW) * (PWM_MAX - PWM_MIN) / (TEMP_HIGH - TEMP_LOW) ))
  fi
}

# --- Regelschleife -----------------------------------------------------------
while true; do
  # Bei mehreren GPUs zählt die heißeste (später zwei L4 an einem Aufsatz je Karte).
  temp=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)
  if [[ "$temp" =~ ^[0-9]+$ ]]; then
    echo "$(pwm_for_temp "$temp")" > "$PWM"
  else
    # Kein Messwert (Treiber hängt, Karte weg): lieber laut als heiß.
    echo "$PWM_MAX" > "$PWM"
  fi
  sleep "$INTERVAL"
done
