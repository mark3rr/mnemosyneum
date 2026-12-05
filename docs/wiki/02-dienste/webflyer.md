# Webflyer-Agent

Aus einem Flyer wird eine kleine Website: Der Agent liest Texte, Farben und
Schriftstil aus, baut eine einseitige Seite mit Impressum, Datenschutz und
Karte, und du passt sie im Dialog an. Danach geht sie über „Seiten
veröffentlichen“ auf den Webspace des Kunden (ADR-0142).

---

## Ziel

Nach diesem Artikel kannst du aus einem Flyer einen Webflyer erzeugen,
bearbeiten und veröffentlichen, und du weißt, wie die Daten des Kunden
geschützt sind.

---

## Voraussetzungen

- Eine NVIDIA-Grafikkarte und das Vision-Modell `qwen2.5vl:7b` in Ollama
  (der Installer lädt es).
- Eine Verbindung zum Webspace des Kunden (Seite **Backup → Verbindungen**).
- Der API-Schlüssel (wie auf den anderen Seiten).

---

## Schritt-für-Schritt-Anleitung

1. Dashboard → **Webprojekte** → „+ Neuer Webflyer aus einem Flyer“, oder
   direkt `/webflyer` öffnen.
2. **Neues Projekt** anlegen (z. B. Name des Kunden).
3. **Flyer hochladen** (Foto, JPG/PNG oder PDF). Der Agent liest ihn aus,
   das dauert etwa eine Minute. Rechts erscheint die **Vorschau**.
4. **Texte prüfen und ändern**: Name, Slogan, Einleitung, Abschnitte,
   Angebot, Öffnungszeiten, Kontakt. Formatierung mit `**fett**`, `*kursiv*`,
   Listen mit `- `. Dann **Speichern & neu bauen**.
5. **Stil-Dialog**: schreib, was anders werden soll, z. B. „Hintergrund
   hell“ oder „Farben wärmer“. Der Agent ändert Stil oder Texte und baut neu.
6. **Impressum und Datenschutz** in der Vorschau öffnen und prüfen. Es sind
   Vorlagen, die mit den Daten des Flyers gefüllt werden -- vor der
   Veröffentlichung rechtlich prüfen.
7. **Veröffentlichen**: Verbindung und Zielordner wählen, „An Seiten
   veröffentlichen übergeben“. Danach auf der Seite **Backup → Seiten
   veröffentlichen** die Änderungen ansehen und hochladen (mit Rückgängig).

---

## Datenschutz für deine Kunden

- Der Flyer ist eine Kundendatei. Er liegt nur in
  `/var/lib/mnemo-webflyer/<projekt>`, nicht im Repo, nicht in der
  Wissensbasis und in keinem Backup.
- Der Agent arbeitet als eigener Benutzer **ohne Netzwerk**; das Modell
  erreicht er nur über ein Tor, das nichts außer Chat-Anfragen durchlässt.
- Die Original-Datei wird bei der Übergabe gelöscht, ganze Projekte nach 90
  Tagen ohne Änderung.
- Die fertige Website lädt nichts von Dritten (keine Google Fonts, keine
  Cookies); die Karte erst nach einem Klick.

---

## Erfolgskontrolle

Nach dem Hochladen zeigt die Vorschau eine Seite in den Farben des Flyers mit
seinen Texten. `sudo python3 scripts/webflyer/isolation-check.py` meldet
`0 Fehler`.

---

## Typische Fehler

- **Status „fehler“**: Das Protokoll steht unter der Seite. Häufig ist das
  Vision-Modell nicht geladen (`docker exec ollama ollama list`).
- **Farben passen nicht**: im Bereich Gestaltung direkt ändern oder im
  Stil-Dialog beschreiben.
- **Vorschau leer**: einmal neu laden; die Vorschau braucht das Ticket des
  Projekts und erscheint erst, wenn der Agent fertig ist.

---

## Rückgängig machen

Projekt löschen entfernt alle Daten des Kunden vom Server. Eine schon
veröffentlichte Seite nimmst du auf der Seite Backup mit „Rückgängig“ zurück.

---

## Weiterführende Artikel

- [Backups](../04-betrieb/backups.md) — Seiten veröffentlichen
- [Website-CMS](../04-betrieb/website-cms.md) — das eigene Flat-File-CMS
- [Lokaler Agent](../06-mnemo/lokaler-agent.md)
