#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- naechtliche Wake-Word-Aktualisierung ("Nemo")
# -----------------------------------------------------------------------------
# Datei : services/ki/wakeword/naechtliche-aktualisierung.sh
#         (Paket-Vorlage; wird nach /Mnemosyneum/generated/wakeword/ ausgerollt)
# Zweck : Nachts pruefen, ob NEUE echte Aufnahmen vorliegen (Aufnahmeseite).
#         Wenn ja: Modell neu trainieren (synthetisch + ALLE echten Stimmen,
#         GPU mit CPU-Fallback), Firmware bauen und per OTA auf die Voice PE.
#         Die getunte Erkennungsschwelle (nemo.json) bleibt erhalten -- nur das
#         Modell (.tflite) wird ersetzt.
# Lauf  : per systemd-Timer (mnemosyneum-wakeword-update.timer), taeglich nachts.
# Marker: .letzte-aktualisierung speichert die Gesamtzahl echter Aufnahmen
#         (Positive + Negative) beim letzten erfolgreichen Lauf -- nur bei MEHR
#         wird neu trainiert. So loest auch neues NEGATIV-Material (gegen
#         Fehlausloeser) ein Neutraining aus, nicht nur neue Weckwort-Aufnahmen.
# Privat: Die OTA-Ziel-IP der Voice PE steht NICHT hier (LAN-Adresse gehoert
#         nicht ins Paket/Git), sondern in der nicht paketierten Zugangsdatei
#         config/mnemo/zugaenge/voice-pe-nemo.json (Feld "geraet_ip").
# =============================================================================
set -u
cd /Mnemosyneum/generated/wakeword || exit 1

VPE="/opt/voice-pe-nemo"
IMG="ghcr.io/esphome/esphome:latest"
MARKER=".letzte-aktualisierung"
ZUGANG="/Mnemosyneum/config/mnemo/zugaenge/voice-pe-nemo.json"
LOG() { echo "[$(date '+%F %T')] $*"; }

# --- 0. OTA-Ziel (Geraete-IP) aus der nicht paketierten Zugangsdatei lesen ----
# Die LAN-IP ist privat und darf nicht ins Git/Paket; sie wird zur Laufzeit aus
# config/mnemo/zugaenge/voice-pe-nemo.json (Feld "geraet_ip") geholt.
GERAET_IP=$(python3 -c "import json,sys;print(json.load(open('$ZUGANG')).get('geraet_ip',''))" 2>/dev/null)
if [ -z "$GERAET_IP" ]; then
  LOG "FEHLER: OTA-Ziel fehlt. Bitte in $ZUGANG das Feld \"geraet_ip\" (IP der Voice PE) setzen."
  exit 1
fi

# --- 1. Neue Aufnahmen? ------------------------------------------------------
# Positive (Weckwort) und Negative (gegen Fehlausloeser) zaehlen; der Marker
# vergleicht die Summe, damit auch neues Negativ-Material ein Training ausloest.
POS=$(find samples_real/nemo -name '*.wav' 2>/dev/null | wc -l)
NEG=$(find samples_real_negativ -name '*.wav' 2>/dev/null | wc -l)
ANZAHL=$((POS + NEG))
VORHER=$(cat "$MARKER" 2>/dev/null || echo 0)
LOG "echte Aufnahmen: $POS Positiv + $NEG Negativ = $ANZAHL (zuletzt trainiert mit: $VORHER)"
if [ "$POS" -lt 20 ]; then LOG "unter 20 Weckwort-Aufnahmen -- nichts zu tun."; exit 0; fi
if [ "$ANZAHL" -le "$VORHER" ]; then LOG "keine neuen Aufnahmen -- nichts zu tun."; exit 0; fi

# schon ein Lauf aktiv? dann abbrechen (der naechste Timer greift wieder)
if pgrep -f "train_wakeword.py" >/dev/null 2>&1; then LOG "Training laeuft bereits -- Abbruch."; exit 0; fi

# --- 2. Neu trainieren (synthetisch behalten, echte+Modell neu) --------------
# Echte Samples + deren Features + Modell loeschen erzwingt frische Einbindung
# ALLER aktuellen Aufnahmen; die teure synthetische Basis bleibt bestehen.
LOG "Training startet (kombiniert, GPU mit CPU-Fallback) ..."
rm -rf samples_nemo_echt_echt features_nemo_echt_echt \
       samples_nemo_echt_negativ features_nemo_echt_negativ \
       trained_models/nemo_echt config_nemo_echt.yaml \
       ergebnis/nemo_echt.tflite ergebnis/nemo_echt.json 2>/dev/null
./venv/bin/python train_wakeword.py nemo_echt nemo Nemo nemo
if [ ! -f ergebnis/nemo_echt.tflite ]; then LOG "FEHLER: kein Modell erzeugt -- Abbruch."; exit 1; fi

# --- 3. Aufs Geraet bringen (Schwelle beibehalten) ---------------------------
cp ergebnis/nemo_echt.tflite "$VPE/model/nemo.tflite"
# Modell-Server fuer den Firmware-Build sicherstellen
curl -s -m2 http://127.0.0.1:8099/nemo.json -o /dev/null 2>/dev/null \
  || ( cd "$VPE/model" && setsid python3 -m http.server 8099 --bind 127.0.0.1 >/dev/null 2>&1 </dev/null & sleep 1 )
LOG "Firmware bauen ..."
if ! docker run --rm --network host -v "$VPE/fw:/config" "$IMG" \
      compile /config/home-assistant-voice.factory.yaml >/tmp/wakeword-build.log 2>&1; then
  LOG "FEHLER: Build fehlgeschlagen ($(tail -1 /tmp/wakeword-build.log))."; exit 1
fi
LOG "OTA auf $GERAET_IP ..."
if docker run --rm --network host -v "$VPE/fw:/config" "$IMG" \
      upload /config/home-assistant-voice.factory.yaml --device "$GERAET_IP" 2>&1 | grep -qa "OTA successful"; then
  echo "$ANZAHL" > "$MARKER"
  LOG "FERTIG -- neues Modell mit $ANZAHL Aufnahmen aufgespielt."
else
  LOG "FEHLER: OTA fehlgeschlagen (Geraet offline?)."; exit 1
fi
