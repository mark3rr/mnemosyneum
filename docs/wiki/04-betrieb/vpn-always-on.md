# VPN immer an (Always-on) und iOS-Automationen

## Ziel

Unterwegs ist das iPhone (iPad, Mac) **automatisch** mit dem Heimnetz
verbunden, zu Hause automatisch nicht -- Dashboard, Mnemosyneum-App,
Foto-Backup und Sprachbefehle funktionieren überall, ohne dass du an das
VPN denken musst. Der Server bleibt von außen unsichtbar.

## Voraussetzungen

- VPN-Zugang in der FRITZ!Box eingerichtet (IPSec: System →
  FRITZ!Box-Benutzer → Benutzer mit VPN-Recht; oder WireGuard ab FRITZ!OS 7.50).
- Die MyFRITZ!-/DynDNS-Adresse der FRITZ!Box.

## Weg 1: IPSec-Profil aus dem Generator (empfohlen für IPSec)

1. Generator öffnen: **[VPN einrichten](https://mnemo-start.fritz.box/vpn-profil/)**
   (über VPN/Port-Modus: `https://mnemosyneum.fritz.box:1443/vpn-profil/`).
   Das Profil entsteht komplett im Browser, Schlüssel verlassen das Gerät nicht.
2. FRITZ!Box-Adresse, VPN-Benutzer, Shared Secret (optional Passwort) eintragen.
3. Modus **„Immer, außer im Heim-WLAN“** wählen und den/die Namen des
   Heim-WLANs eintragen.
4. Optional DNS-Server eintragen (z. B. die Pi-holes), wenn Namen wie
   `mnemo-start.fritz.box` nur dort bekannt sind.
5. „Profil erzeugen“ → herunterladen → Einstellungen → „Profil geladen“ →
   installieren.

Technisch: On-Demand-Regeln im Profil -- im Heim-WLAN `Disconnect`, sonst
`Connect`. Das echte Apple-„Always On VPN“ gibt es nur für betreute
Firmengeräte; die Regeln erreichen auf privaten Geräten dasselbe.

## Weg 2: WireGuard

1. FRITZ!Box: Internet → Freigaben → VPN (WireGuard) → Verbindung hinzufügen
   → „Einzelnes Gerät verbinden“.
2. App „WireGuard“ → „+“ → „Aus QR-Code erstellen“.
3. Tunnel → Bearbeiten → **„Bei Bedarf aktivieren“**: WLAN und Mobilfunk an,
   bei WLAN „Außer diesen SSIDs“ → Heim-WLAN.

## Weg 3: Kurzbefehle-Automationen

Nur nötig, wenn das VPN keine eigenen Regeln hat oder zusätzlich etwas
passieren soll. App **Kurzbefehle → Automation → +**:

| Automation | Auslöser | Aktion |
|---|---|---|
| Zu Hause VPN aus | WLAN → Heim-WLAN → „Verbindet“, „Sofort ausführen“ | **VPN festlegen** → „Bei Bedarf deaktivieren“ (ohne On-Demand: „Verbindung trennen“) |
| Unterwegs VPN an | WLAN → Heim-WLAN → „Trennt“, „Sofort ausführen“ | **VPN festlegen** → „Bei Bedarf aktivieren“ (bzw. „Verbinden“) |
| Fotos sofort sichern | App öffnen → Immich | VPN festlegen → „Verbinden“ |
| Backup über Nacht | Laden beginnt (zu Hause) | Kurzbefehl „App öffnen: Immich“ |

Alternative zum WLAN-Auslöser: **Ankommen/Verlassen** (Standort „Zuhause“).
Bezeichnungen können je nach iOS-Version leicht abweichen („Set VPN“).

## Erfolgskontrolle

- WLAN aus, Mobilfunk an → oben erscheint „VPN“, das Dashboard lädt.
- Ins Heim-WLAN wechseln → das VPN-Symbol verschwindet nach einigen Sekunden.

## Typische Fehler

- **VPN bleibt zu Hause an:** WLAN-Name im Profil nicht exakt gleich
  (Groß-/Kleinschreibung, Leerzeichen, 5-GHz-Name). Profil neu erzeugen.
- **Namen lösen über VPN nicht auf:** im Generator die DNS-Server (Pi-hole)
  eintragen.
- **Passwort wird jedes Mal abgefragt:** beim Erzeugen das Passwort des
  VPN-Benutzers mit angeben.

Siehe auch: [Von unterwegs zugreifen (VPN)](vpn-zugriff.md).
