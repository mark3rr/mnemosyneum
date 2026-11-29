# Die Wissensbasis durchsuchen

Wie du mit `mnemo search` die Wissensbasis nach passenden Stellen
durchsuchst, ohne dass Mnemosyneum daraus eine formulierte Antwort
erzeugt.

---

## Ziel

Nach diesem Artikel weißt du, wann `mnemo search` statt
[`mnemo ask`](frage-stellen.md) die richtige Wahl ist, und kannst die
gefundenen Treffer lesen und einordnen.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius.

---

## Schritt-für-Schritt-Anleitung

1. Tippe deinen Suchbegriff oder deine Frage:
   ```
   mnemo search "Welche Container laufen?"
   ```
2. Wie bei jedem `mnemo`-Befehl, der einen Auftrag startet, bekommst du
   sofort eine Auftrags-ID.
3. Sobald `mnemo status <id>` `FINISHED` zeigt, lies die Treffer mit
   `mnemo report <id>`.
4. Jeder Treffer zeigt eine Ähnlichkeitsbewertung (je näher an 1, desto
   passender), den Titel und Dateipfad des Wissensobjekts, aus dem er
   stammt, sowie einen Ausschnitt des eigentlichen Texts.

> **Private Inhalte:** Wissensobjekte mit dem Schlagwort `privat` oder
> aus einem privaten Thema (z. B. Gesundheit) bleiben hier ausgeblendet.
> Als Eigentümer bekommst du sie mit `--privat` dazu, z. B.
> `mnemo search --privat "…"` (siehe
> [Wissensobjekte](../03-wissenssystem/wissensobjekte.md#private-wissensobjekte)).

---

## Erfolgskontrolle

Du siehst eine nummerierte Liste von Treffern mit Bewertung, Titel,
Quelle und Textausschnitt — oder, wenn nichts Passendes existiert, den
Hinweis "Keine relevanten Treffer in der Wissensbasis gefunden."

---

## Typische Fehler

- **`mnemo search` und `mnemo ask` verwechselt:** `search` zeigt dir die
  rohen Fundstellen zum Selberlesen, `ask` lässt daraus zusätzlich eine
  formulierte Antwort erzeugen. Nutze `search`, wenn du selbst
  nachlesen willst, welche Wissensobjekte zu einem Thema existieren;
  nutze `ask`, wenn du direkt eine Antwort willst.
- **Keine Treffer, obwohl du sicher bist, dass das Thema irgendwo steht:**
  Prüfe, ob die passende Wissensquelle überhaupt registriert und
  kuratiert wurde (siehe
  [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md))
  und ob `mnemo rag index` seitdem gelaufen ist.

---

## Rückgängig machen

Eine Suche verändert nichts an der Wissensbasis — nichts rückgängig zu
machen.

---

## Weiterführende Artikel

- [Eine Frage an die Wissensbasis stellen](frage-stellen.md)
- [Chat führen](chat-fuehren.md)
- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md)
- [Status überwachen](status-ueberwachen.md)
