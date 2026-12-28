# Geteilte Erinnerungen

> Mit Uhrzeit erinnern lassen („Erinnere mich um 18 Uhr …“): siehe
> [Erinnern und Gedächtnis](erinnern-gedaechtnis.md).

🇬🇧 [English](../../en/wiki/02-dienste/erinnerungen.md) · 🇩🇪 **Deutsch**

Erinnerungslisten vom iPhone – auch mit anderen geteilte, etwa eine
Einkaufsliste – im Chat abfragen und ergänzen lassen. Auf dem iPhone
bestätigst du Änderungen. Für den Mac kannst du einzelne Listen ausdrücklich
für die automatische Bearbeitung freigeben.

---

## Ziel

Nach diesem Artikel fragst du im Chat, was auf einer Liste steht, lässt das
Modell etwas ergänzen und bestätigst die Änderung auf dem iPhone.

---

## Voraussetzungen

- Die Mnemosyneum-App auf dem iPhone ist installiert und verbunden.
- Geteilte Listen erreichen Home Assistant nicht (CalDAV liefert sie nicht).
  Deshalb übernimmt das iPhone das Abgleichen.

---

## Schritt-für-Schritt-Anleitung

1. **Listen wählen:** In der App Tab **„Nachrichten“** → mit Face ID entsperren
   → Abschnitt **„Erinnerungen“**. Beim ersten Mal den Zugriff auf Erinnerungen
   erlauben und die gewünschten Listen auswählen.
2. **Abgleich:** Ab dann schickt die App die gewählten Listen automatisch an
   den Server – beim Öffnen, wenn sich eine Liste ändert, und regelmäßig im
   Hintergrund. Mit **„Jetzt abgleichen“** geht es sofort.
3. **Im Chat fragen:** In Open WebUI zum Beispiel: „Was steht auf meiner Liste
   Einkaufen?“
4. **Ergänzen lassen:** „Setz Milch auf die Liste Einkaufen.“ Das Modell legt
   nur einen **Vorschlag** an; du bekommst eine Push-Nachricht.
5. **Bestätigen:** In der App (entsperrt) im Abschnitt „Erinnerungen“ den
   Vorschlag mit **„Ja“** übernehmen oder mit **„Nein“** verwerfen. Erst nach
   „Ja“ steht der Eintrag in der Liste – auch bei allen, mit denen sie geteilt ist.

---

## Gut zu wissen

- **Nur deine Auswahl:** Die App liest nur die Listen, die du gewählt hast.
- **Hochladen ohne Entsperren, Schreiben nur mit Ja:** Das Hochladen läuft im
  Hintergrund ohne Face ID. Vorschläge ansehen und bestätigen geht nur entsperrt.
- **Geteilte Listen enthalten Einträge anderer Personen.** Sie liegen danach auch
  auf deinem Server (`config/mnemo/erinnerungen/`, nicht in Git).
- **Wie oft im Hintergrund** abgeglichen wird, bestimmt iOS. Beim Öffnen
  versucht die App einen Abgleich mit dem lokal verfügbaren Stand.

## Wenn offene Einträge fehlen

Die Serverkopie enthält höchstens 300 Einträge pro Liste. Offene Einträge
haben Vorrang, auch wenn davor bereits Hunderte erledigte stehen. Bei mehr
als 300 offenen Einträgen werden die ersten 300 in der Reihenfolge des
Geräts übernommen. Die Originalliste in Apple Erinnerungen bleibt erhalten.
Das Fokus-Briefing zählt die offenen Einträge der Serverkopie.

Ein frischer Zeitstempel bestätigt den Empfang vom Gerät. Ob iCloud alle
Änderungen an einer geteilten Liste schon an dieses Gerät übertragen hat,
lässt sich daran nicht erkennen. Wähle eine Liste nur auf einem Gerät für
den Abgleich aus. Bei mehreren Listen mit demselben Namen überspringt der
aktualisierte Mac-Agent den Abgleich dieser Listen. Verwende eindeutige Namen.
Hinweise und Listenübertragungen haben getrennte Anfragelimits. Nach einer
Ablehnung mit HTTP 429 kann der nächste Abgleich wieder gelingen.

---

## Über den Mac (autonom, ohne Ja/Nein)

Für einzelne Listen kann statt der iPhone-Brücke der **Mac** den Abgleich
übernehmen (der Mac-Agent läuft ohnehin dauerhaft).
Dann darf der Agent in diesen Listen **selbst** Einträge anlegen und abhaken –
ohne dass du jedes Mal „Ja" tippst –, und iCloud bringt sie auf iPhone und iPad.

- **Einschalten:** auf der Seite **`/mac`** unter „Erinnerungen" den Schalter
  setzen und die Liste(n) eintragen (Standard „KI-Aufgaben"). Einmalig in der
  Mac-App „Erinnerungen: Voller Zugriff" erlauben.
- **Pro Liste getrennt:** Eine so gewählte Liste läuft **nur** über den Mac,
  alle anderen weiter über die iPhone-Brücke mit Ja/Nein – nichts wird doppelt
  geschrieben.
- **Abkapselung:** Der Mac fasst nur die genannte(n) Liste(n) an; deine privaten
  Listen bleiben unberührt. Standardmäßig ist alles **aus**.

---

## Mehr dazu

- [Nachrichten](nachrichten.md)
- [Werkzeuge im Chat](chat-werkzeuge.md)
- Technik: ADR-0173, ADR-0178
