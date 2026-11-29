#!/usr/bin/env bash
# Geplanter Host-Neustart mit automatischer Nachkontrolle (ADR-0104).
#
#   sudo scripts/reboot-with-check.sh [--after-unit <unit>] [--report <datei.md>]
#
# 1. Legt eine einmalige Boot-Unit mnemosyneum-post-reboot-check.service an,
#    die nach dem Start scripts/post-reboot-check.sh ausführt, das Ergebnis
#    nach --report schreibt (Standard: /var/log/mnemosyneum-post-reboot-check.md)
#    und sich danach selbst entfernt.
# 2. Startet eine transiente Unit, die wartet, bis --after-unit (z. B. der
#    laufende mnemo-Job, der diesen Neustart auslöst) beendet ist und keine
#    Wissens-Pipeline mehr läuft (mnemo-wissen-*, mnemo-adr*, mnemo-wiki-pipeline-*, Knowledge-
#    Pipeline) -- höchstens 3 h, sonst kein Neustart -- und dann rebootet.
#
# So bricht der Neustart weder den auslösenden Job (Status CANCELLED) noch
# eine Pipeline ab.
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
