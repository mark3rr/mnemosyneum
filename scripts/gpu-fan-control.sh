#!/bin/bash
# =============================================================================
# gpu-fan-control.sh -- drives the fan of the passively cooled NVIDIA L4
# by GPU temperature instead of CPU temperature.
#
# Runs as:     mnemosyneum-gpu-fan.service (long-running, root)
# Requires:    nvidia-smi; kernel module nct6687 (DKMS package "nct6687d",
#              github.com/Fred78290/nct6687d) for the Nuvoton NCT6687D of the
#              MSI B550M PRO-VDH. The in-kernel nct6683 is read-only.
# Background:  The L4 has no fan of its own; the 3D-printed shroud with a
#              Noctua 60 mm sits on SYS_FAN1. The BIOS curve follows the CPU,
#              so the idle L4 already sat at 62 degC (2026-12-01).
# =============================================================================
set -u

# --- Settings (overridable via environment) ----------------------------------
PWM_CHANNEL="${GPU_FAN_PWM:-3}"      # 3 = "System Fan #1" (found by spin-up test)
TEMP_LOW="${GPU_FAN_TEMP_LOW:-45}"   # minimum speed up to here
TEMP_HIGH="${GPU_FAN_TEMP_HIGH:-75}" # full speed from here (L4 throttles ~85 degC)
PWM_MIN="${GPU_FAN_PWM_MIN:-90}"     # ~35 %: Noctua starts reliably, barely audible
PWM_MAX=255
INTERVAL=5                           # seconds; the heatsink reacts slowly
BIOS_AUTO=2                          # pwmN_enable: 1 = manual, 2 = BIOS curve

# --- Locate the fan controller -----------------------------------------------
# The hwmon index depends on module load order, so match by name.
find_hwmon() {
  local h
  for h in /sys/class/hwmon/hwmon*; do
    [ "$(cat "$h/name" 2>/dev/null)" = nct6687 ] && { echo "$h"; return 0; }
  done
  return 1
}

HWMON=$(find_hwmon) || { echo "nct6687 not found (module loaded?)" >&2; exit 1; }
PWM="$HWMON/pwm$PWM_CHANNEL"

# Hand control back to the BIOS on exit so the fan never stays stuck on a
# stale manual value.
restore_bios() { echo "$BIOS_AUTO" > "${PWM}_enable"; }
trap 'restore_bios; exit 0' TERM INT
trap restore_bios EXIT

echo 1 > "${PWM}_enable"

# --- Curve: linear between TEMP_LOW and TEMP_HIGH ----------------------------
pwm_for_temp() {
  local t=$1
  if   [ "$t" -le "$TEMP_LOW" ];  then echo "$PWM_MIN"
  elif [ "$t" -ge "$TEMP_HIGH" ]; then echo "$PWM_MAX"
  else echo $(( PWM_MIN + (t - TEMP_LOW) * (PWM_MAX - PWM_MIN) / (TEMP_HIGH - TEMP_LOW) ))
  fi
}

# --- Control loop ------------------------------------------------------------
while true; do
  # With several GPUs the hottest one wins (a second L4 is planned).
  temp=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)
  if [[ "$temp" =~ ^[0-9]+$ ]]; then
    echo "$(pwm_for_temp "$temp")" > "$PWM"
  else
    # No reading (driver hung, card gone): rather loud than hot.
    echo "$PWM_MAX" > "$PWM"
  fi
  sleep "$INTERVAL"
done
