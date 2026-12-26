# Nachtschicht: Ruhezeiten des Servers nutzen

Nachts, wenn niemand den Server braucht, erledigt er liegengebliebene
Arbeit: Wissen aufwerten, eine Qualitätsprüfung der Suche, einen
Wochenbericht und eigene Aufnahmen transkribieren. Sobald jemand den Server nutzt, hört er auf.

---

## Ziel

Du kannst die Nachtschicht ein- und ausschalten, ihr Zeitfenster und ihre
Aufgaben einstellen, sie einmal von Hand starten und sehen, was sie in den
letzten Nächten getan hat.

---

## Voraussetzungen

- Zugriff auf das Dashboard bzw. die Mnemosyneum-App (WLAN oder VPN)
- der API-Schlüssel der Job API (wie bei den Seiten „Jobs“ und „Wissen“)

---

## Schritt-für-Schritt-Anleitung

1. Dashboard öffnen, Kachel **Nachtschicht** antippen (Adresse
   `/nachtschicht`). Beim ersten Mal den API-Schlüssel eingeben.
2. Oben steht der **Status**:
   - **läuft** – eine Aufgabe arbeitet gerade (welche, steht daneben)
   - **pausiert** – jemand nutzt den Server (Grund steht daneben, z. B.
     „Agent-Auftrag läuft“ oder „Chat aktiv“); es geht beim nächsten
     Versuch (alle 10 Minuten) weiter. Fragst du per **Sprache oder am
     Terminal**, gibt die Nachtschicht die GPU sofort frei (am Ende des
     laufenden, kurzen Abschnitts) – deine erste Frage wartet nicht auf einen
     ganzen Durchlauf.
   - **wartet** – außerhalb des Zeitfensters
   - **fertig** – alle Aufgaben dieser Nacht erledigt
3. **Zeitfenster** einstellen (Standard 01:00–06:00) und die
   **Pausenbedingungen** (CPU-Last, Minuten ohne Chat-Aktivität).
4. Je **Aufgabe**: an/aus, Wochentage, Zeitbudget pro Nacht und eigene
   Einstellungen. Die Reihenfolge in der Liste ist die Reihenfolge der
   Abarbeitung. **Speichern** nicht vergessen.
5. **Jetzt einmal starten** führt eine (oder alle) Aufgaben sofort aus –
   unabhängig vom Zeitfenster. **Stopp** beendet die laufende Aufgabe beim
   nächsten Prüfpunkt sauber.

Die Aufgaben im Überblick:

| Aufgabe | Was sie tut |
|---|---|
| Doku lernen | nimmt neue und geänderte Wiki-Seiten in die Wissensbasis auf, damit der Chat sie kennt |
| Wissen aufwerten | teilt sehr lange Chats/Quellen in Abschnitte und legt je Abschnitt eine Zusammenfassung als zusätzlichen Suchtreffer an; Privates bleibt privat |
| Wochenbericht | sonntags: Neues im Wissen, Gesundheitstrends (falls vorhanden), Systemzustand – als Mitteilung aufs Handy und als Datei (privat, nicht im Wiki) |
| RAG-Prüfung | stellt einen festen Fragenkatalog an die Suche und verfolgt die Trefferquote über die Zeit |
| Transkriptions-Eingang | eigene Aufnahmen aus dem Ordner `Archive/documents/Transkription-Eingang` werden transkribiert und als (private) Wissensquelle angelegt; das Original wandert nach `erledigt/` |
| Wissenskarte | baut die Daten für die [Wissenskarte](../03-wissenssystem/wissenskarte.md) neu auf |


---

## Erfolgskontrolle

- Im Dashboard zeigt der Bereich **Laufzeit** einen Chip „Nachtschicht“
  mit dem aktuellen Status.
- Auf der Seite stehen je Aufgabe die letzten Läufe mit Ergebnis (ok,
  abgebrochen, Fehler), Dauer und kurzer Meldung.
- Terminal: `sudo scripts/nachtschicht/nachtschicht.py status`

---

## Typische Fehler

- **Die Suche ist geladen.** Das Suchmodell `bge-m3` kann bis zu
  24 Stunden im Arbeitsspeicher bleiben. Meldet Ollama dafür null Byte
  Grafikspeicher, darf die Nachtschicht weiterarbeiten. Bei einem
  aktiven Chat oder einem laufenden Auftrag pausiert sie weiterhin
  gemäß deinen Einstellungen.
- **Es passiert nie etwas.** Häufig läuft ein Agent-Auftrag oder ein
  Chat war gerade aktiv – das ist Absicht. Grund steht im Status.
- **Transkriptions-Eingang „übersprungen“.** Der Eingangsordner ist nicht
  bekannt: in den Einstellungen der Aufgabe einen Ordner eintragen.
- **Wissen aufwerten braucht mehrere Nächte.** Normal bei sehr großen
  Quellen; der Fortschritt bleibt erhalten.

---

## Rückgängig machen

- Nachtschicht ganz ausschalten: Schalter **aktiv** auf der Seite, oder
  `sudo systemctl disable --now mnemosyneum-nachtschicht.timer`.
- Einzelne Aufgaben: auf der Seite ausschalten.

---

## Weiterführende Artikel

- [Backups](backups.md)
- Architekturentscheidung: ADR-0107 in `docs/DECISIONS.md`

