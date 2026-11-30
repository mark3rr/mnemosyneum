# Eigene Dashboard-Kacheln

## Ziel

Auf dem Mnemosyneum-Dashboard (mnemo-start bzw. die Mnemosyneum-App) eigene
Kacheln für Geräte und Dienste im Heimnetz anlegen, die nicht zum
Mnemosyneum selbst gehören, zum Beispiel Pi-hole, OctoPrint, Router oder
NAS. Die Kern-Kacheln (Chat, Wiki, Immich, …) bleiben dabei unverändert.

## Voraussetzungen

- Zugriff auf das Repository auf dem Server (`/Mnemosyneum`), per SSH oder
  über einen Claude-/mnemo-Auftrag.
- Die Adresse des Geräts (am besten die feste IP-Adresse aus der FRITZ!Box).

## Schritt-für-Schritt-Anleitung

1. Datei öffnen:
   `services/system/mnemo-tools/dashboard/dashboard-custom.js`
   (fehlt sie, legt der Installer sie aus `dashboard-custom.example.js` an;
   von Hand: `cp dashboard-custom.example.js dashboard-custom.js`).
2. Einen Eintrag in die Liste schreiben:
   ```js
   {
     name: "OctoPrint",
     description: "3D-Drucker",
     icon: "🖨️",
     url: "http://192.168.178.20/",
   },
   ```
   - `name` -- Titel der Kachel (Pflicht). Enthält er „Pi-hole“, „OctoPrint“,
     „Backup“, „Wiki“ usw., bekommt die Kachel automatisch ein passendes
     Liniensymbol, sonst wird `icon` (Emoji) angezeigt.
   - `description` -- Untertitel (optional).
   - `name_en` / `description_en` -- englische Fassung für die Sprachumschaltung (optional).
   - `url` -- Zieladresse (Pflicht), öffnet in einem neuen Fenster.
   - **Platzhalter `{host}`** in `url`: wird durch den Namen ersetzt, unter
     dem das Dashboard gerade aufgerufen wurde (`mnemo-start.local`,
     `mnemosyneum.fritz.box`, IP). Für Dienste auf dem Server selbst ohne
     Proxy-Route, z. B. `url: "http://{host}:880/"` (OpenMediaVault) –
     trifft dann im WLAN und über VPN gleichermaßen.
3. Speichern. Kein Neustart nötig: das Dashboard lädt die Datei bei jedem
   Öffnen frisch. Seite bzw. App einmal neu laden.

**Tipp:** IP-Adressen statt Gerätenamen verwenden. Namen auf `.fritz.box`
kennen die Pi-holes nur, wenn die bedingte Weiterleitung eingerichtet ist
(siehe TODO „Pi-hole: `.fritz.box` an die FRITZ!Box weiterreichen“); per IP
funktioniert die Kachel im WLAN und über VPN.


## Erfolgskontrolle

- Die neue Kachel erscheint am Ende der Liste „Dienste“.
- Antippen öffnet die Geräteseite in einem neuen Fenster.

## Typische Fehler

- **Keine Kachel, Dashboard ohne eigene Kacheln:** Tippfehler in der Datei
  (fehlendes Komma, Anführungszeichen). Prüfen mit
  `node -e "require('vm').runInNewContext(require('fs').readFileSync('dashboard-custom.js','utf8'),{window:{}})"`.
- **Kachel öffnet nichts / „Server nicht gefunden“:** Gerätename statt IP
  verwendet (siehe Tipp) oder Gerät ausgeschaltet.
- **Hinweis zu http:** Die Geräte laufen meist ohne HTTPS; der Browser zeigt
  dann „nicht sicher“ an. Im Heimnetz ist das unkritisch.

## Technischer Hintergrund

`index.html` lädt nach `dashboard-config.js` (Kern-Kacheln) optional
`dashboard-custom.js`. Eigene Einträge nutzen das Feld `url` (eine feste
Adresse für alle Zugangswege); Kern-Kacheln nutzen `app` bzw.
`local`/`vpn`/`port` (siehe Kommentar in `dashboard-config.js`).
