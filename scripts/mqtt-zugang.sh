#!/usr/bin/env bash
# =============================================================================
# MQTT access: Mosquitto with authentication instead of anonymous (ADR-0112)
# =============================================================================
# Usage:   sudo bash scripts/mqtt-zugang.sh            # create or complete
#          sudo bash scripts/mqtt-zugang.sh --home-assistant
#                     # also switch Home Assistant's MQTT integration
#                     # to user/password (HA is stopped briefly)
#          Also from mnemosyneum-install.sh (phase stacks, before the broker starts).
#
# Why: the broker runs with network_mode: host -- port 1883 is open in the whole
# home network. Without authentication any device on the WiFi can switch Zigbee devices
# and read all states (Nuclei finding "unauth-mqtt-broker",
# security check ADR-0111).
#
# What the script does (idempotent -- existing passwords stay):
#   1. one user with a random password per service:  homeassistant, zigbee2mqtt
#      plain text only in config/mnemo/mqtt-zugang.secret (0600, not in Git)
#   2. password file services/smarthome/mosquitto/config/passwd (hashed,
#      generated with mosquitto_passwd from exactly the image of the compose file)
#   3. Zigbee2MQTT: data/secret.yaml + references (!secret) in configuration.yaml
#   4. optionally Home Assistant (see above)
# The container's health check uses a second listener only on
# 127.0.0.1:1884, anonymous there, but only writing to the topic "healthcheck"
# (see services/smarthome/mosquitto/config/mosquitto.conf).
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
GEHEIM="$REPO/config/mnemo/mqtt-zugang.secret"
MQ="$REPO/services/smarthome/mosquitto/config"
Z2M="$REPO/services/smarthome/zigbee2mqtt/data"
HA_EINTRAEGE="$REPO/services/smarthome/homeassistant/config/.storage/core.config_entries"
BENUTZER=(homeassistant zigbee2mqtt)
MOSQUITTO_UID=1883              # user "mosquitto" in the official image

ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
info() { printf '  · %s\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Bitte mit sudo ausführen." >&2; exit 1; }

# --- 1. Passwords (keep existing ones) -------------------------------------------
mkdir -p "$(dirname "$GEHEIM")"; touch "$GEHEIM"; chmod 600 "$GEHEIM"
passwort_von() { grep -E "^$1=" "$GEHEIM" | head -1 | cut -d= -f2-; }
for b in "${BENUTZER[@]}"; do
  if [ -z "$(passwort_von "$b")" ]; then
    # only letters/digits: ends up in YAML and JSON, special characters would need quoting
    echo "$b=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)" >> "$GEHEIM"
    ok "Passwort für $b erzeugt"
  fi
done

# --- 2. Password file with the image from the compose file ------------------------
IMAGE=$(awk '/image:/ {print $2; exit}' "$REPO/compose/smarthome/mosquitto.yml")
# Permissions as the BROKER requires them (future versions otherwise refuse
# to load): readable by the owner only, owner and group mosquitto.
# mosquitto_passwd (running as root) wants root as owner and
# warns because of that -- but the broker is what matters, the warning is filtered.
sichere_rechte() { chown "$MOSQUITTO_UID:$MOSQUITTO_UID" "$@"; chmod 600 "$@"; }
install -m 600 /dev/null "$MQ/passwd.neu"; sichere_rechte "$MQ/passwd.neu"
for b in "${BENUTZER[@]}"; do
  docker run --rm -v "$MQ:/m" "$IMAGE" mosquitto_passwd -b /m/passwd.neu "$b" "$(passwort_von "$b")" 2>&1 | grep -v -e "^Adding password" -e "^Warning: File" || true
done
mv "$MQ/passwd.neu" "$MQ/passwd"
sichere_rechte "$MQ/acl-lokal"
ok "Passwortdatei für ${#BENUTZER[@]} Benutzer geschrieben"

# --- 3. Zigbee2MQTT ---------------------------------------------------------------
if [ -f "$Z2M/configuration.yaml" ]; then
  printf 'mqtt_user: zigbee2mqtt\nmqtt_password: %s\n' "$(passwort_von zigbee2mqtt)" > "$Z2M/secret.yaml"
  chmod 600 "$Z2M/secret.yaml"
  # insert user/password directly under "mqtt:", if not present yet
  python3 - "$Z2M/configuration.yaml" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
if "!secret mqtt_password" not in s:
    s = re.sub(r"^(mqtt:\n(?:  .*\n)*?)(  server:.*\n)",
               lambda m: m.group(1) + m.group(2) + "  user: '!secret mqtt_user'\n  password: '!secret mqtt_password'\n",
               s, count=1, flags=re.M)
    p.write_text(s)
PY
  ok "Zigbee2MQTT: Zugang über data/secret.yaml"
else
  info "Zigbee2MQTT nicht eingerichtet -- übersprungen"
fi

# --- 4. Home Assistant (only on request, HA has to stop briefly for it) -----------
if [ "${1:-}" = "--home-assistant" ]; then
  [ -f "$HA_EINTRAEGE" ] || { info "Home Assistant ohne Einträge -- MQTT-Integration in der Oberfläche mit Benutzer homeassistant anlegen"; exit 0; }
  docker stop homeassistant >/dev/null
  cp -p "$HA_EINTRAEGE" "$HA_EINTRAEGE.vor-mqtt-zugang"
  python3 - "$HA_EINTRAEGE" "$(passwort_von homeassistant)" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); d = json.loads(p.read_text()); n = 0
for e in d["data"]["entries"]:
    if e["domain"] == "mqtt":
        e["data"].update(username="homeassistant", password=sys.argv[2]); n += 1
p.write_text(json.dumps(d, indent=2, ensure_ascii=False))
print(f"  ✓ Home Assistant: {n} MQTT-Eintrag/Einträge umgestellt")
PY
  docker start homeassistant >/dev/null
fi
ok "Fertig. Broker neu starten: docker compose -p smarthome -f compose/smarthome/mosquitto.yml up -d"
