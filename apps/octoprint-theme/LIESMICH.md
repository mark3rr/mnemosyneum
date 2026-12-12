# OctoPrint-Theme „Mnemosyneum“

Ein OctoPrint-Plugin, das OctoPrint im Look des Mnemosyneum-Dashboards zeigt:
dunkler Hintergrund, Panels und Knöpfe in Cyan/Violett, Monospace-Überschriften.
Es fügt nur ein Stylesheet hinzu (`octoprint_mnemosyneum_theme/static/css/mnemosyneum.css`),
keine Einstellungen, kein Servercode.

## Installieren

1. Zip bauen: `apps/octoprint-theme/build.sh` → liegt im Dashboard unter
   `/download/octoprint-mnemosyneum-theme.zip`.
2. Zip herunterladen.
3. OctoPrint → Einstellungen (Schraubenschlüssel) → **Plugin Manager** → **Get More** →
   **„… from an uploaded file“** → Zip wählen → **Install**.
4. OctoPrint neu starten (fragt danach selbst) und die Seite neu laden.

Entfernen: im Plugin Manager „Mnemosyneum Theme“ deinstallieren.

## Farben anpassen

Die Farben stehen oben in `mnemosyneum.css` (`:root`) und entsprechen den Tokens des
Dashboards. Nach einer Änderung `build.sh` erneut ausführen und das Zip neu hochladen.
