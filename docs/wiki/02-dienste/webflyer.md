# Webflyer-Agent

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/webflyer.md)

Aus einem Flyer wird eine Website mit dem eigenen CMS: Der Agent liest Texte,
Produkte und Preise, Farben und Schriftstil aus und schreibt daraus Seiten
(Start, Speisekarte bzw. Angebot, Impressum, Datenschutz, Google-Karte). Du
prüfst und bearbeitest sie – im Editor, im Stil-Dialog oder im Coder-Chat –
und lädst sie auf den Webspace des Kunden. Dort läuft sie zuerst im
geschützten Testbetrieb und wird nach deiner Prüfung scharf geschaltet
(ADR-0142, ADR-0145).

---

## Ziel

Nach diesem Artikel kannst du für mehrere Kunden Websites aus Flyern
erzeugen, bearbeiten, geschützt hochladen und freischalten, und du weißt,
wie die Daten der Kunden geschützt sind.

---

## Voraussetzungen

- Eine NVIDIA-Grafikkarte, das Vision-Modell `qwen2.5vl:7b` in Ollama und
  die Texterkennung `tesseract-ocr` (beides richtet der Installer ein).
- Eine Verbindung zum Webspace des Kunden (Seite **Backup → Verbindungen**).
  Der Webspace braucht **PHP 8.1** oder neuer.
- Der API-Schlüssel (wie auf den anderen Seiten).

---

## Schritt-für-Schritt-Anleitung

1. Dashboard → **Webprojekte**. Unter **Kunden-Websites** stehen alle
   Websites mit Status (Test/live); „Neue Kunden-Website“ öffnet `/webflyer`.
2. Einmalig: **Kunden & Webspace-Zugänge** aufklappen, Kunden anlegen und –
   falls vorhanden – seinen Webspace eintragen (SFTP/FTPS/FTP, Server,
   Benutzer, Passwort, Standard-Zielordner, Adresse). **Verbindung testen**
   zeigt die Ordner auf dem Webspace.
3. Einmalig, falls du Testkopien bei dir zeigen willst: **Mein
   Vorschau-Bereich** – eigene Verbindung, Ordner (z. B. `html/vorschau`) und
   dessen Adresse.
4. Kunde wählen, **Website** benennen, **+ Neue Website**. Ein Kunde kann
   mehrere Websites haben; die Liste ist nach Kunden gruppiert.
5. **Flyer hochladen** (Foto, JPG/PNG oder PDF). Der Agent liest ihn in etwa
   20–30 Sekunden aus, rechts erscheint die **Vorschau**. Links in der
   Vorschau funktionieren wie auf der echten Seite.
6. **Seiten bearbeiten**: Seite wählen (start, produkte, impressum, …), oben
   die Kopfdaten (Titel, Menü-Position), darunter der Inhalt im
   **WYSIWYG-Editor** (Überschriften, fett, Listen, Tabellen, Links; unten
   rechts lässt sich auf Markdown umschalten). Bausteine wie `[[karte]]` und
   `[[visitenkarte]]` stehen allein in einer Zeile. **Speichern & neu bauen**.
7. **Kontakt** (Visitenkarte, Karte, vCard) und **Gestaltung** (Farben,
   Schriftstil) darunter ändern.
8. **Stil-Dialog**: schreib, was anders werden soll, z. B. „Farben wärmer“
   oder „auf der Startseite einen Satz zur Lieferung ergänzen“.
9. **Oder im Coder-Chat** (Open WebUI, Modell **Mnemo-Coder**): z. B. „Ändere
   beim Webflyer Anadolu Grill den Preis für Dürüm auf 8 €“. Der Coder liest
   die Seiten über sein Werkzeug „Webflyer“ und speichert die Änderung; die
   Vorschau zeigt sie danach. Für Kundenarbeit am besten einen
   **temporären Chat** nutzen (siehe unten).
10. **Ziel und Testort** im Bereich Veröffentlichen: Kunde, **Testort**
    („direkt auf dem Webspace des Kunden“ oder „auf meinem Webspace“) sowie
    Ordner und Adresse für live (vorbelegt vom Kunden). **In den
    Testbetrieb hochladen**. Vorher wird der alte Stand gesichert
    („Rückgängig“ auf der Seite Backup).
11. **Testbetrieb**: Besucher sehen am Testort nur eine **Baustellenseite**.
    Mit dem **Vorschau-Passwort** öffnen du und der Kunde die echte Seite.
    Impressum und Datenschutz bleiben öffentlich, Suchmaschinen bekommen
    „noindex“. Auf deinem Webspace liegt jede Website in einem eigenen
    Unterordner mit Zufallsteil.
12. **Scharf schalten**: Impressum, Datenschutz, Preise und Kontakt prüfen,
    die vier Haken setzen, **Scharf schalten**. Die Seite geht ohne
    Baustelle auf den **Webspace des Kunden**; eine Testkopie auf deinem
    Webspace wird dabei entfernt. **Zurück in den Testbetrieb** schützt die
    Seite beim Kunden wieder.

---

## Später redaktionell bearbeiten

Jede Website hat einen eigenen Admin-Bereich: `<Adresse>/admin`. Das
Passwort steht auf der Seite `/webflyer` im Bereich Veröffentlichen. Dort
bearbeiten du oder der Kunde die Seiten im selben WYSIWYG-Editor, mit
Live-Vorschau.

- Anmeldung mit Passwort (PBKDF2), nach 5 Fehlversuchen 15 Minuten Sperre,
  Sitzung nur für den Admin-Bereich, Abmeldung nach Untätigkeit, jede
  Änderung mit Sicherheitstoken (CSRF).
- Achtung: Ein erneutes Hochladen von `/webflyer` überschreibt Seiten, die
  im Admin-Bereich der Website geändert wurden. Entweder dort oder hier
  bearbeiten.

---

## Datenschutz für deine Kunden

- Der Flyer ist eine Kundendatei. Er liegt nur in
  `/var/lib/mnemo-webflyer/<projekt>`, nicht im Repo, nicht in der
  Wissensbasis und in keinem Backup.
- Der Agent arbeitet als eigener Benutzer **ohne Netzwerk**; das Modell
  erreicht er nur über ein Tor, das nichts außer Chat-Anfragen durchlässt.
- Die Passwörter der Websites liegen root-only in
  `/var/lib/mnemo-webflyer/.zugang`, für den Agenten unsichtbar.
- Die **Webspace-Zugänge der Kunden** liegen root-only in
  `/var/lib/mnemo-webflyer/.kunden` – nicht bei deinen eigenen Verbindungen,
  nicht in Git, in keinem eigenen Backup. Auf der Seite Backup erscheinen
  sie als Kunden-Verbindungen, weil das Hochladen denselben Weg nutzt.
- Der Coder-Chat nutzt einen eigenen Schlüssel, der nur die Webflyer-Routen
  darf. Was er liest, steht aber im Chatverlauf – deshalb für Kunden einen
  temporären Chat verwenden.
- Die Original-Datei wird beim Hochladen gelöscht, ganze Projekte nach 90
  Tagen ohne Änderung.
- Die fertige Website lädt nichts von Dritten (keine Google Fonts, keine
  Cookies für Besucher); die Karte erst nach einem Klick.

---

## Erfolgskontrolle

Nach dem Hochladen des Flyers zeigt die Vorschau Seiten in den Farben des
Flyers mit seinen Texten und Preisen. Auf dem Webspace erscheint ohne
Vorschau-Passwort die Baustellenseite. `sudo python3
scripts/webflyer/isolation-check.py` meldet `0 Fehler`.

---

## Typische Fehler

- **Status „fehler“**: Das Protokoll steht unter der Seite. Häufig ist das
  Vision-Modell nicht geladen (`docker exec ollama ollama list`).
- **Einzelne Wörter falsch gelesen**: im Editor korrigieren; die Preise
  immer gegen den Flyer prüfen.
- **„Kopfdaten zwischen --- fehlen“**: Das Kopfdaten-Feld muss mit `---`
  beginnen und enden.
- **Webspace zeigt PHP-Code oder Fehler 500**: Der Webspace hat kein oder ein
  zu altes PHP.
- **Coder-Chat ändert nichts**: Modell **Mnemo-Coder** wählen und das
  Werkzeug „Webflyer“ eingeschaltet lassen.

---

## Rückgängig machen

Projekt löschen entfernt alle Daten des Kunden vom Server. Einen
hochgeladenen Stand nimmst du auf der Seite Backup mit „Rückgängig“ zurück,
eine freigeschaltete Seite mit **Zurück in den Testbetrieb**.

---

## Weiterführende Artikel

- [Backups](../04-betrieb/backups.md) — Seiten veröffentlichen
- [Website-CMS](../04-betrieb/website-cms.md) — das eigene Flat-File-CMS
- [Open WebUI](open-webui.md) — der Coder-Chat
- [Lokaler Agent](../06-mnemo/lokaler-agent.md)
