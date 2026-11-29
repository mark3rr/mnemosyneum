# Reports lesen

Wie du dir nach einem abgeschlossenen Sprint oder einer Task die
Zusammenfassung ansiehst.

---

## Ziel

Nach diesem Artikel kannst du den Abschlussbericht eines Auftrags
abrufen und weißt, was darin normalerweise steht.

---

## Voraussetzungen

Eine Auftrags-ID (siehe [Status überwachen](status-ueberwachen.md)).

---

## Schritt-für-Schritt-Anleitung

1. Tippe:
   ```
   mnemo report <id>
   ```
2. Ist der Auftrag noch nicht fertig, meldet `mnemo` das stattdessen
   (mit dem aktuellen Status) — der Bericht entsteht erst zum Schluss.

Ein Bericht enthält üblicherweise: eine kurze Zusammenfassung, was
getan wurde, die Testergebnisse, und verbleibende offene Punkte — dasselbe
Muster, das auch für die großen, von Hand angestoßenen Sprints in diesem
Projekt verwendet wird.

---

## Erfolgskontrolle

Bei einem fertigen (`FINISHED` oder `FAILED`) Auftrag zeigt
`mnemo report <id>` echten, lesbaren Text statt der
"noch kein Abschlussbericht"-Meldung.

---

## Typische Fehler

- **"noch kein Abschlussbericht vorhanden":** der Auftrag läuft noch
  (`mnemo status <id>` prüfen) oder ist fehlgeschlagen, bevor er einen
  Bericht schreiben konnte — in dem Fall gibt
  [Logs lesen](logs-lesen.md) den besten Hinweis, woran es lag.
- **Der Bericht wirkt unvollständig:** kann bei einem abgebrochenen
  (`CANCELLED`) Auftrag passieren, da er mitten in der Arbeit gestoppt
  wurde — kein Fehler, sondern die erwartete Folge eines Abbruchs.

---

## Rückgängig machen

Entfällt — einen Bericht lesen verändert nichts.

---

## Weiterführende Artikel

- [Status überwachen](status-ueberwachen.md)
- [Logs lesen](logs-lesen.md)
- [Sprint erstellen](sprint-erstellen.md), [Task erstellen](task-erstellen.md)
