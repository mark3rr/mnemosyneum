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
2. **Kunde** und **Website** eintragen, **+ Neue Website**. Ein Kunde kann
   mehrere Websites haben; die Liste ist nach Kunden gruppiert.
3. **Flyer hochladen** (Foto, JPG/PNG oder PDF). Der Agent liest ihn in etwa
   20–30 Sekunden aus, rechts erscheint die **Vorschau**. Links in der
   Vorschau funktionieren wie auf der echten Seite.
4. **Seiten bearbeiten**: Seite wählen (start, produkte, impressum, …), oben
   die Kopfdaten (Titel, Menü-Position), darunter der Inhalt im
   **WYSIWYG-Editor** (Überschriften, fett, Listen, Tabellen, Links; unten
   rechts lässt sich auf Markdown umschalten). Bausteine wie `[[karte]]` und
   `[[visitenkarte]]` stehen allein in einer Zeile. **Speichern & neu bauen**.
5. **Kontakt** (Visitenkarte, Karte, vCard) und **Gestaltung** (Farben,
   Schriftstil) darunter ändern.
6. **Stil-Dialog**: schreib, was anders werden soll, z. B. „Farben wärmer“
   oder „auf der Startseite einen Satz zur Lieferung ergänzen“.
7. **Oder im Coder-Chat** (Open WebUI, Modell **Mnemo-Coder**): z. B. „Ändere
   beim Webflyer Anadolu Grill den Preis für Dürüm auf 8 €“. Der Coder liest
   die Seiten über sein Werkzeug „Webflyer“ und speichert die Änderung; die
   Vorschau zeigt sie danach. Für Kundenarbeit am besten einen
   **temporären Chat** nutzen (siehe unten).
8. **Hochladen**: Verbindung, Zielordner und Adresse eintragen, **Jetzt auf
   den Webspace hochladen**. Vorher wird der alte Stand gesichert
   („Rückgängig“ auf der Seite Backup).
9. **Testbetrieb**: Die Seite steht jetzt auf dem Webspace, aber Besucher
   sehen nur eine **Baustellenseite**. Mit dem **Vorschau-Passwort** (steht
   im Bereich Veröffentlichen) öffnen du und der Kunde die echte Seite.
   Impressum und Datenschutz bleiben öffentlich, Suchmaschinen bekommen
   „noindex“.
10. **Scharf schalten**: Impressum, Datenschutz, Preise und Kontakt prüfen,
    die vier Haken setzen, **Scharf schalten**. Die Seite wird ohne
    Baustelle neu hochgeladen und ist öffentlich. **Zurück in den
    Testbetrieb** geht jederzeit.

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
