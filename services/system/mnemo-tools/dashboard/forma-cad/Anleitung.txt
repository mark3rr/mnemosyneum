# Forma CAD

## English

Open Forma CAD from the Mnemosyneum dashboard in a desktop browser with WebGL 2 and WebAssembly. Dimensions are in millimetres. Choose File → New and enter "Box 0 0 40 30 20" at the command line. F4 switches between one and four views. Use File → Save for an editable .forma project. Export creates STL, STEP, DXF and 3DM files, depending on geometry. The original command IDs and some advanced dialogs are in German.

Slicer transfers all visible solids to the dashboard as one STL through local browser storage. Only Generate G-code uploads the model to your server. Verify printer compatibility before use. To work offline, choose File → Offline version, extract the ZIP and open Start.html. Use STL export for manual transfer from the offline version. Project storage is separate between the two editions.

To rebuild, run npm ci --legacy-peer-deps --ignore-scripts, node surface-test.mjs, node constraint-test.cjs and python3 build.py in this directory. Copy the contents of dist to services/system/mnemo-tools/dashboard/forma-cad. The standalone ZIP includes the same sources. See LICENSE and Lizenzen.txt for licensing and third-party notices. Dependency versions and source packages are listed in package-lock.json.

## Deutsch

Slicer übergibt alle sichtbaren Körper zusammen als STL im Browser. Erst „G-Code erzeugen“ überträgt das Modell an den eigenen Server. Vor dem Einsatz das Druckerprofil prüfen. Offline die STL-Datei exportieren und im Slicer öffnen.

Zum Bauen in diesem Verzeichnis npm ci --legacy-peer-deps --ignore-scripts, node surface-test.mjs, node constraint-test.cjs und python3 build.py ausführen. Den Inhalt von dist nach services/system/mnemo-tools/dashboard/forma-cad kopieren. Der Quellcode liegt auch im Offline-ZIP. Lizenztexte und Hinweise stehen in LICENSE und Lizenzen.txt. Paketquellen und Versionen stehen in package-lock.json.

Browseranwendung für Desktopgeräte mit WebGL 2 und WebAssembly. In Millimetern modellieren. Die drei Ansichten Oben, Vorne und Rechts wählen XY, XZ und YZ. Im unteren Fensterbereich öffnet das Ebenensymbol die Einstellungen für Rasterweite und Versatz entlang der Normalen. Die 3D-Ansicht verwendet Parallelprojektion.

## Ohne Internet arbeiten

In der Online-App Datei → Offline-Version wählen. Die ZIP-Datei entpacken und Start.html in einem aktuellen Browser mit WebGL 2 und WebAssembly öffnen. Die HTML-Datei enthält die CAD-Module und benötigt beim Start etwas Zeit. Offline und online haben getrennte Browserdaten. Projekte mit ⌘S als .forma sichern und in der anderen Version über Datei → Öffnen laden. Browser können die automatische Speicherung für lokale Dateien einschränken.

## Bedienung

- Linke Maustaste zum Auswählen und Drehen der Ansicht. Rechts ziehen verschiebt die Ansicht. Zum Zoomen scrollen. Umschalttaste für Mehrfachauswahl. Esc zum Abbrechen. Rückschritt oder Entfernen löscht die Auswahl. ⌘Z nimmt Änderungen zurück.
- Datei → Neu startet ein leeres Projekt. Datei → Beispiel lädt einen Gelenkhalter. Die lokale Datenbank merkt sich das zuletzt bearbeitete Modell. Mit ⌘S regelmäßige Sicherungskopien als .forma herunterladen, besonders vor dem Löschen von Browserdaten oder dem Wechsel des Browsers.
- Zeichnen → Polygon, Polylinie oder Spline, danach die Punkte setzen und Enter drücken. Bogen benötigt Anfang, Zwischenpunkt und Ende. Bemaßung erzeugt ein unabhängiges Maß zwischen zwei Punkten. Objektfang nutzt die auf die Arbeitsebene projizierten Netzpunkte und Objektmittelpunkte.
- Beispiel für die Befehlszeile in einem leeren Modell. Je Zeile mit Enter bestätigen.

      Box 0 0 60 40 20
      Cylinder 20 20 10 30
      Move 0 0 -5

  Beide Körper in dieser Reihenfolge auswählen. Boolean → Differenz schneidet eine Bohrung. Mit Fillet 2 alle Kanten abrunden, anschließend Modell → Analyse. Für parallele Kanten die Filter im Dialog Verrunden oder Fase verwenden.
- Loft verbindet mehrere nacheinander gewählte geschlossene Profile. Rotation dreht ein geschlossenes Profil um die angegebene Weltachse. Profile müssen zur Operation passen und dürfen sich nicht selbst schneiden.
- Modell → NURBS-Fläche erzeugt eine bikubische Fläche mit 16 Kontrollpunkten. Einen Punkt auswählen und die Achsen ziehen. Das Gewicht im Eigenschaftenfenster ändert den Einfluss des Punktes. Die Kontrollpunktwerte sind lokal.

Modell → Analyse liefert Volumen und Oberfläche eines CAD-Körpers, die Fläche einer NURBS-Fläche oder die Länge eines Linienzuges. Bei zwei ausgewählten CAD-Körpern oder Freiformflächen misst die Funktion den kleinsten räumlichen Abstand.

## Vier Ansichten und Zeichnungen

Das Vierer-Symbol rechts oben, F4 oder der Befehl FourView öffnet vier synchronisierte Ansichten. Ein Klick aktiviert das betreffende Fenster und seine Arbeitsebene. Rechts ziehen verschiebt die Ansicht. Ziehen mit links dreht nur die 3D-Ansicht und verschiebt die anderen Ansichten. Ein Klick auf den Fenstertitel vergrößert die Ansicht.

Datei → Zeichnungsblatt erzeugt eine A3-Zeichnung mit drei maßstäblichen Ansichten, einer Isometrie, Außenmaßen und optionalen verdeckten Kanten. Die Auswahl beschränkt die Ausgabe auf ausgewählte CAD-Körper. Ohne Auswahl werden alle sichtbaren Körper verwendet. Das Blatt verwendet Projektion nach Methode 3. Es lässt sich als SVG herunterladen oder über den Druckdialog als PDF sichern. Für maßstäblichen Druck A3 quer, 100 % und keine zusätzlichen Druckränder einstellen. Kontrolliere den Maßstab am Ausdruck.

## Verknüpfte Maße

Objekt wählen und Modell → Parameter öffnen. In das obere Feld je Zeile eine Definition schreiben, zum Beispiel

    Breite = 80
    Tiefe = Breite / 2

Unter Größe die Felder X und Y mit Breite und Tiefe belegen. Andere Objekte können dieselben Namen verwenden. Nach Aktualisieren sind verknüpfte Felder blau. Erneut Parameter öffnen und Breite ändern, um das Modell anzupassen. Zum Lösen einer Bindung das entsprechende Feld leeren. Dezimalpunkt und Komma sind in Formeln möglich. Zirkuläre und ungültige Formeln werden abgewiesen.

Beim Verrunden oder Kombinieren exakter, verknüpfter Körper wird die Berechnung im .forma-Projekt gespeichert. Sie wird bei Änderungen der Formeln erneut ausgeführt. Die Maße einer Kopie bleiben verknüpft, ihre Position ist unabhängig. Bei direkten Freiformoperationen wie Glätten oder Teilen entstehen neue, unabhängige Flächen.

## Skizzenbedingungen

Eine ebene Linie, ein Rechteck, eine Polylinie oder ein Polygon wählen. Zeichnen → Skizzenbedingungen oder Constraints öffnet die Vorschau. K1, K2 usw. sind Kanten und P1, P2 usw. sind Punkte. In den Maßfeldern kannst du Zahlen oder Projektparameter eintragen.

Für ein Rechteck unter Modell → Parameter zuerst Breite = 80 definieren. Dann unter Skizzenbedingungen P1 fixieren. Für K1 die Länge Breite und für K2 die Länge Breite / 2 hinzufügen. Die Skizze ist vollständig bestimmt. Übernehmen und extrudieren. Eine spätere Änderung von Breite passt die Extrusion mit an. Die Punktkoordinaten beziehen sich auf das lokale Skizzensystem. Die Vorschau zeigt Konflikte und die Zahl der noch freien Koordinaten.

Pro Profil mit bis zu 48 geraden Kanten stehen Fixieren, X- und Y-Wert, Abstand, Horizontal, Vertikal, Länge, Parallelität, Rechtwinkligkeit, gleiche Länge, gerichteter Winkel, Mittelpunkt, Punkt auf Gerade und Deckungsgleichheit zur Verfügung. Keine Kopplung zwischen unabhängigen Profilen. Kreise und Freiformkurven verwenden Objektparameter bzw. Kontrollpunkte.

## Freiformflächen

Mit Modell → Knoten einfügen kann man ein Kontrollnetz in U- oder V-Richtung verdichten, ohne die Form zu verändern. Fläche teilen zerlegt eine Fläche entlang einer Parameterlinie. Glätten verändert die inneren Kontrollpunkte und lässt die Randpunkte fest. Die Position in Prozent bezieht sich auf den Parameterbereich, nicht auf die Bogenlänge.

Zwei freie NURBS-Flächen in der gewünschten Reihenfolge mit Umschalt-Klick auswählen. Modell → Flächenübergang oder BlendSrf verbindet zwei offene Flächenränder gleichen Grades. U und V bezeichnen die Parameterrichtungen. G0 übernimmt die Randposition, G1 die Tangentenrichtung, G2 auch die Krümmung. Die erste Auswahl der Kanten basiert auf dem Abstand der Endpunkte. Bei einer Verdrehung die Richtung wechseln. Die Spannung steuert die Länge der Tangenten. Die neue Fläche ist eigenständig. Kontrolliere vor der Fertigung die Randorientierung und mögliche Selbstüberschneidungen.

## Austausch

- .forma enthält die editierbaren Projektdaten. .step/.stp importiert CAD-Geometrie und exportiert sichtbare unterstützte Körper. Freie NURBS-Flächen werden mit Kontrollpunkten, Knoten und Gewichten als STEP-Flächen exportiert. Ungleichmäßige Skalierung bestimmter Körper und reine Dreiecksnetze werden beim STEP-Export abgelehnt.
- .3dm unterstützt freie NURBS-Flächen, Linienzüge und Netze. Quader, gerade Kreiszylinder und Kugeln werden als Rhino-Breps übertragen. Ebenennamen und Farben der sichtbaren Objekte werden beim Export übernommen. Andere neu modellierte Körper werden als Netze ausgegeben. Kreise und Punkte werden nativ übertragen. Blöcke werden in Einzelobjekte aufgelöst. Bei komplexen getrimmten Breps ohne Rendernetz werden die Kanten angezeigt. Diese Kantenansichten sind nur im 3DM- und Projektformat als solche verfügbar. Die ursprüngliche Rhino-Geometrie solcher Breps und abgetasteter Kurven wird für den erneuten 3DM-Export mitgeführt. Nicht unterstützte Elemente werden beim Import gezählt.
- .stl liest und schreibt Dreiecksnetze ohne Einheiten. .dxf liest einfache Linien, Polylinien, Kreise und Bögen und schreibt Kurven als Liniensegmente. .dwg liest dieselben einfachen Elemente im Modellbereich in Zeichnungseinheiten, als Millimeter interpretiert. Keine DWG-Ausgabe. Keine vollständige Übernahme von Blöcken, Plänen, Schrift, Material oder Historie. Maßstab und Fertigungsdaten vor Nutzung kontrollieren.

## Entwicklung

Mit Node.js 24 und Python 3 im Projektordner npm ci --legacy-peer-deps und danach python build.py ausführen. dist als statische Site mit dem MIME-Typ application/wasm bereitstellen. Die CAD-Module lädt der Browser bei Bedarf. smoke.py verwendet Playwright und Chromium für lokale Tests. Die optionale DWG-Testzeichnung stammt aus LibreDWG unter test/test-data/2018/Line.dwg.
