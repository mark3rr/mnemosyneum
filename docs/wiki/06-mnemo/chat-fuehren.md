# Einen Chat mit der Wissensbasis führen

Wie du mit `mnemo chat` ein längeres Gespräch führst, statt jede Frage
einzeln mit `mnemo ask` zu stellen.

---

## Ziel

Nach diesem Artikel kannst du `mnemo chat` starten, mehrere Fragen
hintereinander stellen und weißt, worin sich `chat` von `ask` technisch
unterscheidet.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius. Eine offene, aktive
Terminal-Sitzung während des gesamten Gesprächs — anders als bei
`mnemo ask`/`sprint`/`task` läuft `mnemo chat` nicht im Hintergrund
weiter, wenn du die Sitzung schließt (Begründung siehe unten).

---

## Schritt-für-Schritt-Anleitung

1. Tippe:
   ```
   mnemo chat
   ```
2. Du wirst mit `Du:` zur Eingabe aufgefordert. Stelle deine erste
   Frage und drücke Enter.
3. Mnemosyneum antwortet direkt im Terminal (mit Quellenangabe), und du
   wirst erneut nach einer Eingabe gefragt.
4. Wiederhole das für so viele Fragen, wie du willst.
5. Beende den Chat mit einer leeren Eingabe (nur Enter drücken) oder
   Strg+D.
6. Nach dem Beenden zeigt `mnemo` dir, unter welcher Auftrags-ID der
   gesamte Gesprächsverlauf gespeichert wurde — abrufbar mit
   `mnemo report <id>`.

---

## Warum `chat` nicht im Hintergrund läuft

Alle anderen `mnemo`-Befehle, die einen Auftrag starten (`sprint`,
`task`, `ask`, `search`, `rag index`, `voice`), laufen unabhängig von
deiner Sitzung im Hintergrund weiter, weil sie keine laufende Eingabe
von dir brauchen. Ein Chat besteht per Definition aus einem
Hin-und-Her — er kann nicht "im Hintergrund weiterlaufen", während
niemand mehr antwortet. `mnemo chat` legt trotzdem einen Auftrag mit
eigener ID an, damit der Gesprächsverlauf genauso nachvollziehbar
bleibt wie bei jedem anderen Befehl (`mnemo status <id>`,
`mnemo report <id>` funktionieren identisch).

---

## Erfolgskontrolle

Nach dem Beenden zeigt dir `mnemo report <id>` den vollständigen
Gesprächsverlauf (jede Frage und jede Antwort in der Reihenfolge, in
der sie gestellt wurden).

---

## Typische Fehler

- **Die SSH-Verbindung bricht mitten im Chat ab:** Der bis dahin
  geführte Gesprächsverlauf ist im Auftrag bereits mitprotokolliert
  (`mnemo logs <id>` zeigt jede bisherige Frage/Antwort mit
  Zeitstempel), auch wenn der abschließende Bericht dadurch möglicherweise
  nicht mehr geschrieben wurde.
- **Eine einzelne Antwort schlägt fehl:** Der Chat läuft trotzdem
  weiter — nur diese eine Antwort wird als Fehlermeldung markiert,
  du kannst direkt weiterfragen.

---

## Rückgängig machen

Ein geführtes Gespräch verändert nichts an der Wissensbasis — nichts
rückgängig zu machen.

---

## Weiterführende Artikel

- [Eine Frage an die Wissensbasis stellen](frage-stellen.md)
- [Wissen durchsuchen](wissen-durchsuchen.md)
- [Status überwachen](status-ueberwachen.md)
- [Reports lesen](reports-lesen.md)
