# MQTT (Mosquitto)

Die Nachrichtenzentrale zwischen Zigbee2MQTT und Home Assistant — kein
Dienst, den du direkt benutzt, aber einer, ohne den die Haussteuerung
nicht funktioniert.

---

## Ziel

Nach diesem Artikel verstehst du, welche Rolle Mosquitto spielt, und
weißt, wo du nachsiehst, wenn Zigbee-Geräte nicht mehr reagieren.

---

## Voraussetzungen

Keine besonderen Voraussetzungen — dieser Dienst wird nicht direkt
bedient, nur im Hintergrund genutzt.

---

## Was macht Mosquitto?

Mosquitto ist ein MQTT-Broker: eine Art digitales schwarzes Brett, auf
das Zigbee2MQTT Nachrichten über den Zustand jedes Zigbee-Geräts
schreibt ("Lampe X ist an"), und das Home Assistant liest, um
Automatisierungen auszulösen. Ohne Mosquitto könnten Zigbee2MQTT und
Home Assistant nicht miteinander sprechen.

---

## Typische Fehler

- **Zigbee-Geräte reagieren nicht, Home Assistant zeigt sie als
  "nicht verfügbar":** meist ein Problem bei Zigbee2MQTT oder der
  Zigbee-Bridge selbst, nicht bei Mosquitto — siehe
  [Zigbee2MQTT](zigbee2mqtt.md), [Home Assistant](home-assistant.md).
- **Mosquitto-Container läuft nicht:** `docker ps --filter
  name=mosquitto` prüfen, dann `docker logs mosquitto`.

---

## Rückgängig machen

Entfällt, weil dieser Artikel keine Änderungen beschreibt, die du
selbst vornimmst — Mosquitto läuft im Hintergrund ohne Nutzerinteraktion.

---

## Dienst-Referenz

### Zweck

MQTT-Broker (Nachrichtenvermittlung) zwischen Zigbee2MQTT und Home
Assistant.

### Architektur und Einordnung

Läuft im Docker-Host-Netzwerk wie Home Assistant und Zigbee2MQTT — alle
drei sprechen direkt über `localhost` miteinander, kein Docker-Bridge-
Netzwerk dazwischen.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Kein Web-UI — reines Nachrichtenprotokoll |
| Ports | `:1883` (Host-Netzwerk, Standard-MQTT-Port) |
| Compose-Datei | `compose/smarthome/mosquitto.yml` |
| Containername | `mosquitto` |
| Image | `eclipse-mosquitto:2` |
| Netzwerke | Host-Netzwerk (`network_mode: host`) |
| Datenverzeichnisse | `services/smarthome/mosquitto/{config,data,log}` |
| Bind Mounts / Volumes | wie Datenverzeichnisse, keine weiteren |

### Backup und Wiederherstellung

Konfiguration liegt in Git (`services/smarthome/mosquitto/config`,
sofern nicht anders vermerkt) — bei Verlust einfach neu gestartet, kein
wertvoller persistenter Zustand (reine Nachrichtenvermittlung, keine
Historie, die verloren gehen könnte).

### Benutzerverwaltung

Seit 14.11.2026 (ADR-0112) **nur mit Anmeldung** – je Dienst ein Benutzer:
`homeassistant` und `zigbee2mqtt`. Anonyme Verbindungen auf Port 1883
werden abgewiesen. Der Healthcheck nutzt einen zweiten Listener nur auf
`127.0.0.1:1884`: anonym, darf aber ausschließlich das Thema `healthcheck`
schreiben.

### Passwortverwaltung

`sudo bash scripts/mqtt-zugang.sh` legt Benutzer mit Zufallspasswort an
(vorhandene bleiben). Klartext nur in `config/mnemo/mqtt-zugang.secret`
(0600, nicht in Git), gehasht in `services/smarthome/mosquitto/config/passwd`.
Zigbee2MQTT liest seinen Zugang aus `data/secret.yaml` (`!secret`).
Home Assistant: Einstellungen → Geräte & Dienste → MQTT → neu konfigurieren
mit Benutzer `homeassistant` – oder `sudo bash scripts/mqtt-zugang.sh --home-assistant`
(stellt den vorhandenen Eintrag automatisch um, HA startet kurz neu).

**Neues Gerät** (z. B. ein ESP mit MQTT): Benutzer in `BENUTZER=(…)` im
Skript ergänzen, Skript ausführen, `docker restart mosquitto`.

### API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Nicht hinter `mnemo-proxy` — reines internes Protokoll zwischen
Diensten auf demselben Host, kein Browser-Zugriff.

### Abhängigkeiten

Wird von [Zigbee2MQTT](zigbee2mqtt.md) und [Home Assistant](home-assistant.md)
genutzt, hat selbst keine Abhängigkeiten.

### Healthcheck

`mosquitto_pub` auf `127.0.0.1:1884` (lokaler Listener, siehe oben) alle 30 s.

### Updateprozess

```bash
docker compose -p smarthome -f compose/smarthome/mosquitto.yml pull
docker compose -p smarthome -f compose/smarthome/mosquitto.yml up -d
```

### Wartungsaufgaben

Keine regelmäßigen manuellen Aufgaben.

### Troubleshooting

Siehe „Typische Fehler" oben.

### Bekannte Einschränkungen

Bis 14.11.2026 lief der Broker mit `allow_anonymous true`. Die frühere
Begründung „nur im Host-Netzwerk erreichbar“ war falsch: `network_mode: host`
heißt, Port 1883 ist im ganzen Heimnetz offen – jedes Gerät im WLAN hätte
Zigbee-Geräte schalten können (Fund des Sicherheitschecks, ADR-0111).
Keine ACLs je Benutzer: beide Dienste brauchen ohnehin fast alle Themen.

---

## Weiterführende Artikel

- [Zigbee2MQTT](zigbee2mqtt.md) — der Hauptnutzer dieses Brokers
- [Home Assistant](home-assistant.md) — der zweite Nutzer
- [Netzwerk](../01-systemueberblick/netzwerk.md)
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
