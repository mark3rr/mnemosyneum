# Smarte Leuchtmittel in Home Assistant

Welche smarten Glühbirnen sich **lokal** in Home Assistant einbinden lassen —
und welche nicht. Kurzfassung: **TP-Link Tapo, Govee, Zigbee und Matter ja**,
**Amazon Basics nein** (Alexa-only). Hintergrund und Einrichtung unten.

---

## Entscheidungslinie beim Birnenkauf

| Typ | Lokal in HA? | Weg |
|---|---|---|
| **TP-Link Tapo** (z. B. L530E) | ✅ ja, lokal | Integration „TP-Link Smart Home" (`tplink`); TP-Link-Konto nur zur Anmeldung, Steuerung bleibt im Haus |
| **Zigbee** (IKEA, Hue, Innr, Lidl …) | ✅ ja, lokal | über den Zigbee-Stick (ZHA bzw. Zigbee2MQTT); keine Cloud |
| **Matter** (mit Matter-Logo) | ✅ ja, lokal | siehe [Matter](matter.md) |
| **Govee (WLAN)** (z. B. H6008) | ✅ ja, lokal | Integration „Govee lights local"; „LAN Control" je Lampe in der Govee-App einschalten (siehe unten) |
| **Amazon Basics Smart Bulb** | ❌ nein | Alexa-only, kein lokaler Weg ohne Hardware-Eingriff (siehe unten) |

Faustregel: Auf der Verpackung/Birne auf **„Works with Home Assistant"**,
**Matter-Logo** oder **Zigbee** achten. Reine „Works with Alexa"-WLAN-Birnen
ohne Matter sind erfahrungsgemäß eine Sackgasse fürs lokale Smart Home.

---

## TP-Link Tapo einbinden (empfohlener WLAN-Weg)

1. Birne zuerst **einmal in der Tapo-App** einrichten (ins Heim-WLAN bringen)
   und dort auf Funktion prüfen. TP-Link-Konto (E-Mail + Passwort) bereithalten.
2. In HA: **Einstellungen → Geräte & Dienste → Integration hinzufügen →
   „TP-Link Smart Home"**.
3. **Findet die Auto-Suche nichts**, ist das bei neuerer Tapo-Firmware normal:
   die Option **„Gerät manuell hinzufügen" / Host eingeben** nutzen und die
   **IP der Birne** eintragen. Die IP steht in der Tapo-App (Geräte-Info) oder
   im Router (DHCP-Liste); im Zweifel das Gerät an der MAC auf der Birne
   erkennen.
4. Beim Hinzufügen das **TP-Link-Konto** eingeben. Der Login dient nur dem
   verschlüsselten Handshake (KLAP) — die eigentliche **Steuerung läuft lokal**
   im LAN, ohne Cloud-Umweg.
5. Die Birne erscheint als **Licht-Entität**: Farbe, Helligkeit, Weißton. Einem
   **Raum/Bereich** zuordnen, dann läuft sie auch per Sprache über Nemo
   (Lichtbefehle kennt die Weiche bereits, siehe
   [Voice PE mit Wake-Word „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)).

**Hinweis:** Das TP-Link-Konto-Passwort nur direkt in HA eingeben — es ist ein
Geheimnis und gehört nicht ins Wiki/Paket.

### Stolperstein: „Unsupported device … encrypt_scheme TPAP"

TP-Link hat per **Firmware-Update** neuere Tapo-Geräte (u. a. L530, L510, L900,
P110) auf ein neues Verschlüsselungsschema **TPAP** umgestellt, das die
mitgelieferte `python-kasa`-Bibliothek (Basis der tplink-Integration)
**noch nicht beherrscht** (Stand 11/2026, HA 2026.11 / python-kasa 0.12:
unterstützt nur KLAP/AES/XOR). Die Birne wird dann erkannt
(`SMART.TAPOBULB`), aber als **„unsupported"** abgelehnt — bekanntes
Upstream-Problem ([python-kasa #1590](https://github.com/python-kasa/python-kasa/issues/1590),
[HA core #167990](https://github.com/home-assistant/core/issues/167990)), kein
Konfigurationsfehler.

**Lösung (bestätigt, 22.11.2026):** In der **Tapo-App** → Gerät → **„Dienste von
Drittanbietern"** → **„Kompatibilität mit Drittanbietern" einschalten**. Die
Birne stellt daraufhin von TPAP auf das unterstützte **KLAP** um (per
`kasa`-Discovery verifiziert: `encrypt=KLAP`), und das manuelle Hinzufügen per
IP in HA klappt. Die Option ist ab Werk **aus** — das war die eigentliche
Ursache, kein echtes python-kasa-Problem auf diesem Stand.

Falls ein Gerät trotzdem bei TPAP bleibt:
- **Abwarten:** sobald `python-kasa` TPAP offiziell unterstützt, geht es mit
  einem HA-Update von selbst.
- **Nicht empfohlen:** ungeprüfte HACS-Forks (`feature/tpap`) oder
  cloud-basierte Fremd-Integrationen — gegen den lokalen Ansatz.

> Datenschutz-Hinweis: Die Tapo-App warnt beim Einschalten, dass die
> Drittanbieter-Kompatibilität gewisse Datenschutz-Risiken bergen kann. Für den
> lokalen HA-Zugriff ist sie aber nötig; firmware-unabhängig und ohne dieses
> Thema ist **Zigbee** die robustere Alternative.

---

## Govee-Lampen einbinden

1. Lampe in der App **Govee Home** einrichten (Heim-WLAN).
2. In der App: Lampe antippen → **Zahnrad** → **„LAN Control"** („LAN-Steuerung")
   einschalten. Das gilt **je Lampe**, nicht für alle zusammen.
3. In HA: **Einstellungen → Geräte & Dienste → Integration hinzufügen →
   „Govee lights local"**. Weitere Lampen kommen danach von selbst dazu.

**Prüfen:** Die Lampe steht in HA auf „An" oder „Aus". Bleibt sie „Nicht verfügbar":

- **Hat sie Strom?** Ist sie am Wandschalter aus, verschwindet sie nach etwa eineinhalb Minuten.
- **Strom da und trotzdem nicht verfügbar?** Dann ist „LAN Control" aus. Auch eine Lampe, die
  schon einmal lief, kann das betreffen. Am Server zeigt es dieser Befehl; kommt
  „unreachable" zurück, lehnt die Lampe ab:

```bash
sudo tcpdump -ni any "icmp and host <LAMPEN-IP>" &
echo '{"msg":{"cmd":"scan","data":{"account_topic":"reserve"}}}' > /dev/udp/<LAMPEN-IP>/4001
```

---

## Warum Amazon Basics Smart Bulbs nicht lokal gehen

Die **Amazon Basics Smart Light Bulb** (z. B. A60/E27) ist eine reine
**Alexa-WLAN-Birne** mit Amazons „Frustration-Free Setup" — **ohne Matter**
(kein Matter-Logo auf der Birne). Folgen:

- **Kein offizieller lokaler HA-Weg.** Steuerung nur über die Alexa-Cloud;
  Alexa stellt diese Fremdgeräte HA nicht lokal bereit.
- **Matter scheidet aus** (die Birne kann es schlicht nicht).
- **Freie Firmware (OpenBeken) wäre denkbar**, aber:
  - der bequeme Weg **tuya-cloudcutter** (flashen per WLAN, ohne Öffnen)
    braucht **Linux + WLAN-AP-Modus** — auf einem Apple-Silicon-Mac nicht
    möglich; außerdem ist neuere Firmware (Baujahr ~2025) oft **gepatcht**.
  - bleibt nur **UART** (Birne öffnen, 3,3-V-Seriell-Adapter) — mit
    Brick-Risiko und für eine einfache Birne kaum lohnend.

**Empfehlung:** Amazon-Basics-Birnen bei **Alexa** belassen und fürs Lokale auf
**Tapo, Zigbee oder Matter** setzen. Passt auch zum schrittweisen Abschied von
Amazon.

---

## Weiterführende Artikel

- [Matter](matter.md) — echte Matter-Geräte ohne Cloud
- [Home Assistant](home-assistant.md) — die Haussteuerung
- [Voice PE mit Wake-Word „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md) — Licht per Sprache
