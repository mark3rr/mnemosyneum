# Forma CAD und Slicer

🇬🇧 [English](../../en/wiki/02-dienste/forma-cad.md) · 🇩🇪 **Deutsch**

Mit **Forma CAD** konstruierst du im Browser ohne Cloud. Erst wenn du im
**Slicer** auf **G-Code erzeugen** klickst, geht das Modell an deinen Server.
Der Slicer startet keinen Druck.

## Ziel

Erstelle einen Quader mit abgerundeten Kanten, prüfe die Schichten und
lade den G-Code herunter. Wenn du bereits eine eigene STL-Datei hast,
beginne bei Schritt 5.

## Voraussetzungen

- Für Forma CAD brauchst du einen Desktop-Browser mit WebGL 2 und
  WebAssembly. Forma gehört zum öffentlichen Installationspaket.
- Zum Schneiden brauchst du Zugriff auf das Dashboard, einen
  API-Schlüssel für Verwalter und PrusaSlicer auf dem Debian-Server
  (Paket `prusa-slicer`). Verwende nur eigene Modelle.

## Schritt-für-Schritt-Anleitung

1. Öffne im Dashboard **Erstellen → Forma CAD** (`/forma-cad/`). Sichere
   ein vorhandenes Projekt mit **Datei → Speichern**, bevor du **Datei → Neu** wählst.
2. Gib unten in der Befehlszeile `Box 0 0 40 30 20` ein und drücke die
   Eingabetaste. Der Quader misst 40 × 30 × 20 mm. Der deutsche Befehl
   `Quader` nimmt dieselben Werte an.
3. Wähle nur den Quader aus. Gib `Fillet 2` ein und bestätige mit der
   Eingabetaste. Das rundet alle Kanten mit 2 mm Radius ab. Mit **F4**
   wechselst du zwischen Einzelansicht und vier Ansichten.
4. Speichere das Projekt als `.forma`. Wähle oben in Forma **Slicer**.
   Alle sichtbaren Körper werden zusammen als eine STL im Browser übergeben.
   Gib bei Bedarf deinen Verwalterschlüssel ein. Übernimm das Modell
   innerhalb von 15 Minuten. Weiter mit Schritt 6.
5. Für den manuellen Weg wähle in Forma **Exportieren → STL** oder nutze
   eine vorhandene STL-Datei. Öffne **Erstellen → Slicer** (`/slicer.html`)
   und gib bei Bedarf deinen Verwalterschlüssel ein. Nutze **STL auswählen** (maximal **16 MiB**).
6. Wähle ein **Druckprofil**. Die Vorgaben gelten allgemein für Marlin,
   PLA und eine 0,4-mm-Düse. Behalte für den Quader 100 % Maßstab bei.
7. Wähle **G-Code erzeugen**.
8. Prüfe die **Schichtvorschau** und wähle **G-Code herunterladen**.

## Druckprofil anpassen

| Einstellung | Wirkung |
|---|---|
| Schichthöhe | 0,12, 0,20 oder 0,28 mm. Dünnere Schichten bilden Rundungen feiner ab. |
| Maßstab | 10–300 %. Bei 100 % bleiben die Abmessungen erhalten. |
| Füllung | 0–100 %. Bestimmt, wie dicht das Innere gefüllt wird. |
| Stützmaterial | Stützt Überhänge während des Drucks. |
| Haftrand | Verbreitert die erste Schicht für mehr Kontakt mit dem Druckbett. |

## Erfolgskontrolle

Die Vorschau zeigt je Schicht die Wege, auf denen der Drucker Material
ablegt. Suche in einer mittleren Schicht nach den abgerundeten Ecken.
Druckzeit und Filamentmenge erscheinen, wenn der Slicer sie liefert. Prüfe
vor dem Einsatz am Drucker den G-Code, die Abmessungen, den Bauraum,
die Firmware und die Temperaturen für dein Gerät und dein Filament.
Ein Testdruck auf echter Hardware steht aus.

## Offline arbeiten und Projekte mitnehmen

Wähle **Datei → Offline-Version** (`/forma-cad/Forma-Offline.zip`).
Entpacke das Archiv und öffne `Start.html` in einem aktuellen Browser.
Die CAD-Anleitung findest du auf dem Dashboard unter
`/forma-cad/Anleitung.txt`. Zum Schneiden brauchst du wieder die Verbindung
zum Server. Übertrage dafür eine STL-Datei wie in Schritt 5.

Der Browser merkt sich das letzte Projekt lokal. Übertrage es zwischen
Geräten, Browsern und Offline-Version von Hand als `.forma` und lade es mit
**Datei → Öffnen**. Sichere die Datei vor dem Löschen von Browserdaten.

## Typische Fehler

- **Keine Übergabe** – Wähle erneut **Slicer** in Forma oder nutze eine STL-Datei.
- **Falsche Größe** – STL speichert keine Einheit. Prüfe das Modell in Millimetern.
- **Geometrie fehlt nach dem Export** – STEP unterstützt nur bestimmte Körper.
  Bei 3DM können Körper als Dreiecksnetze ankommen. Eine vollständige
  Kompatibilität mit Rhino ist nicht garantiert. Bewahre die `.forma`-Datei auf.

## Rückgängig machen

Nutze **Bearbeiten → Rückgängig** in Forma oder öffne deine gesicherte
Projektdatei. Bei falschen Druckeinstellungen verwirf den heruntergeladenen
G-Code und schneide mit angepassten Werten erneut.

## Weiterführende Artikel

- [3D aus Fotos](3d-aus-fotos.md) – Modelle aus eigenen Bildern erzeugen
- [Dashboard-Kacheln ordnen](../04-betrieb/eigene-dashboard-kacheln.md) – Forma und Slicer im Dashboard finden
