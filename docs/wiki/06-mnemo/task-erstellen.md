# Task erstellen

Wie du eine kleine, eng umrissene Änderung per `mnemo task` in Auftrag
gibst.

---

## Ziel

Nach diesem Artikel kannst du eine Task starten und weißt, wann eine
Task die richtige Wahl ist statt eines Sprints.

---

## Voraussetzungen

Zugang zum Server.

---

## Schritt-für-Schritt-Anleitung

1. Tippe:
   ```
   mnemo task
   ```
2. Gib einen Titel ein, z. B. "Tippfehler in der FAQ korrigieren".
3. Beschreibe die Aufgabe — auch hier sind mehrere Zeilen erlaubt,
   abgeschlossen mit einer Zeile, die nur `.` enthält.
4. Optional: Hinweise, ebenfalls mit `.` abschließen.
5. `mnemo` prüft den Systemzustand, startet den Auftrag im Hintergrund
   und zeigt dir sofort die Auftrags-ID sowie die Orte für Log und
   Bericht.

**Wann Task statt Sprint?** Nimm `mnemo task`, wenn die Änderung auf
einen Blick klein und klar begrenzt ist — ein Tippfehler, eine einzelne
Funktion, eine kleine Ergänzung. Nimm
[Sprint erstellen](sprint-erstellen.md), wenn die Arbeit mehrere
Bereiche betrifft oder du erwartest, dass am Ende eine eigene
Architektur-Entscheidung (ADR) und mehrere Commits stehen. Beide
Befehle funktionieren technisch identisch — es ist eine Einschätzung
deinerseits, keine feste Regel, die `mnemo` selbst prüft.

---

## Erfolgskontrolle

Direkt nach dem Start siehst du eine Auftrags-ID (z. B.
`task-20260716-143512-...`). Der weitere Fortschritt lässt sich mit
`mnemo status <diese-id>` jederzeit erneut abrufen (siehe
[Status überwachen](status-ueberwachen.md)).

---

## Typische Fehler

- **Eine eigentlich große Änderung als Task beschrieben:** kein
  technischer Fehler, aber du bekommst am Ende möglicherweise weniger
  ausführliche Dokumentation/Entscheidungsaufzeichnung, als für den
  tatsächlichen Umfang sinnvoll gewesen wäre — im Zweifel lieber
  [Sprint erstellen](sprint-erstellen.md) verwenden.
- **Die Beschreibung endet nicht:** eine eigene Zeile mit nur einem
  Punkt (`.`), Enter danach.

---

## Rückgängig machen

Eine laufende Task lässt sich abbrechen, siehe
[Status überwachen](status-ueberwachen.md), Abschnitt `mnemo cancel`.
Bereits vorgenommene Änderungen: siehe
[Wiederherstellung](../04-betrieb/wiederherstellung.md).

---

## Weiterführende Artikel

- [Sprint erstellen](sprint-erstellen.md)
- [Lokaler Agent](lokaler-agent.md) — Aufträge kostenlos und abgeschottet lokal erledigen lassen
- [Status überwachen](status-ueberwachen.md)
- [Logs lesen](logs-lesen.md)
- [Reports lesen](reports-lesen.md)
