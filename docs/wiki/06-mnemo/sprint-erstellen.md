# Sprint erstellen

Wie du eine größere, mehrteilige Arbeit per `mnemo sprint` in Auftrag
gibst.

---

## Ziel

Nach diesem Artikel kannst du einen Sprint starten und weißt, was danach
passiert.

---

## Voraussetzungen

Zugang zum Server. Ein "Sprint" ist für größere Vorhaben gedacht — für
eine kleine, eng umrissene Änderung ist
[Task erstellen](task-erstellen.md) meist die bessere Wahl (der
Unterschied ist unten kurz erklärt).

---

## Schritt-für-Schritt-Anleitung

1. Tippe:
   ```
   mnemo sprint
   ```
2. Gib einen Titel ein, z. B. "Neue Wissensquelle für die
   Kaffeemaschinen-Anleitung einrichten".
3. Beschreibe, was getan werden soll — auch mehrere Zeilen sind erlaubt.
   Schließe die Beschreibung mit einer eigenen Zeile ab, die nur einen
   Punkt (`.`) enthält.
4. Optional: Hinweise ergänzen (z. B. "nicht an bestehenden Dateien
   rütteln"), ebenfalls mit `.` abschließen — oder direkt `.` eingeben,
   wenn du keine Hinweise hast.
5. `mnemo` prüft kurz den Systemzustand. Meldet es Probleme, wirst du
   gefragt, ob trotzdem fortgefahren werden soll.
6. Du bekommst sofort eine Auftrags-ID, den Ort der Log-Datei und des
   späteren Berichts angezeigt — und den Hinweis, dass du die Sitzung
   jetzt schließen kannst.

**Was ein "Sprint" von einer "Task" unterscheidet:** Beide funktionieren
technisch identisch — der Unterschied liegt im Umfang. Ein Sprint ist
für Arbeit gedacht, die mehrere Dateien oder Bereiche betrifft und
üblicherweise eine eigene Entscheidung (ADR) und mehrere Commits nach
sich zieht. Für eine einzelne, kleine Änderung ist
[Task erstellen](task-erstellen.md) treffender — technisch würde aber
auch ein Sprint funktionieren, es ist eine Frage der Erwartung, nicht
der Funktion.

---

## Erfolgskontrolle

Direkt nach dem Start siehst du eine Auftrags-ID (z. B.
`sprint-20260716-143512-...`). Mit `mnemo status <diese-id>` (siehe
[Status überwachen](status-ueberwachen.md)) lässt sich der Fortschritt
jederzeit erneut abrufen.

---

## Typische Fehler

- **Die Beschreibung endet nicht, weil `.` nicht als eigene Zeile
  eingegeben wurde:** eine Zeile, die NUR aus einem Punkt besteht,
  Enter danach.
- **`mnemo doctor` meldet ein Problem und du bist unsicher, ob du
  trotzdem starten sollst:** im Zweifel lieber erst das gemeldete
  Problem klären (z. B. ein nicht laufendes Programm neu starten, siehe
  [Docker](../01-systemueberblick/docker.md)), dann erneut versuchen.

---

## Rückgängig machen

Ein bereits gestarteter, noch laufender Sprint lässt sich abbrechen
(siehe [Status überwachen](status-ueberwachen.md), Abschnitt zu
`mnemo cancel`). Bereits vorgenommene Änderungen macht das nicht
automatisch rückgängig — dafür gilt dieselbe Wiederherstellung wie bei
jeder anderen Änderung, siehe
[Wiederherstellung](../04-betrieb/wiederherstellung.md).

---

## Weiterführende Artikel

- [Task erstellen](task-erstellen.md)
- [Status überwachen](status-ueberwachen.md)
- [Logs lesen](logs-lesen.md)
- [Reports lesen](reports-lesen.md)
