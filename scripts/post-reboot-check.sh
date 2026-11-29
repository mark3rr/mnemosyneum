#!/usr/bin/env bash
# Follow-up check after a host restart (ADR-0104, checklist from
# docs/TODO.md "Neustart in Kernel 6.12.95 + erster echter Reboot-Test").
#
# Read-only: checks kernel, GPU (host + Ollama container), container
# health, failed units, our own services/timers, LED/CPU unit,
# TLS (scripts/tls-check.sh) and dashboard telemetry. Waits up to
# WAIT_SECONDS (default 600) for all containers to be "healthy".
#
# Usage (root, because of docker/journal):  sudo scripts/post-reboot-check.sh [output.md]
# Without an argument the report goes to stdout. Exit 0 = all OK, 1 = findings.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-/dev/stdout}"
WAIT_SECONDS="${WAIT_SECONDS:-600}"
FAIL=0
LINES=()

ok()   { LINES+=("- OK: $*"); }
bad()  { LINES+=("- **FEHLER:** $*"); FAIL=1; }
info() { LINES+=("- Info: $*"); }

# 1) Containers: wait until none is "starting"/"unhealthy" any more
deadline=$(( $(date +%s) + WAIT_SECONDS ))
while :; do
  # ready = "Up ... (healthy)" or "Up ..." without health check info;
  # not ready = stopped, "(health: starting)" or "(unhealthy)"
  notready=$(docker ps -a --format '{{.Names}} {{.Status}}' | grep -v -E ' Up [^(]*(\(healthy\))?$' || true)
  [ -z "$notready" ] && break
  [ "$(date +%s)" -ge "$deadline" ] && break
  sleep 10
done

info "Uptime: $(uptime -p), geprüft $(date -Iseconds)"
newest=$(ls /boot/vmlinuz-* | sed 's|/boot/vmlinuz-||' | sort -V | tail -1)
[ "$(uname -r)" = "$newest" ] && ok "Kernel $(uname -r) (neuester installierter)" || bad "Kernel $(uname -r) läuft, neuester installierter ist $newest"
[ -e /var/run/reboot-required ] && bad "/var/run/reboot-required existiert noch" || ok "kein Neustart mehr ausstehend"

total=$(docker ps -a -q | wc -l)
if [ -z "$notready" ]; then
  ok "alle $total Container laufen (healthy bzw. ohne Healthcheck: Up)"
else
  bad "Container nicht bereit nach ${WAIT_SECONDS}s: $(echo "$notready" | tr '\n' ';')"
fi

# 2) GPU -- only check where an NVIDIA card is installed; without a GPU Ollama computes
#    on the CPU (compose/ki/ollama.cpu.yml, ADR-0110)
if lspci 2>/dev/null | grep -qi 'vga.*nvidia\|3d.*nvidia'; then
  if nvidia-smi -L >/dev/null 2>&1; then ok "Host-GPU: $(nvidia-smi -L | head -1)"; else bad "nvidia-smi auf dem Host schlägt fehl"; fi
  if docker exec ollama nvidia-smi -L >/dev/null 2>&1; then ok "GPU im Ollama-Container sichtbar"; else bad "GPU im Ollama-Container nicht sichtbar"; fi
else
  info "keine NVIDIA-GPU -- KI läuft auf dem Prozessor"
fi

# 3) systemd
failed=$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')
[ -z "$failed" ] && ok "systemctl --failed leer" || bad "fehlgeschlagene Units: $failed"
# LED and CPU unit only exist where the installer set them up
# (RGB hardware or CPU with EPP) -- otherwise don't count as an error
for u in docker mnemo-job-api mnemo-ask-api mnemo-tts-bridge mnemosyneum-mdns-publish \
         mnemosyneum-leds-off mnemosyneum-cpu-power; do
  case "$u" in mnemosyneum-leds-off|mnemosyneum-cpu-power)
    [ -f "/etc/systemd/system/$u.service" ] || { info "$u nicht eingerichtet (Hardware fehlt)"; continue; } ;;
  esac
  systemctl is-active --quiet "$u" && ok "$u aktiv" || bad "$u nicht aktiv"
done
for t in $(systemctl list-unit-files 'mnemosyneum-*.timer' --no-legend | awk '$2=="enabled"{print $1}'); do
  systemctl is-active --quiet "$t" && ok "$t aktiv" || bad "$t nicht aktiv"
done
if [ -f /etc/systemd/system/mnemosyneum-cpu-power.service ]; then
  epp=$(cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference 2>/dev/null || echo "?")
  [ "$epp" = "balance_power" ] && ok "CPU-EPP balance_power" || bad "CPU-EPP ist '$epp' (erwartet balance_power)"
fi

# 4) TLS + Dashboard
if "$REPO/scripts/tls-check.sh" >/tmp/post-reboot-tls.log 2>&1; then ok "scripts/tls-check.sh erfolgreich"; else bad "scripts/tls-check.sh meldet Fehler (siehe /tmp/post-reboot-tls.log)"; fi
# Via the port address :1443 (ADR-0080) instead of a host name: it exists
# on every installation, names like mnemo-start.<home network> don't
code=$(curl -sk -o /dev/null -w '%{http_code}' https://localhost:1443/api/stats)
[ "$code" = "200" ] && ok "Dashboard-Telemetrie /api/stats 200" || bad "Dashboard-Telemetrie /api/stats -> $code"

{
  echo "# Nachkontrolle nach Neustart"
  echo
  printf '%s\n' "${LINES[@]}"
  echo
  [ "$FAIL" = 0 ] && echo "**Ergebnis: alles OK.**" || echo "**Ergebnis: Befunde, siehe oben.**"
  echo
  echo "Sichtkontrolle von Hand: Gehäuse-LEDs aus (ADR-0083)."
} > "$OUT"
exit "$FAIL"
