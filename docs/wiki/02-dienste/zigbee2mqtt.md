# Zigbee2MQTT

Die Brücke zwischen deinen Zigbee-Funkgeräten (Lampen, Sensoren,
Schalter) und Home Assistant.

---

## Ziel

Nach diesem Artikel weißt du, wo du den Zigbee2MQTT-eigenen
Web-Zugang findest und was zu tun ist, wenn ein Gerät nicht mehr
reagiert.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar.

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Browser: `http://<Server-IP>:8080/` (Zigbee2MQTT-eigene
   Oberfläche, kein HTTPS).
2. Unter "Devices" siehst du alle gekoppelten Zigbee-Geräte und ihren
   Status.
3. Neue Geräte koppeln: "Permit join" aktivieren, Gerät in den
   Kopplungsmodus versetzen (siehe Geräteanleitung).

---

## Erfolgskontrolle

Deine Zigbee-Geräte erscheinen sowohl hier als auch in Home Assistant
mit aktuellem Status.

---

## Typische Fehler

- **Gerät "nicht erreichbar":** Funknetz baut sich nach einem Neustart
  neu auf — meist nach ein bis zwei Minuten von selbst gelöst.
- **Neues Gerät lässt sich nicht koppeln:** "Permit join" muss aktiv
  sein, während das Gerät selbst in den Kopplungsmodus versetzt wird
  (Timing).
- **Stick abgezogen oder kurz getrennt:** Zigbee2MQTT beendet sich dabei.
  Sobald der Stick wieder steckt, startet eine udev-Regel den Container
  automatisch neu (`99-mnemosyneum-zigbee.rules` →
  `mnemosyneum-zigbee-reconnect`). Docker allein schafft das nicht: Sein
  Neustartversuch kommt, solange der Stick noch fehlt, und danach gibt es
  auf. Prüfen mit `journalctl -u mnemosyneum-zigbee-reconnect`.

---

## Rückgängig machen

Ein Gerät kann unter "Devices" → Gerät auswählen → "Remove" wieder
entfernt werden.

---

## Dienst-Referenz

### Zweck

Zigbee-Funkbrücke — übersetzt zwischen dem Zigbee-Funkprotokoll (über
einen USB-Dongle) und MQTT, damit Home Assistant die Geräte steuern
kann.

### Architektur und Einordnung

Läuft im Docker-Host-Netzwerk mit direktem USB-Passthrough des
Zigbee-Dongles — kein Docker-Bridge-Netzwerk, da der USB-Gerätezugriff
das erfordert.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `http://192.168.178.10:8080/` (kein TLS) |
| Ports | `:8080` (Host-Netzwerk, Web-Frontend) |
| Compose-Datei | `compose/smarthome/zigbee2mqtt.yml` |
| Containername | `zigbee2mqtt` |
| Image | `koenkk/zigbee2mqtt:latest` |
| Netzwerke | Host-Netzwerk (`network_mode: host`) |
| Datenverzeichnisse | `services/smarthome/zigbee2mqtt/data` |
| Bind Mounts / Volumes | USB-Passthrough: `/dev/serial/by-id/usb-Itead_Sonoff_Zigbee_3.0_USB_Dongle_Plus_V2_...` → `/dev/ttyUSB0` |

### Backup und Wiederherstellung

`services/smarthome/zigbee2mqtt/data` (Geräte-Pairing-Datenbank,
Netzwerkschlüssel) liegt in Git, mit zwei Ausnahmen: `database.db` und
`state.json` sind bewusst per `.gitignore` ausgeschlossen (Laufzeitdaten,
siehe `docs/SYSTEM.md`). Bei Verlust dieser beiden Dateien müssen alle
Zigbee-Geräte neu gekoppelt werden.

### Benutzerverwaltung

Kein Login auf der Weboberfläche.

### Passwortverwaltung

Entfällt.

### API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Nicht hinter `mnemo-proxy` — direkt auf `:8080` erreichbar, kein TLS.

### Abhängigkeiten

[MQTT/Mosquitto](mqtt.md) (Nachrichtenvermittlung an Home Assistant),
physischer USB-Zigbee-Dongle (Sonoff Zigbee 3.0 USB Dongle Plus V2).

### Healthcheck

Kein Docker-Healthcheck definiert.

### Updateprozess

```bash
docker compose -p smarthome -f compose/smarthome/zigbee2mqtt.yml pull
docker compose -p smarthome -f compose/smarthome/zigbee2mqtt.yml up -d
```

### Wartungsaufgaben

Siehe „Typische Fehler" oben.

### Troubleshooting

Bei anhaltenden Problemen: `docker logs zigbee2mqtt` auf
Funkprotokoll-Fehler prüfen; USB-Dongle-Verbindung physisch prüfen.

### Bekannte Einschränkungen

Kein TLS (nur im LAN erreichbar). Kein Docker-Healthcheck.

---

## Weiterführende Artikel

- [MQTT/Mosquitto](mqtt.md) — die Nachrichtenvermittlung dahinter
- [Home Assistant](home-assistant.md) — wo die Geräte tatsächlich
  gesteuert werden
- [Glossar](../05-referenz/glossar.md) — Begriff "Zigbee"
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
