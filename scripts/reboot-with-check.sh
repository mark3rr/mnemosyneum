#!/usr/bin/env bash
# Planned host restart with automatic follow-up check (ADR-0104).
#
#   sudo scripts/reboot-with-check.sh [--after-unit <unit>] [--report <file.md>]
#
# 1. Creates a one-off boot unit mnemosyneum-post-reboot-check.service
#    that runs scripts/post-reboot-check.sh after startup, writes the result
#    to --report (default: /var/log/mnemosyneum-post-reboot-check.md)
#    and then removes itself.
# 2. Starts a transient unit that waits until --after-unit (e.g. the
#    running mnemo job that triggers this restart) has finished and no
#    knowledge pipeline is running any more (mnemo-wissen-*, mnemo-adr*, mnemo-wiki-pipeline-*, knowledge
#    pipeline) -- at most 3 h, otherwise no restart -- and then reboots.
#
# So the restart aborts neither the triggering job (status CANCELLED) nor
# a pipeline.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
AFTER=""
REPORT="/var/log/mnemosyneum-post-reboot-check.md"
while [ $# -gt 0 ]; do
  case "$1" in
    --after-unit) AFTER="$2"; shift 2 ;;
    --report) REPORT="$2"; shift 2 ;;
    *) echo "Unbekannte Option: $1" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" = 0 ] || { echo "Bitte mit sudo ausführen." >&2; exit 1; }

UNIT=/etc/systemd/system/mnemosyneum-post-reboot-check.service
cat > "$UNIT" <<EOF
[Unit]
Description=Mnemosyneum: einmalige Nachkontrolle nach Neustart (ADR-0104)
Wants=network-online.target
After=network-online.target docker.service mnemo-job-api.service

[Service]
Type=oneshot
TimeoutStartSec=900
ExecStart=-$REPO/scripts/post-reboot-check.sh $REPORT
ExecStopPost=/bin/sh -c 'systemctl disable mnemosyneum-post-reboot-check.service; rm -f $UNIT; systemctl daemon-reload'

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable mnemosyneum-post-reboot-check.service

WAITER='
end=$(( $(date +%s) + 10800 ))
busy() {
  [ -n "'"$AFTER"'" ] && systemctl is-active --quiet "'"$AFTER"'" && return 0
  systemctl list-units "mnemo-wissen-*" "mnemo-adr*" "mnemo-knowledge*" "mnemo-wiki-pipeline-*" --type=service --state=active --no-legend --plain | grep -q . && return 0
  pgrep -f "[k]nowledge-pipeline-run[.]sh" >/dev/null && return 0
  return 1
}
while busy; do
  if [ "$(date +%s)" -ge "$end" ]; then echo "Abbruch: nach 3 h noch beschaeftigt, kein Neustart"; systemctl disable mnemosyneum-post-reboot-check.service; exit 1; fi
  sleep 10
done
sleep 20
echo "Neustart jetzt (ADR-0104)"
systemctl reboot
'
systemd-run --unit=mnemosyneum-reboot-waiter --description="Mnemosyneum: Neustart nach Jobende (ADR-0104)" \
  /bin/bash -c "$WAITER"
echo "Neustart geplant: wartet auf ${AFTER:-nichts} und laufende Pipelines; Nachkontrolle -> $REPORT"
