# ESPHome

**Noch nicht umgesetzt.** Dieser Artikel dokumentiert den geplanten,
noch nicht existierenden Zustand — kein Dienst zum Ausprobieren.

---

## Ziel

Nach diesem Artikel weißt du, dass ESPHome geplant, aber noch nicht
installiert ist, und wo der aktuelle Planungsstand steht.

---

## Voraussetzungen

Entfällt — es gibt noch nichts einzurichten.

---

## Status

ESPHome ist als künftige Erweiterung für selbstgebaute/geflashte
ESP32/ESP8266-Geräte vorgesehen (Firmware-Verwaltung + Einbindung in
Home Assistant), aber **bewusst zurückgestellt** — nicht aus
technischen Gründen, sondern nach Priorisierung hinter den
Wissenssystem-Sprints (siehe `docs/TODO.md`, Abschnitt „Sonstiges").
Kein Compose-File, kein Container, keine Konfiguration existiert
aktuell.

---

## Dienst-Referenz

### Zweck (geplant)

Firmware-Verwaltung und -Flashing für ESP32/ESP8266-basierte
Eigenbau-Geräte, mit nativer Home-Assistant-Integration.

### Architektur und Einordnung

Noch nicht entworfen. Würde voraussichtlich demselben Muster wie
Zigbee2MQTT folgen (Host-Netzwerk oder eigenes Bridge-Netzwerk, siehe
Entscheidung bei Umsetzung).

### Steckbrief

Entfällt vollständig — kein laufender Dienst, keine Ports, kein
Compose-File, kein Container.

### Backup und Wiederherstellung

Entfällt.

### Benutzerverwaltung / Passwortverwaltung / API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Entfällt.

### Abhängigkeiten

Voraussichtlich [Home Assistant](home-assistant.md) für die
Geräteintegration.

### Healthcheck / Updateprozess / Wartungsaufgaben / Troubleshooting

Entfällt, solange nicht umgesetzt.

### Bekannte Einschränkungen

Der Dienst existiert nicht. **Priorität laut `docs/TODO.md`:**
Niedrig, geplanter Aufwand: groß (eigener Sprint für Compose-Service,
erstes Gerät flashen, Dokumentation), avisierter Zeitraum KW36
(26.08.).

---

## Weiterführende Artikel

- [Home Assistant](home-assistant.md) — die vorgesehene Integrationsstelle
- `docs/TODO.md`, Abschnitt „Sonstiges" — aktueller Planungsstand
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
