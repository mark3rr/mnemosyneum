# Matter

Matter ist ein herstellerübergreifender Standard für Smart-Home-Geräte.
Mit dem eigenen **Matter-Server** lassen sich Matter-Geräte – zum Beispiel
Glühbirnen – **lokal** in [Home Assistant](home-assistant.md) einbinden,
ohne Hersteller-Cloud und ohne Alexa.

---

## Zweck

- **Lampen und mehr lokal steuern:** Matter-fähige Geräte melden sich als
  normale Home-Assistant-Entitäten (Licht, Schalter, Sensor).
- **Unabhängig von Alexa:** Die Steuerung läuft über den eigenen Server,
  nicht über die Amazon-Cloud.

---

## Architektur und Einordnung

Die Home-Assistant-Integration „Matter" bringt **keinen** eigenen
Controller mit – sie braucht einen **Matter-Server** als Steuerzentrale.
Der läuft hier als eigener Dienst:

- **Server:** `ghcr.io/home-assistant-libs/python-matter-server`, Host-Netz
  (Matter braucht mDNS und IPv6 im LAN), Port **5580** (WebSocket-API).
- **Home Assistant** verbindet sich dorthin über `ws://127.0.0.1:5580/ws`.
- **Betriebsdaten** (Fabric-Zertifikate, Geräteschlüssel) liegen unter
  `services/smarthome/matter-server/data` – sensibel, daher **gitignored
  und nicht im Installationspaket**.

Start:

```bash
docker compose -p smarthome -f compose/smarthome/matter.yml up -d
```

---

## Einrichtung

Einmalig, falls noch nicht geschehen (der Installer weist darauf hin):

1. Matter-Server starten (siehe oben).
2. In Home Assistant **Einstellungen → Geräte & Dienste → Integration
   hinzufügen → „Matter (BETA)"** wählen.
3. Als Server-Adresse **`ws://127.0.0.1:5580/ws`** eintragen.
   Danach steht der Config-Eintrag auf *geladen*.

---

## Ein Gerät koppeln

Für die Kopplung brauchst du die **Home-Assistant-App** auf dem Handy
(sie übernimmt per Bluetooth die Erstkopplung – der Server selbst braucht
dafür kein Bluetooth). Es gibt zwei Fälle:

**A) Neues Gerät, noch in keiner App:**

1. In der HA-App: **Einstellungen → Geräte & Dienste → Gerät hinzufügen →
   Matter**.
2. Den **QR-Code** bzw. den **11-stelligen Code** auf dem Gerät oder der
   Verpackung scannen/eingeben.
3. Dem Anlern-Ablauf folgen (WLAN wird dabei übergeben).

**B) Gerät ist schon in der Alexa-App (oder einer anderen):**

Matter erlaubt **mehrere Steuerzentralen** gleichzeitig. Du nimmst das
Gerät also nicht aus Alexa heraus, sondern **teilst** es:

1. In der **Alexa-App** beim Gerät → Einstellungen → „**Als Matter-Gerät
   zu anderem Dienst hinzufügen**" (Wortlaut variiert) wählen.
2. Alexa zeigt einen **neuen, einmaligen Pairing-Code**.
3. Diesen Code in der HA-App unter **Gerät hinzufügen → Matter** eingeben.

Das Gerät bleibt danach in **beiden** Systemen steuerbar.

---

## Amazon-Basics-Glühbirnen

- Die aktuellen Amazon-Basics-Smart-Glühbirnen (z. B. A19/E26 Farbe,
  A60/E27, B22) sind **Matter-zertifiziert** und funken **Matter über
  WLAN** – es ist **kein Thread** nötig, nur dieser Matter-Server.
- Voraussetzung: Auf Lampe/Verpackung steht das **Matter-Logo** samt
  QR-Code. **Ohne** Matter-Logo ist es ein älteres, reines Alexa-Modell –
  dafür gibt es keinen lokalen Home-Assistant-Weg.

---

## Thread (am Rande)

Dieser Server deckt **Matter über WLAN** ab. Manche Matter-Geräte funken
stattdessen über **Thread** (ein eigenes Funknetz); die bräuchten
zusätzlich einen **Thread-Border-Router**. Die Home Assistant Voice PE
(siehe [Voice PE „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)) kann
das grundsätzlich, ist dafür aber noch nicht eingerichtet. Für die
Amazon-Basics-Lampen ist das nicht nötig.

---

## Typische Fehler

| Beobachtung | Ursache | Lösung |
|---|---|---|
| Integration lässt sich nicht laden | Matter-Server nicht erreichbar | läuft `matter-server`? `docker ps`; Adresse `ws://127.0.0.1:5580/ws` prüfen |
| Gerät wird beim Koppeln nicht gefunden | kein Matter-Logo / reines Alexa-Gerät | nur Geräte mit Matter-Unterstützung funktionieren |
| „BETA"-Hinweis / kurze Schaltverzögerung | Matter in HA ist noch als Beta markiert | normal; Funktion ist dennoch stabil |

---

## Weiterführende Artikel

- [Home Assistant](home-assistant.md) – die Smart-Home-Zentrale
- [Zigbee2MQTT](zigbee2mqtt.md) – die andere Funkbrücke (Zigbee)
