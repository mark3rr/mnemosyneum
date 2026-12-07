# Webflyer-Agent

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/webflyer.md)

Aus einem Flyer wird eine fertige Website: Der Agent liest Texte, Produkte und
Preise, Farben und Schriftstil aus und baut daraus Seiten des eigenen
Flat-File-CMS – Speisekarte bzw. Leistungen, Öffnungszeiten, Kontakt,
Google-Karte, Impressum und Datenschutz. Du prüfst und bearbeitest, testest
geschützt auf dem Webspace und schaltest scharf. Danach lässt sich die Website
direkt in ihrem eigenen Backend pflegen. Alles läuft lokal auf dem Mnemosyneum
(ADR-0142, ADR-0145 bis ADR-0148).

---

## Ziel

Nach diesem Artikel kannst du für mehrere Kunden Websites aus Flyern erzeugen,
bearbeiten, geschützt testen, freischalten und später pflegen – und du weißt,
wie die Daten der Kunden geschützt sind.

---

## Voraussetzungen

- Eine NVIDIA-Grafikkarte, das Vision-Modell `qwen2.5vl:7b` in Ollama, die
  Texterkennung `tesseract-ocr` und `php-cli` (richtet alles der Installer ein).
- Für den Webspace des Kunden: SFTP-, FTPS- oder FTP-Zugang und **PHP 8.1** oder
  neuer.
- Der API-Schlüssel (wie auf den anderen Seiten; einmal pro Gerät).

---

## Schritt-für-Schritt-Anleitung

Die Seite `/webflyer` (Dashboard → **Webprojekte** → „Kunden-Websites“, oder die Adresse direkt) hat
oben drei Reiter: **Websites**, **Kunden**, **Einstellungen**.

**Einmalig einrichten**

1. **Kunden** → „+ Neuer Kunde“: Name und – falls vorhanden – Webspace (Typ,
   Server, Benutzer, Passwort, Standard-Ordner, Adresse). **Verbindung testen**
   zeigt die Ordner auf dem Webspace.
2. Optional **Einstellungen** → „Mein Vorschau-Bereich“: eine eigene Verbindung
   (von der Seite Backup), ein Ordner (z. B. `html/vorschau`) und dessen
   Adresse – dort können Testkopien liegen statt beim Kunden.

**Website erstellen**

3. **Websites** → „+ Neue Website“: Kunde wählen, Name, Flyer (Foto, Bild oder
   PDF) → **Anlegen & Flyer auslesen lassen**. Nach etwa 20–30 Sekunden steht
   rechts die **Vorschau**.
4. Oben zeigt eine Schrittleiste, wo die Website steht: **Flyer → Inhalte
   prüfen → Testen → Live**.

**Inhalte prüfen** (Unterreiter **Inhalte**)

5. Seite wählen (Start, Impressum, Datenschutz …) und im **WYSIWYG-Editor**
   bearbeiten: Überschriften, fett, Listen, Tabellen, Links, **Bilder** und
   **Codeblöcke**. Bausteine wie `[[karte]]` und `[[visitenkarte]]` stehen
   allein in einer Zeile. **Speichern**. Titel und Menü-Position stehen unter
   „Seiteneinstellungen“.
   - **Bilder** (PNG, JPG, WebP oder SVG bis 5 MB, z. B. Partnerlogos): mit dem
     Bild-Knopf im Editor hochladen und einfügen, oder in der Karte **Bilder**
     darunter hochladen und mit **Einfügen** an die Cursorstelle setzen.
   - **Codeblöcke**: Knopf „Codeblock“ im Editor. Der Inhalt erscheint auf der
     Website als Text in Festbreitenschrift und wird nie ausgeführt.
6. Oder den **Assistenten** fragen, z. B. „auf der Startseite einen Satz zur
   Lieferung ergänzen“ – oder im **Coder-Chat** (Open WebUI, Modell
   **Mnemo-Coder**), z. B. „Ändere beim Webflyer Anadolu Grill den Preis für
   Dürüm auf 8 €“. Für Kundenarbeit einen **temporären Chat** nutzen.

**Aussehen** (Unterreiter **Gestaltung & Kontakt**)

7. **Aufbau**: „Alles auf einer Seite (Webflyer)“ – Speisekarte bzw.
   Leistungen stehen direkt aufgeklappt auf der Startseite, wie auf dem Flyer
   (Standard) – oder „als eigene Seite“ mit Menüpunkt. Umschalten verschiebt
   nur den Abschnitt, eigene Änderungen bleiben.
8. Farben, Schriftstil und Kontaktdaten (Visitenkarte, Karte, vCard) ändern,
   **Speichern**. Unter **Logo** das Logo des Kunden hochladen (PNG, JPG, WebP
   oder SVG): Es ersetzt das erzeugte Monogramm im Kopf der Website und als
   Symbol im Browser-Tab; breite Schriftzug-Logos behalten ihr Format.
   **Logo entfernen** bringt das Monogramm zurück.

**Testen und freischalten** (Unterreiter **Veröffentlichen**)

9. **1 · Wohin**: Kunde, Testort („direkt auf dem Webspace des Kunden“ oder
   „auf meinem Webspace“), Ordner und Adresse für live.
10. **2 · Testen**: **Testversion hochladen**. Besucher sehen nur eine
    **Baustellenseite**; mit dem **Vorschau-Passwort** (steht dort) öffnen du
    und der Kunde die echte Seite. Impressum und Datenschutz bleiben
    öffentlich, Suchmaschinen bekommen „noindex“.
11. **3 · Scharf schalten**: Impressum, Datenschutz, Preise und Kontakt
    prüfen, die vier Haken setzen, **Scharf schalten**. Die Website geht ohne
    Baustelle auf den Webspace des Kunden; eine Testkopie auf deinem Webspace
    wird entfernt. **Zurück in den Testbetrieb** geht jederzeit.

Vor jedem Hochladen wird der alte Stand auf dem Webspace gesichert
(„Rückgängig“ auf der Seite Backup → Seiten veröffentlichen).

---

## Die Website später im Backend pflegen

Jede Website hat ein eigenes Backend: `<Adresse>/admin` (Adresse und Passwort
stehen unter **Veröffentlichen → Backend der Website**). Dort lässt sich alles
ohne das Mnemosyneum pflegen.

**Geheime Backend-Adresse (zusätzlicher Schutz, ADR-0171):** Mit dem Haken
„Geheime Backend-Adresse“ liegt das Backend unter einer zufälligen Adresse wie
`<Adresse>/24epx6hkuxhq` statt `/admin`. Bots, die auf jeder Website `/admin`
ausprobieren, finden dann keine Anmeldeseite (`/admin` liefert „nicht
gefunden“), und robots.txt nennt die Adresse nicht. Gilt ab dem nächsten
Hochladen; danach dem Kunden die neue Adresse geben. **Neue Adresse** erzeugt
eine andere, Haken weg führt zurück zu `/admin`.

Im Backend:

- **Seiten** im selben WYSIWYG-Editor, mit Live-Vorschau; neue Seiten anlegen.
- **Bilder** hochladen und einfügen.
- **Website & Kontakt**: Name, Kontaktdaten, Farben, Schriftstil, eigenes
  Passwort ändern (mindestens 12 Zeichen).
- Sicherheit: Passwort (PBKDF2), nach 5 Fehlversuchen 15 Minuten Sperre,
  Sitzung nur für den Admin-Bereich, Abmeldung nach Untätigkeit,
  Sicherheitstoken bei jeder Änderung.

**Abgleich:** Wurde im Backend etwas geändert, hält das nächste Hochladen von
`/webflyer` an und fragt nach. **Änderungen vom Webspace übernehmen** holt
Seiten, Name, Kontakt und Gestaltung ins Projekt; „trotzdem überschreiben“
braucht eine zweite Bestätigung. So geht nichts verloren, egal wo bearbeitet
wurde.

---

## Datenschutz für deine Kunden

- Der Flyer ist eine Kundendatei. Er liegt nur in
  `/var/lib/mnemo-webflyer/<projekt>`, nicht im Repo, nicht in der Wissensbasis
  und in keinem Backup, und wird beim ersten Hochladen gelöscht. Ganze
  Projekte verschwinden nach 90 Tagen ohne Änderung.
- Der Agent arbeitet als eigener Benutzer **ohne Netzwerk**; das Modell
  erreicht er nur über ein Tor, das nichts außer Chat-Anfragen durchlässt.
- Die Passwörter der Websites (`/var/lib/mnemo-webflyer/.zugang`) und die
  **Webspace-Zugänge der Kunden** (`/var/lib/mnemo-webflyer/.kunden`) sind nur
  für root lesbar – nicht bei deinen eigenen Verbindungen, nicht in Git, in
  keinem eigenen Backup. Auf der Seite Backup erscheinen sie als
  Kunden-Verbindungen, weil das Hochladen denselben Weg nutzt.
- Der Coder-Chat nutzt einen eigenen Schlüssel, der nur die Webflyer-Routen
  darf. Was er liest, steht aber im Chatverlauf – darum temporäre Chats.
- Die fertige Website lädt nichts von Dritten (keine Google Fonts, keine
  Cookies für Besucher); die Karte erst nach einem Klick.
- Hochgeladene Logos und Bilder sind ebenfalls Kundendaten: Sie liegen im
  Projektordner und verschwinden mit dem Projekt. SVG-Dateien werden beim
  Hochladen neu aufgebaut, nur Zeichenelemente bleiben (keine Skripte, keine
  externen Verweise). Auf dem Webspace und in der Vorschau bekommen SVGs
  zusätzlich eine Sicherheitsrichtlinie, die Skripte blockiert (ADR-0170).
- Prüfung: `sudo python3 scripts/webflyer/isolation-check.py` meldet `0 Fehler`.

---

## Erfolgskontrolle

Nach dem Flyer zeigt die Vorschau eine Seite in den Farben des Flyers mit
Texten und Preisen. Auf dem Webspace erscheint ohne Vorschau-Passwort die
Baustellenseite; nach dem Scharfschalten die echte Seite.

---

## Typische Fehler

- **Status „fehler“**: Das Protokoll steht oben. Häufig ist das Vision-Modell
  nicht geladen (`docker exec ollama ollama list`).
- **Einzelne Wörter falsch gelesen**: im Editor korrigieren; Preise immer gegen
  den Flyer prüfen.
- **„Kopfdaten zwischen --- fehlen“**: Die Seiteneinstellungen müssen mit `---`
  beginnen und enden.
- **„Webspace und Zielordner fehlen“**: unter **Veröffentlichen → 1 · Wohin**
  Kunde und Ordner eintragen (beim Testort „mein Webspace“: Einstellungen).
- **Hochladen hält an („im Backend etwas geändert“)**: gewollt, siehe Abgleich.
- **Webspace zeigt PHP-Code oder Fehler 500**: Der Webspace hat kein oder zu
  altes PHP.
- **Coder-Chat ändert nichts**: Modell **Mnemo-Coder** wählen.

---

## Rückgängig machen

Einen hochgeladenen Stand nimmst du auf der Seite Backup mit „Rückgängig“
zurück, eine freigeschaltete Website mit **Zurück in den Testbetrieb**.
**Website löschen** (unten unter Veröffentlichen) entfernt alle Daten des
Kunden vom Server, auf dem Webspace bleibt alles stehen.

---

## Weiterführende Artikel

- [Backups](../04-betrieb/backups.md) — Verbindungen, Seiten veröffentlichen, Rückgängig
- [Open WebUI](open-webui.md) — der Coder-Chat
- [Lokaler Agent](../06-mnemo/lokaler-agent.md)
