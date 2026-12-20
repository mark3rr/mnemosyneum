# Kreativstudio für eigene Videos

🇬🇧 [English](../../en/wiki/04-betrieb/kreativstudio.md) · 🇩🇪 **Deutsch**

Das Kreativstudio erstellt auf deinem Server drei Titelbilder, einen
Hochformatclip und eine Schnittliste. Dein Original bleibt unverändert.
Das Studio veröffentlicht nichts und sendet keine Dateien automatisch an Dritte.

## Studio öffnen

- **Browser oder Web-App** – Öffne im Dashboard **Kreativstudio** (`/studio.html`).
- **Mac** – Wähle im App-Menü **Dashboard öffnen** und dann **Kreativstudio**.
- **iPhone** – Tippe im Dashboard auf **Dienste** → **Kreativstudio**.
- **Apple Watch** – Wähle unter **Dienste** das **Kreativstudio**. Die
  Studio-Seite öffnet sich auf dem iPhone.

Gib den **API-Schlüssel für Verwalter** ein und wähle **Studio öffnen**.
Verwende nur eigene Videos ohne Daten Dritter. Der Server verarbeitet
**MP4, MOV, WebM und MKV** mit einer Laufzeit von höchstens **2 Stunden**.

## Videos bis 6 GiB direkt hochladen

1. Wähle im **Eingang** die Schaltfläche **Video auswählen**. Auf dem
   iPhone oder iPad kannst du **Fotos** oder **Dateien** verwenden.
2. Wähle **Hochladen**. Erst jetzt startet die Übertragung in deinen
   Eingang auf dem Server (`Archive/Kreativstudio`). Lass die Seite im
   Vordergrund. Mit **Abbrechen** stoppst du die Übertragung.
3. Nach dem Upload ist das Video ausgewählt. Du kannst sofort
   **Entwürfe erstellen**. Gibt es bereits eine Datei namens `Film.mp4`,
   erhält die neue Aufnahme einen freien Namen wie `Film (2).mp4`.
   Beide Dateien bleiben erhalten.

## Videos bis 8 GiB über den Dateimanager kopieren

Kopiere das Video direkt nach `Archive/Kreativstudio`. Über **Pfad kopieren**
im **Eingang** erhältst du den Ordnerpfad. Nur bei diesem Weg muss die
Datei nach dem Kopieren **zwei Minuten** unverändert bleiben. Wähle bei Bedarf
**Neu laden**. Das Studio überspringt Unterordner, versteckte Dateien und Links.

## Entwürfe erstellen

Wähle ein Video im **Eingang**. Gib bei Bedarf unter **Text auf dem
Titelbild** bis zu 72 Zeichen ein. Lass das Feld für Bilder ohne Schrift
leer. Wähle **Entwürfe erstellen**. Für eine andere Beschriftung änderst
du den Text und wählst **Neue Fassung erstellen**.

Für die automatische Verarbeitung öffnest du die
[Nachtschicht](nachtschicht.md). Dort kannst du die Aufgabe für das Kreativstudio
ein- oder ausschalten. Bei aktiver Aufgabe verarbeitet die Nachtschicht
standardmäßig nur neue Videos. Anschließend kannst du die Entwürfe im
Studio prüfen und bei Bedarf einen Titel ergänzen.

## Ergebnisse prüfen und speichern

- **Titelbilder** – Vergleiche die drei Vorschläge aus verschiedenen
  Abschnitten des Videos. Über **Vergrößern** prüfst du Details. Wähle
  deinen Favoriten und **JPG speichern** (1280 × 720 Pixel).
- **Hochformatclip** – Spiele den bis zu 30 Sekunden langen Ausschnitt ab.
  Das vollständige Bild bleibt im Format 9:16 sichtbar. Ein unscharfer
  Hintergrund füllt freie Flächen. Über **MP4 speichern** erhältst du
  den Clip mit 720 × 1280 Pixeln.
- **Schnittvorschläge** – **Schnittliste speichern (CSV)** liefert Anfang,
  Ende und Dauer erkannter Tonpausen ab 1,2 Sekunden. Die Zeiten in
  Sekunden beziehen sich auf das Original. Prüfe jede Stelle vor dem
  Kürzen im Schnittprogramm. Eine stille Passage kann zum Beispiel einen
  wichtigen Handgriff zeigen.

## Verwaiste Entwürfe aufräumen

Löschst oder ersetzt du ein Quellvideo im Eingang, bleibt sein Entwurf im
privaten Zwischenspeicher zurück, lässt sich aber nicht mehr öffnen. Das Studio
zeigt solche **verwaisten Entwürfe** in einem eigenen Abschnitt mit einem
Vorschaubild. Über den Papierkorb-Knopf löschst du einen davon – nach einer
Rückfrage – endgültig. Nichts wird von selbst gelöscht; du entscheidest.

## Wenn etwas fehlt

Ist der Eingang leer, prüfe Ordner und Dateityp. Läuft bereits ein Auftrag,
warte auf dessen Abschluss. Schlägt die Verarbeitung fehl, prüfe Länge und
Abspielbarkeit des Videos und wähle **Erneut versuchen**. Ohne Tonspur oder
längere Tonpausen bleibt die Schnittliste leer.
