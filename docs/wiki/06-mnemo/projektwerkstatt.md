# Projektwerkstatt

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/06-mnemo/projektwerkstatt.md)

Einen Wunsch eingeben – Claude plant einmal, das lokale Coding-Modell baut die Lösung
Teil für Teil auf der eigenen Grafikkarte, bis alle Tests grün sind.

---

## Ziel

Nach diesem Artikel kannst du ein kleines Werkzeug oder eine Webseite in Auftrag geben,
den Fortschritt verfolgen, bei Bedarf einen Hinweis geben, das Ergebnis öffnen und später daran
weiterarbeiten.

---

## Voraussetzungen

- Du bist Verwalter (API-Schlüssel für die Seite).
- Der lokale Agent ist eingerichtet ([Lokaler Agent](lokaler-agent.md)), Claude Code ist auf
  dem Server angemeldet.
- Der Wunsch hat ein **prüfbares Ergebnis**: Rechner, Umwandler, Generatoren, kleine
  Webseiten. „Mach es schöner“ lässt sich nicht automatisch abnehmen.

---

## Schritt-für-Schritt-Anleitung

1. Kachel **„Projektwerkstatt“** öffnen (Gruppe KI & Wissen), Schlüssel eintragen.
2. **Name** (z. B. `base64-wandler`) und **Wunsch** eingeben: was hineingeht, was
   herauskommt, ein Beispiel. Dann **„Planen und bauen lassen“**.
3. Ablauf, den du in der Karte des Projekts siehst:
   - **Claude plant** (ein Aufruf): Vertrag, Abnahmetests mit einem echten Orakel,
     Teilaufträge.
   - **Abnahme prüfen:** automatisch, ohne Referenzlösung.
   - **Teil 1, 2, …:** der lokale Coder baut; rote Tests gehen automatisch an ihn zurück.
     Unabhängige Teile laufen gleichzeitig auf beiden Grafikkarten (GPU 0 nur, solange kein
     Chat-Modell geladen ist).
     Gibt es mehr unabhängige Teile als Grafikkarten, kommt zusätzlich die CPU dazu (nur
     bei genug freiem Arbeitsspeicher; langsamer).
   - **Optik:** Bei Webseiten prüft ein letzter Teil das Aussehen nach festen Regeln
     (dunkler Mnemosyneum-Stil, Karten, Akzentfarben, Handybreite).
   - **Steckt er fest**, schaut Claude kurz drüber und gibt einen Hinweis (höchstens drei Mal).
4. Ist das Review-Budget aufgebraucht, zeigt die Karte **„wartet auf Review“** mit den
   roten Fällen. Schreib einen kurzen Hinweis (was ist falsch, wo) und klicke
   **„Mit Hinweis weiter“**.
5. Wenn alles grün ist: **„Ergebnis öffnen“** bzw. **ZIP**.

### An einem Projekt weiterarbeiten

1. In der Karte des Projekts unter **„Weiterarbeiten: Was soll anders werden?“** in eigenen Worten
   schreiben, was sich ändern oder dazukommen soll. Ein Beispiel hilft.
2. **„Ändern lassen“** antippen. Claude ergänzt die Tests um deine Änderung, das lokale Modell baut
   nur die Teile um, die davon betroffen sind.
3. Bis alles grün ist, bleibt deine letzte fertige Fassung online: **„Letzte fertige Fassung öffnen“**.

**Gefällt dir die Änderung nicht?** Unter **„Frühere Fassungen“** bei einer Fassung **„Diese nehmen“**
antippen. Die anderen bleiben erhalten, du kannst also jederzeit wieder wechseln. Die letzten zehn
fertigen Fassungen werden aufgehoben.

**Anhalten und weiterbauen:** **„Anhalten“** stoppt einen laufenden Bau, **„Weiterbauen“** setzt ihn
fort. Fertige Teile bleiben. Das hilft auch nach einem Neustart des Servers („unterbrochen“).

**„so nicht möglich“:** Claude erklärt in der Karte, warum die Werkstatt den Wunsch nicht bauen kann
und was stattdessen ginge. Ändere den Text und tippe auf **„Neu planen“** oder **„Ändern lassen“**.

**Mitteilungen:** Du bekommst eine Push-Mitteilung aufs Handy (und die Uhr), wenn ein
Projekt fertig ist, wenn es auf deinen Hinweis wartet und wenn Planung, Abnahme oder der
Lauf scheitern. Ein Tipp darauf öffnet die Werkstatt.

---

## Erfolgskontrolle

Die Karte zeigt „fertig“ und „Abnahme: N grün, 0 rot“; der Link „Ergebnis öffnen“
lädt die Seite.

---

## Typische Fehler

- **„Die Werkstatt arbeitet gerade an …“:** Es läuft immer nur ein Projekt (die
  Grafikkarte ist geteilt). Warten, bis es fertig ist.
- **„Änderung nicht geplant“:** Es wurde nichts verändert. Dein Text steht noch im Feld, beschreibe die
  Änderung genauer und versuche es noch einmal.
- **„Claude ist auf dem Server abgemeldet“:** Am Server im Terminal `claude auth login` ausführen, dann
  noch einmal starten.
- **„Abnahme nicht in Ordnung“ / „Planung gescheitert“:** Claude konnte keine prüfbare
  Abnahme schreiben (auch nicht nach einer Reparatur). Wunsch genauer fassen: Beispiel
  mit Ein- und Ausgabe angeben.
- **Chat kurz langsamer:** Läuft ein Teil auf GPU 0 und du chattest, wartet der Chat bis
  zum Ende des aktuellen Coder-Schritts (bis etwa eine Minute).
- **Dauer:** typisch 30–90 Minuten; jeder Coder-Lauf kann bis zu 20 Minuten brauchen.

---

## Rückgängig machen

Eine Änderung: unter „Frühere Fassungen“ die gewünschte nehmen (siehe oben).

Ein Projekt verändert nichts am System. Ergebnisse liegen unter
`/srv/mnemo-ki/veroeffentlicht/<name>/`, der Arbeitsstand unter
`/srv/mnemo-ki/ausgabe/<name>/`, Protokolle unter `generated/werkstatt/<name>/` –
zum Entfernen diese Ordner und `scripts/agents/abnahme/<name>/` löschen.

---

## Weiterführende Artikel

- [Lokaler Agent](lokaler-agent.md) — die Sandbox, in der der Coder arbeitet
- [CSR-Editor](../02-dienste/csr-editor.md) — ein Ergebnis dieses Ablaufs
- Technisch: `scripts/agents/werkstatt.py`, ADR-0175 und ADR-0230
