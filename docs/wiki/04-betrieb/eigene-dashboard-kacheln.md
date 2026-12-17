# Dienste finden und Dashboard-Kacheln ordnen

🇬🇧 [English](../../en/wiki/04-betrieb/eigene-dashboard-kacheln.md) · 🇩🇪 **Deutsch**

## Ziel

Auf dem Dashboard kannst du Dienste suchen, Kacheln in Gruppen sortieren
und eigene Geräte wie einen Router, einen 3D-Drucker oder ein NAS ergänzen.

## Einen Dienst finden

1. Tippe oben auf **Dienste durchsuchen** oder drücke im Browser `/`.
2. Gib einen Namen oder einen Teil der Beschreibung ein. **Fotos** findet
   zum Beispiel Immich. **Fotos Immich** grenzt die Auswahl weiter ein.
   Die Reihenfolge der Wörter ist egal. Auch englische Begriffe wie
   **photos** funktionieren in der deutschen Ansicht.
3. Öffne eine Kachel. Bei genau einem Treffer reicht im Browser die Eingabetaste.
   Mit **×** oder `Esc` löschst du die Suche.

Die Suche läuft auf deinem Gerät. Sie berücksichtigt eigene Kacheln und
geschlossene Gruppen, ohne sie aufzuklappen. Das Suchfeld in der nativen
iPhone-App und auf der Apple Watch steht unter **Dienste**. Die Bedienung
auf echten Apple-Geräten ist noch nicht geprüft.

## Eigene Kacheln ergänzen

### Voraussetzungen

- Zugriff auf das Repository auf dem Server (`/Mnemosyneum`).
- Die Adresse des Geräts. Ersetze die Beispieladresse unten durch deine eigene.

### Schritt für Schritt

1. Datei öffnen:
   `services/system/mnemo-tools/dashboard/dashboard-custom.js`
   (fehlt sie, legt der Installer sie aus `dashboard-custom.example.js` an;
   von Hand: `cp dashboard-custom.example.js dashboard-custom.js`).
2. Einen Eintrag in die Liste schreiben:
   ```js
   {
     name: "OctoPrint",
     description: "3D-Drucker",
     description_en: "3D printer",
     icon: "🖨️",
     url: "https://printer.example/",
   },
   ```
   - `name` -- Titel der Kachel (Pflicht). Enthält er „Pi-hole“, „OctoPrint“,
     „Backup“, „Wiki“ usw., bekommt die Kachel automatisch ein passendes
     Liniensymbol, sonst wird `icon` (Emoji) angezeigt.
   - `description` -- Untertitel (optional).
   - `name_en` / `description_en` -- englische Fassung für die Sprachumschaltung (optional).
   - `url` -- Zieladresse (Pflicht), öffnet in einem neuen Fenster.
   - **Platzhalter `{host}`** in `url`: wird durch den Namen ersetzt, unter
     dem das Dashboard gerade aufgerufen wurde. Für Dienste auf dem Server selbst ohne
     Proxy-Route, z. B. `url: "http://{host}:880/"` (OpenMediaVault) –
     trifft dann im WLAN und über VPN gleichermaßen.
3. Speichern. Kein Neustart nötig: das Dashboard lädt die Datei bei jedem
   Öffnen frisch. Seite bzw. App einmal neu laden.

**Tipp:** Prüfe, ob du die Adresse des Geräts im WLAN und über dein VPN
öffnen kannst. Namen müssen in beiden Netzen auflösbar sein.


## Kacheln gruppieren

1. Leere die Suche. Tippe im Web-Dashboard neben **Dienste** auf
   **Gruppen bearbeiten**. Steht dort **Gruppen neu laden**, tippe darauf,
   um die gespeicherten Gruppen erneut abzurufen.
2. Lege mit **+ Gruppe** eine Gruppe an oder starte mit **Vorschlag
   übernehmen**. Der Vorschlag umfasst acht Gruppen. Gib jeder Gruppe
   einen eigenen Namen. Mehrere Leerzeichen zählen wie eines.
3. Wähle neben jeder Kachel die Gruppe aus. Beim Umbenennen und Verschieben
   (↑ ↓) bleiben ihre Kacheln zugeordnet. **offen** legt fest, ob die
   Gruppe anfangs aufgeklappt ist. **✕** entfernt die Gruppe, ihre Kacheln
   bleiben verfügbar.
4. Tippe auf **Speichern** und gib bei Bedarf den Verwalter-Schlüssel ein.
   Brichst du die Schlüsselabfrage ab, bleibt dein Entwurf offen.
   **Abbrechen** oder `Esc` im Editor verwirft den Entwurf.

Die Gruppen gelten auf allen Geräten (gespeichert in
`config/mnemo/dashboard-gruppen.json`, nicht im Paket). Auf- und Zuklappen
merkt sich der Browser auf jedem Gerät selbst. Nicht zugeordnete Kacheln
findest du unter **Weitere**. Ohne Gruppen siehst du alle Kacheln im Raster.

## Erfolgskontrolle

- Suche nach dem Namen der neuen Kachel und öffne die Geräteseite.
- Leere die Suche. Zuvor geschlossene Gruppen bleiben geschlossen.

## Typische Fehler

- **Keine Kachel, Dashboard ohne eigene Kacheln:** Tippfehler in der Datei
  (fehlendes Komma, Anführungszeichen). Prüfen mit
  `node -e "require('vm').runInNewContext(require('fs').readFileSync('dashboard-custom.js','utf8'),{window:{}})"`.
- **„Server nicht gefunden“:** Prüfe die Adresse und ob das Gerät eingeschaltet ist.
- **„Nicht sicher“:** HTTP überträgt Daten unverschlüsselt. Verwende HTTPS,
  wenn dein Gerät es unterstützt.

## Technischer Hintergrund

`index.html` lädt nach `dashboard-config.js` (Kern-Kacheln) optional
`dashboard-custom.js`. Eigene Einträge nutzen das Feld `url` (eine feste
Adresse für alle Zugangswege); Kern-Kacheln nutzen `app` bzw.
`local`/`vpn`/`port` (siehe Kommentar in `dashboard-config.js`).
