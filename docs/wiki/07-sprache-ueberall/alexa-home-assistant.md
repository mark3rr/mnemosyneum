# Alexa und Home Assistant: Lampen in beiden steuern (Matterbridge)

Eine Zigbee-Lampe kann nur in **einem** Netz hängen – an der Hue-Bridge, an
Zigbee2MQTT oder am Echo. Hängt sie am Echo, kommt Home Assistant (und damit
Nemo, Apps, Automationen) nicht an sie heran. Damit eine Lampe in **beiden**
funktioniert, hängt sie an Home Assistant, und Alexa bekommt sie über eine
Brücke:

- **Hue-Lampen** an der Hue-Bridge: über die Hue-Verknüpfung in der Alexa-App.
- **WLAN-/Matter-Lampen** (Govee, Tapo …): über die Hersteller-Verknüpfung bzw.
  Matter direkt in Alexa.
- **Alle anderen** (z. B. IKEA an Zigbee2MQTT): über **Matterbridge**. Es gibt
  ausgewählte Home-Assistant-Lampen als Matter-Geräte an Alexa weiter –
  komplett lokal, ohne Cloud.

---

## Ziel

Eine Lampe aus Home Assistant erscheint auch in Alexa und lässt sich dort
schalten.

---

## Benutzen: eine weitere Lampe für Alexa freigeben

1. In Home Assistant an der Lampen-**Entität** das Label **„Alexa"** anbringen
   (Einstellungen → Entitäten → Lampe → Labels). Nur die Entität, nicht das
   ganze Gerät – sonst kommen Zusatzschalter (Einschaltverhalten, Identify …)
   mit.
2. Matterbridge neu starten:
   `docker restart matterbridge`
3. Die Lampe erscheint nach kurzer Zeit in der Alexa-App (unter der bereits
   gekoppelten „Matterbridge").

---

## Einmalige Einrichtung (Administrator)

1. **Starten:** `docker compose -p smarthome -f compose/smarthome/matterbridge.yml up -d`
   (optional die Netzwerkkarte für mDNS in `config/mnemo/matterbridge.env`:
   `MNEMO_LAN_IF=<netzwerkkarte>`).
2. **HA-Plugin installieren:**
   `docker exec matterbridge npm install -g matterbridge-hass@<version> --omit=dev`
   und `docker exec matterbridge matterbridge --add matterbridge-hass`.
3. **Eigenes HA-Token** anlegen (Profil → Sicherheit → langlebiges Token) und
   die Plugin-Konfiguration
   `services/smarthome/matterbridge/data/matterbridge/matterbridge-hass.config.json`
   setzen: `host` = `ws://127.0.0.1:8123`, `token`, `filterByLabel` = `Alexa`.
   `docker restart matterbridge`.
4. **Mit Alexa koppeln:** Den Kopplungscode zeigt das Protokoll
   (`docker logs matterbridge | grep "Manual pairing code"`). Alexa-App →
   Geräte → „+" → Gerät hinzufügen → Matter → „Code eingeben".

---

## Typische Fehler

- **Alexa bietet „IKEA … Lampe verbinden" an:** **nicht** antippen – der Echo
  würde die Lampe über seinen eigenen Zigbee-Hub übernehmen, und sie fiele aus
  Home Assistant heraus.
- **Lampe fehlt in Alexa:** Label an der Entität? Im Protokoll steht für jede
  Lampe ohne Label „doesn't have the label … Skipping".
- **Doppelte oder tote Einträge in Alexa:** Hue-Räume kommen über die
  Hue-Verknüpfung als eigene „Geräte" mit; leere Hue-Räume führen zu „Gerät
  reagiert nicht" – leere Räume auf der Hue-Bridge löschen.
- **IKEA-Lampe vom Echo zurückholen:** in der Alexa-App entfernen, in
  Zigbee2MQTT das Anlernen öffnen, Lampe sechsmal im Sekundentakt aus/an
  schalten, beim letzten Mal anlassen.

---

## Sicherheit

- Die Weboberfläche von Matterbridge (Port 8283) lauscht nur auf `127.0.0.1` –
  über sie lassen sich Plugins installieren.
- Token, Matter-Zertifikate und Speicher liegen unter
  `services/smarthome/matterbridge/data/` (nicht in Git, nicht im Paket).

---

## Rückgängig machen

In der Alexa-App die „Matterbridge" entfernen; `docker compose -p smarthome -f
compose/smarthome/matterbridge.yml down`; das HA-Token „Matterbridge" im
HA-Profil löschen.

---

## Weiterführende Artikel

- [Sprache über Home Assistant](sprache-home-assistant.md)
- [Smarte Leuchtmittel](../02-dienste/smarte-leuchtmittel.md)
- [Matter](../02-dienste/matter.md)
