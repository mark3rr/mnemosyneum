#!/usr/bin/env bash
# =============================================================================
# MQTT-Zugang: Mosquitto mit Anmeldung statt anonym (ADR-0112)
# =============================================================================
# Aufruf:  sudo bash scripts/mqtt-zugang.sh            # anlegen bzw. ergänzen
#          sudo bash scripts/mqtt-zugang.sh --home-assistant
#                     # zusätzlich die MQTT-Integration von Home Assistant
#                     # auf Benutzer/Passwort umstellen (HA wird kurz gestoppt)
#          Auch aus mnemosyneum-install.sh (Phase stacks, vor dem Broker-Start).
#
# Warum: Der Broker läuft mit network_mode: host -- Port 1883 ist im ganzen
# Heimnetz offen. Ohne Anmeldung kann jedes Gerät im WLAN Zigbee-Geräte
# schalten und alle Zustände mitlesen (Nuclei-Fund "unauth-mqtt-broker",
# Sicherheitscheck ADR-0111).
#
# Was das Skript tut (idempotent -- vorhandene Passwörter bleiben):
#   1. je Dienst ein Benutzer mit Zufallspasswort:  homeassistant, zigbee2mqtt
#      Klartext nur in config/mnemo/mqtt-zugang.secret (0600, nicht in Git)
#   2. Passwortdatei services/smarthome/mosquitto/config/passwd (gehasht,
#      mit mosquitto_passwd aus genau dem Image der Compose-Datei erzeugt)
#   3. Zigbee2MQTT: data/secret.yaml + Verweise (!secret) in configuration.yaml
#   4. optional Home Assistant (siehe oben)
# Der Healthcheck des Containers nutzt einen zweiten Listener nur auf
# 127.0.0.1:1884, dort anonym, aber nur Schreiben auf das Thema "healthcheck"
# (siehe services/smarthome/mosquitto/config/mosquitto.conf).
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
GEHEIM="$REPO/config/mnemo/mqtt-zugang.secret"
MQ="$REPO/services/smarthome/mosquitto/config"
Z2M="$REPO/services/smarthome/zigbee2mqtt/data"
HA_EINTRAEGE="$REPO/services/smarthome/homeassistant/config/.storage/core.config_entries"
BENUTZER=(homeassistant zigbee2mqtt)
MOSQUITTO_UID=1883              # Benutzer "mosquitto" im offiziellen Image

ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
info() { printf '  · %s\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Bitte mit sudo ausführen." >&2; exit 1; }

# --- 1. Passwörter (vorhandene behalten) -----------------------------------------
mkdir -p "$(dirname "$GEHEIM")"; touch "$GEHEIM"; chmod 600 "$GEHEIM"
passwort_von() { grep -E "^$1=" "$GEHEIM" | head -1 | cut -d= -f2-; }
for b in "${BENUTZER[@]}"; do
  if [ -z "$(passwort_von "$b")" ]; then
    # nur Buchstaben/Ziffern: landet in YAML und JSON, Sonderzeichen bräuchten Quoting
    echo "$b=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)" >> "$GEHEIM"
    ok "Passwort für $b erzeugt"
  fi
done

# --- 2. Passwortdatei mit dem Image aus der Compose-Datei -------------------------
IMAGE=$(awk '/image:/ {print $2; exit}' "$REPO/compose/smarthome/mosquitto.yml")
# Rechte, wie der BROKER sie verlangt (künftige Versionen verweigern sonst das
# Laden): nur für den Eigentümer lesbar, Eigentümer und Gruppe mosquitto.
# mosquitto_passwd (läuft als root) wünscht sich root als Eigentümer und
# warnt deshalb -- maßgeblich ist aber der Broker, die Warnung wird gefiltert.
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
  # user/password direkt unter "mqtt:" einfügen, falls noch nicht vorhanden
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

# --- 4. Home Assistant (nur auf Wunsch, HA muss dafür kurz stehen) -----------------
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
