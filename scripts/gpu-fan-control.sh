#!/bin/bash
# =============================================================================
# gpu-fan-control.sh -- drives a mainboard fan header by GPU temperature
# instead of the BIOS curve (which follows the CPU).
#
# Purpose:     Passively cooled data-centre GPUs have no fan of their own and
#              rely on airflow, e.g. from a shroud with a fan on a mainboard
#              header. The BIOS does not know the GPU temperature, so the card
#              runs hot while the CPU is idle.
# Runs as:     mnemosyneum-gpu-fan.service (long-running, root); the unit only
#              starts when the local config exists.
# Config:      /etc/mnemosyneum/gpu-fan.conf (shell variables, host-specific,
#              never in the repo/package): which hwmon chip and PWM channel,
#              optionally a kernel module to load and the curve.
# Requires:    nvidia-smi; a hwmon driver with writable pwmN/pwmN_enable.
#              Some boards' in-kernel sensor drivers are read-only and need an
#              additional (e.g. DKMS) driver -- see the wiki article.
# =============================================================================
set -u

CONFIG=/etc/mnemosyneum/gpu-fan.conf

# --- Defaults (overridden by the config) -------------------------------------
GPU_FAN_HWMON=""        # hwmon chip name as in /sys/class/hwmon/*/name (required)
GPU_FAN_PWM=""          # PWM channel(s) (required). One channel: follows the
                        # hottest GPU. Several ("3 2"): channel i follows GPU i.
GPU_FAN_MODULE=""       # optional kernel module to load first
GPU_FAN_CASE_PWM=""     # optional case-fan channel(s), e.g. "2": they follow the
                        # hotter of GPU and CPU so the card gets fresh air
GPU_FAN_CASE_MIN=110    # case-fan floor (~43 %), roughly the BIOS idle value
CPU_TEMP_LOW=50         # case-fan CPU curve: floor up to here (degC) ...
CPU_TEMP_HIGH=80        # ... full speed from here
GPU_FAN_TEMP_LOW=45     # minimum speed up to here (degC)
GPU_FAN_TEMP_HIGH=75    # full speed from here; datacentre GPUs throttle ~85 degC
GPU_FAN_PWM_MIN=90      # ~35 %: most PWM fans start reliably and stay quiet
PWM_MAX=255
INTERVAL=5              # seconds; heatsinks react slowly
BIOS_AUTO=2             # pwmN_enable: 1 = manual, 2 = firmware/BIOS curve

# shellcheck source=/dev/null
[ -r "$CONFIG" ] && . "$CONFIG"
if [ -z "$GPU_FAN_HWMON" ] || [ -z "$GPU_FAN_PWM" ]; then
  echo "GPU_FAN_HWMON/GPU_FAN_PWM not set in $CONFIG" >&2; exit 1
fi
[ -n "$GPU_FAN_MODULE" ] && modprobe "$GPU_FAN_MODULE"

# --- Locate the fan controller -----------------------------------------------
# The hwmon index depends on module load order, so match by name.
find_hwmon() {
  local h
  for h in /sys/class/hwmon/hwmon*; do
    [ "$(cat "$h/name" 2>/dev/null)" = "$GPU_FAN_HWMON" ] && { echo "$h"; return 0; }
  done
  return 1
}

HWMON=$(find_hwmon) || { echo "hwmon '$GPU_FAN_HWMON' not found" >&2; exit 1; }
read -ra CHANNELS <<< "$GPU_FAN_PWM"
read -ra CASE_CHANNELS <<< "$GPU_FAN_CASE_PWM"
for c in "${CHANNELS[@]}" "${CASE_CHANNELS[@]}"; do
  [ -w "$HWMON/pwm$c" ] || { echo "$HWMON/pwm$c is not writable (read-only driver?)" >&2; exit 1; }
done

# Hand control back to the BIOS on exit so no fan stays stuck on a stale
# manual value.
restore_bios() { local c; for c in "${CHANNELS[@]}" "${CASE_CHANNELS[@]}"; do echo "$BIOS_AUTO" > "$HWMON/pwm${c}_enable"; done; }
trap 'restore_bios; exit 0' TERM INT
trap restore_bios EXIT

for c in "${CHANNELS[@]}" "${CASE_CHANNELS[@]}"; do echo 1 > "$HWMON/pwm${c}_enable"; done

# --- Curve: linear between TEMP_LOW and TEMP_HIGH ----------------------------
pwm_for_temp() {
  local t=$1
  if   [ "$t" -le "$GPU_FAN_TEMP_LOW" ];  then echo "$GPU_FAN_PWM_MIN"
  elif [ "$t" -ge "$GPU_FAN_TEMP_HIGH" ]; then echo "$PWM_MAX"
  else echo $(( GPU_FAN_PWM_MIN + (t - GPU_FAN_TEMP_LOW) * (PWM_MAX - GPU_FAN_PWM_MIN) / (GPU_FAN_TEMP_HIGH - GPU_FAN_TEMP_LOW) ))
  fi
}

# Generic linear curve: value $1 between $2 (-> pwm $4) and $3 (-> 255).
linear() {
  local t=$1 lo=$2 hi=$3 min=$4
  if   [ "$t" -le "$lo" ]; then echo "$min"
  elif [ "$t" -ge "$hi" ]; then echo "$PWM_MAX"
  else echo $(( min + (t - lo) * (PWM_MAX - min) / (hi - lo) ))
  fi
}

# CPU temperature in whole degC from the first k10temp/coretemp sensor (0 if none).
cpu_temp() {
  local h
  for h in /sys/class/hwmon/hwmon*; do
    case "$(cat "$h/name" 2>/dev/null)" in
      k10temp|coretemp) echo $(( $(cat "$h/temp1_input") / 1000 )); return ;;
    esac
  done
  echo 0
}

# --- Control loop ------------------------------------------------------------
# A missing or non-numeric reading (driver hung, card gone) means full speed:
# rather loud than hot.
pwm_or_max() { [[ "${1:-}" =~ ^[0-9]+$ ]] && pwm_for_temp "$1" || echo "$PWM_MAX"; }

while true; do
  mapfile -t temps < <(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null)
  if [ "${#CHANNELS[@]}" -eq 1 ]; then
    hottest=$(printf '%s\n' "${temps[@]}" | sort -n | tail -1)
    pwm_or_max "$hottest" > "$HWMON/pwm${CHANNELS[0]}"
  else
    for i in "${!CHANNELS[@]}"; do
      pwm_or_max "${temps[$i]:-}" > "$HWMON/pwm${CHANNELS[$i]}"
    done
  fi
  # Case fans: the hotter demand of GPU and CPU wins, never below the floor.
  if [ "${#CASE_CHANNELS[@]}" -gt 0 ]; then
    hottest=$(printf '%s\n' "${temps[@]}" | sort -n | tail -1)
    if [[ "$hottest" =~ ^[0-9]+$ ]]; then
      gpu_need=$(linear "$hottest" "$GPU_FAN_TEMP_LOW" "$GPU_FAN_TEMP_HIGH" "$GPU_FAN_CASE_MIN")
    else
      gpu_need=$PWM_MAX
    fi
    cpu_need=$(linear "$(cpu_temp)" "$CPU_TEMP_LOW" "$CPU_TEMP_HIGH" "$GPU_FAN_CASE_MIN")
    case_pwm=$(( gpu_need > cpu_need ? gpu_need : cpu_need ))
    for c in "${CASE_CHANNELS[@]}"; do echo "$case_pwm" > "$HWMON/pwm$c"; done
  fi
  sleep "$INTERVAL"
done
