# Werkzeuge im Chat

Was Open WebUI über das reine Antworten hinaus kann: eigene Dateien finden und
öffnen, Kalender und Listen abfragen, im Web suchen, Code ausführen,
hochgeladene Dateien ablegen und das passende Coding-Modell wählen.

---

## Ziel

Nach diesem Artikel nutzt du im Chat deine Dateien, Termine und Listen, suchst
im Web und lässt Code laufen – und weißt, wo die Grenzen liegen.

---

## Voraussetzungen

- Open WebUI ist eingerichtet (siehe [Open WebUI](open-webui.md)) und du bist
  angemeldet.
- Das Werkzeug **„Mnemosyneum Dateien“** richtet die Installation selbst ein und
  hängt es an das Standard-Chatmodell. Nutzt das Modell es nicht von selbst, im
  Chat unter dem Werkzeug-Symbol einschalten.

---

## Schritt-für-Schritt-Anleitung

### Dateien finden und öffnen

1. Fragen: „Zeig mir meine Rechnung vom Stromanbieter.“
2. Das Werkzeug sucht in **Private, Public, Archive**, im Projekt und (nur lesend)
   in `/etc`. Mehrere Wörter dürfen in beliebiger Reihenfolge im Ordner- oder
   Dateinamen stehen.
3. Das Dokument erscheint als **Objekt** unter der Antwort. Ein Tipp zeigt den
   Text, der Link öffnet das **Original** (15 Minuten gültig).

### Ändern, Löschen, Ablegen – nur mit Bestätigung

- Das Modell **schlägt vor**, was passiert, und nennt eine Nummer. Erst wenn du
  zustimmst, führt es den Vorschlag aus. Ein Vorschlag verfällt nach 10 Minuten.
- **Hochgeladene Dateien ablegen:** Datei im Chat anhängen und sagen, wohin sie
  soll, z. B. „Leg das unter Private/Dokumente/Rechnungen ab.“ Der Zielordner wird
  bei Bedarf angelegt; die Datei wird kopiert.

### Kalender und Listen

- „Was steht diese Woche im Familienkalender?“ – liest die Kalender aus
  Home Assistant (nur lesend).
- Erinnerungs- und Einkaufslisten: siehe [Geteilte Erinnerungen](erinnerungen.md).

### Websuche

- Im Chat das **Globus-Symbol** einschalten und fragen. Gesucht wird über deine
  eigene Suchmaschine (SearXNG) – ohne Konto bei einem Anbieter.

### Code ausführen

- Code läuft in einem eigenen Container auf dem Server, mit Internet und vielen
  Python-Bibliotheken (pandas, scipy, matplotlib …).
- Beispiel: Tabelle anhängen und „werte das aus und zeichne ein Diagramm“.

### Coding-Modell automatisch wählen

- Modell **„coder-auto“** wählen. Einfache Aufgaben gehen an das schnelle,
  schwierige (Architektur, Refaktorierung, viele Dateien) an das große Modell.
- Mit `[schnell]` oder `[gründlich]` im Text erzwingst du die Wahl.

---

## Grenzen und Sicherheit

- **Gesperrt** – auch für dich: Zugangsdaten, private Schlüssel und
  Passwortdateien. Sie würden sonst im Chatverlauf landen.
- **Code-Container:** sieht deine Ordner nur **lesend** und schreibt nur in
  seinen eigenen Arbeitsordner. Er hat keine Sonderrechte und keinen Zugriff auf
  den Server selbst. So kann Code deine Dateien nicht am Bestätigungsschritt
  vorbei ändern.
- **Nur dein Konto:** Das Werkzeug läuft unter deiner Anmeldung in Open WebUI.

---

## Mehr dazu

- [Nachrichten](nachrichten.md) · [Geteilte Erinnerungen](erinnerungen.md)
- Technik: ADR-0173 (Dateien, Coding-Router), ADR-0174 (Websuche, Code-Ausführung)
