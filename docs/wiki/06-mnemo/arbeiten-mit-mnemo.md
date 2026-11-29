# Arbeiten mit mnemo

Der Überblick über den täglichen Arbeitsablauf mit dem Command Center —
welcher Befehl wofür da ist und in welcher Reihenfolge du sie benutzt.

---

## Ziel

Nach diesem Artikel weißt du, welchen `mnemo`-Befehl du für welchen
Schritt deiner Arbeit brauchst, ohne jeden einzelnen Artikel dieses
Kapitels gelesen zu haben.

---

## Voraussetzungen

Zugang zum Server per SSH oder Termius. Grundlagen zu `mnemo` selbst
stehen in [Das Mnemosyneum Command Center](../01-systemueberblick/mnemo-command-center.md).

---

## Schritt-für-Schritt-Anleitung

Der typische Ablauf, in der Reihenfolge, in der du die Befehle
tatsächlich brauchst:

1. **Verbinden und Zustand prüfen.** Nach dem Einloggen: `mnemo status`
   — ein kurzer Blick, ob alles läuft und ob gerade schon etwas
   arbeitet.
2. **Etwas Neues in Auftrag geben.** Ist die Arbeit groß und
   mehrteilig: [Sprint erstellen](sprint-erstellen.md) (`mnemo sprint`).
   Ist sie klein und eng umrissen:
   [Task erstellen](task-erstellen.md) (`mnemo task`). Beide fragen dich
   nach Titel, Beschreibung und optionalen Hinweisen und starten danach
   selbstständig im Hintergrund.
3. **Die Sitzung schließen, wenn du willst.** Sobald `mnemo`
   dir eine Auftrags-ID gezeigt hat, kannst du Termius/SSH schließen —
   der Auftrag läuft unabhängig davon weiter.
4. **Später nachsehen, wie weit der Auftrag ist.**
   [Status überwachen](status-ueberwachen.md) (`mnemo status <id>` oder
   `mnemo queue`).
5. **Bei Unklarheiten ins Detail schauen.**
   [Logs lesen](logs-lesen.md) (`mnemo logs <id>`) zeigt genau, was der
   Auftrag gerade tut oder getan hat.
6. **Am Ende das Ergebnis lesen.**
   [Reports lesen](reports-lesen.md) (`mnemo report <id>`) zeigt die
   Zusammenfassung, sobald der Auftrag fertig ist.

**Eine Frage an die Wissensbasis, statt eine Aufgabe in Auftrag zu
geben.** Seit Sprint 011 kennt `mnemo` auch Befehle, die nichts an der
Mnemosyneum selbst verändern, sondern nur aus der Wissensbasis
antworten: [`mnemo ask "..."`](frage-stellen.md) für eine formulierte
Antwort mit Quellenangabe, [`mnemo search "..."`](wissen-durchsuchen.md)
für die rohen Fundstellen, und [`mnemo chat`](chat-fuehren.md) für ein
längeres Gespräch. Diese laufen technisch genauso wie `sprint`/`task`
(gleiches Auftragssystem, gleiche `status`/`logs`/`report`-Befehle) —
`chat` ist die einzige Ausnahme, die im Vordergrund bleibt, weil ein
Gespräch eine laufende Eingabe braucht (siehe
[Chat führen](chat-fuehren.md)). Für eine gesprochene Frage (als
Audiodatei) gibt es außerdem
[`mnemo voice <datei.wav>`](sprachdialog.md).

**Den Systemzustand prüfen.** Neben `mnemo status` und `mnemo doctor`
gibt es seit Sprint 013 `mnemo interfaces` — eine Übersicht, ob Open
WebUI, die Ask-API, der Sprachdienst und die Home-Assistant-Anbindung
gerade erreichbar sind. `mnemo update` holt neue Programmänderungen
(`git pull`) und startet die dafür nötigen Hintergrunddienste neu —
bricht aber ab, statt etwas zu überschreiben, wenn noch eigene,
nicht gesicherte Änderungen vorhanden sind. `mnemo bausteine` zeigt und
ändert die installierten Bausteine.

---

## Erfolgskontrolle

Du kannst, ohne nachzuschlagen, sagen: "Für eine neue, größere Aufgabe
nehme ich `mnemo sprint`, für eine kleine `mnemo task`, und danach prüfe
ich mit `mnemo status <id>` und `mnemo report <id>`, was passiert ist."

---

## Typische Fehler

- **Nach dem Start sofort wieder nachsehen wollen und nichts finden:**
  Ein Auftrag braucht Zeit — `mnemo status <id>` zeigt "RUNNING", solange
  er noch arbeitet; das ist normal, kein Fehler.
- **Die Auftrags-ID nicht aufgeschrieben:** `mnemo queue` zeigt alle
  bisherigen Aufträge samt ID erneut an, falls du sie verloren hast.

---

## Rückgängig machen

Entfällt für diesen Überblicksartikel selbst — die einzelnen verlinkten
Artikel beschreiben jeweils, was rückgängig gemacht werden kann.

---

## Weiterführende Artikel

- [Das Mnemosyneum Command Center](../01-systemueberblick/mnemo-command-center.md)
- [Sprint erstellen](sprint-erstellen.md)
- [Task erstellen](task-erstellen.md)
- [Status überwachen](status-ueberwachen.md)
- [Logs lesen](logs-lesen.md)
- [Reports lesen](reports-lesen.md)
- [Eine Frage an die Wissensbasis stellen](frage-stellen.md)
- [Wissen durchsuchen](wissen-durchsuchen.md)
- [Chat führen](chat-fuehren.md)
- [Sprachdialog mit der Wissensbasis](sprachdialog.md)
