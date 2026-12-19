# Kreativstudio für eigene Videos

🇬🇧 [English](../../en/wiki/04-betrieb/kreativstudio.md) · 🇩🇪 **Deutsch**

Das Kreativstudio erstellt auf deinem Server drei Titelbilder, einen
Hochformatclip und eine Liste mit Schnittvorschlägen. Das Original bleibt
unverändert. Du entscheidest, welche Vorschläge du übernimmst. Das Studio
lädt nichts hoch und veröffentlicht nichts.

## Ein Video vorbereiten

1. Öffne im Dashboard **Kreativstudio** (`/studio.html`). Gib den
   **API-Schlüssel für Verwalter** ein und wähle **Studio öffnen**.
2. Kopiere ausschließlich eigene Videos direkt in den Serverordner
   `Archive/Kreativstudio`. Unter **Eingang** kannst du den Pfad kopieren.
   Verwende keine fremden Aufnahmen oder Daten Dritter.
3. Warte nach dem Kopieren mindestens **120 Sekunden**, ohne die Datei zu
   ändern. Wähle im **Eingang** bei Bedarf **Neu laden**.

**Vom iPhone, iPad oder Mac:** Statt zu kopieren tippst (bzw. klickst) du im
**Eingang** auf das Hochladen-Symbol (Pfeil nach oben) und wählst ein Video aus
**Dateien** oder **Fotos**. Es landet direkt im Eingang (bis 6 GB). Am Mac
nutzt du dafür das **Dashboard-Fenster der Mnemosyneum-App** (der Browser lädt
die Seite dort oft nicht); der Datei-Dialog zeigt den Finder und über die
Seitenleiste „Medien" die Fotos-Mediathek. Danach gilt die kurze Wartezeit aus
Schritt 3.

Das Studio berücksichtigt nur sichtbare, reguläre Dateien im Format
MP4, MOV, WebM oder MKV. Unterordner, versteckte Dateien und symbolische
Links werden übersprungen. Pro Video gelten **maximal 8 GiB und 2 Stunden**.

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

Ist der Eingang leer, prüfe Ordner, Dateityp und Wartezeit. Läuft bereits
ein Auftrag, warte auf dessen Abschluss und lade den Eingang neu. Bei einem
Video ohne Tonspur oder ohne längere Tonpausen bleibt die Schnittliste leer.
