# Logs lesen

Wie du dir genau ansiehst, was ein Sprint oder eine Task gerade tut oder
getan hat.

---

## Ziel

Nach diesem Artikel kannst du das Log eines Auftrags anzeigen und
fortlaufend mitverfolgen, während er noch läuft.

---

## Voraussetzungen

Eine Auftrags-ID (siehe [Status überwachen](status-ueberwachen.md),
`mnemo queue`, falls du sie nicht mehr weißt).

---

## Schritt-für-Schritt-Anleitung

1. **Die letzten Zeilen des Logs anzeigen:**
   ```
   mnemo logs <id>
   ```
2. **Dem Log fortlaufend zusehen, während der Auftrag noch läuft:**
   ```
   mnemo logs <id> -f
   ```
   Mit `Strg+C` beendest du nur das Zusehen — der Auftrag selbst läuft
   davon unberührt weiter.

Im Log siehst du in etwa: wann der Auftrag gestartet wurde, welcher
Agent ihn bearbeitet, und danach die eigentliche Ausgabe des Agenten —
bei einem echten Sprint/einer echten Task also im Wesentlichen das, was
der Agent während der Bearbeitung "denkt" und tut.

---

## Erfolgskontrolle

`mnemo logs <id>` zeigt echten Text, keine leere Ausgabe und keine
Fehlermeldung über eine fehlende Log-Datei.

---

## Typische Fehler

- **"kein Log für Auftrag ... gefunden":** falsche oder nicht mehr
  existierende ID — mit `mnemo queue` prüfen.
- **Das Log wirkt "hängen geblieben" (keine neuen Zeilen mehr, Status
  aber noch `RUNNING`):** bei einem echten, KI-gestützten Agenten kann
  ein einzelner Schritt (z. B. eine komplexe Analyse) eine Weile ohne
  sichtbare Zwischenausgabe dauern — das ist nicht automatisch ein
  Fehler. Mit `mnemo status <id>` den gemeldeten Bearbeitungsschritt
  ("Phase") gegenprüfen.
- **Sehr lange, technisch wirkende Ausgabe:** normal bei einem echten
  Agentenlauf — das Log ist absichtlich die vollständige, unveränderte
  Ausgabe, nicht eine gekürzte Zusammenfassung (die steht im Bericht,
  siehe [Reports lesen](reports-lesen.md)).

---

## Rückgängig machen

Entfällt — Logs ansehen verändert nichts am Auftrag oder am System.

---

## Weiterführende Artikel

- [Status überwachen](status-ueberwachen.md)
- [Reports lesen](reports-lesen.md)
