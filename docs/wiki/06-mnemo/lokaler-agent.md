# Lokaler Agent

Ein Coding-Agent, der ganz auf dem Mnemosyneum läuft: das Modell
`qwen3-coder:30b` auf der eigenen Grafikkarte, ohne Kosten und ohne Cloud.
Er bekommt einen Auftrag, liest und ändert Dateien, führt Tests aus und
liefert das Ergebnis als Patch zur Prüfung (ADR-0141).

---

## Ziel

Nach diesem Artikel kannst du dem lokalen Agenten einen Auftrag geben, sein
Ergebnis prüfen und übernehmen, und du weißt, was er darf und was nicht.

---

## Voraussetzungen

- Eine NVIDIA-Grafikkarte mit genug Speicher für `qwen3-coder:30b`
  (etwa 18 GB) und das Modell in Ollama.
- Der Installer hat den Benutzer `mnemo-ki` und den Ordner `/srv/mnemo-ki`
  angelegt.
- Zugang zum Server per SSH als root.

---

## Schritt-für-Schritt-Anleitung

1. **Abschottung prüfen** (einmalig und nach Updates):
   `scripts/agents/lokal.sh --check` muss `0 Fehler` melden.
2. **Auftrag schreiben:** eine kurze Textdatei, was zu tun ist, woran er
   sich halten soll und wie er sein Ergebnis prüft. Je genauer, desto
   besser.
3. **Auftrag geben:** `MNEMO_AGENT=lokal mnemo task "<Auftrag>"` (läuft im
   Hintergrund, Status mit `mnemo status`) oder direkt
   `scripts/agents/lokal.sh auftrag.md supervised`.
4. **Ergebnis prüfen:** Der Agent schreibt einen Patch nach
   `generated/agent/lokal-<zeit>.patch` und ein Protokoll jedes Schritts
   nach `generated/agent/lokal-<zeit>.log`. Den Patch lesen.
5. **Übernehmen** (nur wenn er gut ist):
   `git apply --3way generated/agent/lokal-<zeit>.patch`, prüfen, committen.

---

## Was er darf und was nicht

- **Er arbeitet in einer frischen Kopie** des zuletzt committeten Stands,
  ohne Git-Historie und ohne nicht versionierte Dateien. Private Inhalte
  (Gesundheit, eigene Chats, Zugangsdaten) sind darin nicht enthalten.
- **Er läuft als Benutzer `mnemo-ki`** in einer gehärteten Unit: kein
  Netzwerk, Systemdateien nur lesend, das echte Repo, alle Datenplatten,
  `/home`, `/root` und Docker unsichtbar.
- **Das Modell erreicht er nur über ein Tor**, das ausschließlich
  Chat-Anfragen an Ollama durchlässt. Sonst könnte er über `localhost` z. B.
  die Suchdatenbank mit privaten Inhalten abfragen.
- **Er ändert nie das echte Repo.** Übernehmen entscheidest du.
- **Stufen** (Umgebungsvariable `MNEMO_AGENT_STUFE`):
  - `sandbox` (Standard): gar kein Netzwerk.
  - `netz`: zusätzlich das Heimnetz, aber nicht dieser Server selbst
    (Home Assistant, APIs), nicht localhost und nicht das Internet. Dazu
    das Werkzeug `scan_netz` (Geräte mit offenen Ports finden, z. B.
    ESPHome auf Port 6053). Aufruf:
    `MNEMO_AGENT_STUFE=netz MNEMO_AGENT=lokal mnemo task "…"`.
  - **Flashen** kann der Agent nicht (die Seite „ESP flashen“ wurde
    entfernt, ADR-0169).
- **Grenzen des Modells:** Im Test hat der Agent ein Gerät korrekt
  gefunden, sich dann wiederholt und am Ende falsch zusammengefasst.
  Wiederholungen bremst das Programm jetzt, das Protokoll bleibt die
  verlässliche Quelle.

---

## Eigenes Projekt mit Abnahme (Webseiten, Werkzeuge)

Für ein eigenständiges Projekt statt einer Änderung am Repo (z. B. den
[CSR-Editor](../02-dienste/csr-editor.md)):

1. **Abnahme schreiben** (das macht der Auftraggeber, nicht der Agent):
   `scripts/agents/abnahme/<projekt>/abnahme.test.mjs` (node:test, echte Prüfungen,
   gern mit zufälligen Testdaten) und `VERTRAG.md` (Exporte, Datenformen, Fallen).
   Browser-Tests gehen mit `playwright-core` unter `/opt/mnemosyneum-node`.
2. **Hilfen bereitlegen:** Bibliotheken kann der Agent nicht laden (kein Netz).
   Fertige Bündel und **lauffähige Beispiele** gehören nach
   `/srv/mnemo-ki/ausgabe/<projekt>/vendor/` – sie entscheiden, ob er rät oder trifft.
3. **In Teilaufträgen starten**, je Teil eine eigene Datei:
   `MNEMO_AGENT_PROJEKT=<projekt> MNEMO_AGENT_ABNAHME_MUSTER="<Teil>" scripts/agents/lokal.sh auftrag.md supervised`
   Schon grüne Abnahmefälle werden automatisch mitgeprüft.
4. **Ergebnis:** Nur wenn die ganze Abnahme grün ist, kopiert `lokal.sh` den Stand
   (ohne `.git`, ohne Verknüpfungen, mit ZIP) nach
   `/srv/mnemo-ki/veroeffentlicht/<projekt>/`.

Weitere Schalter: `MNEMO_AGENT_SCHRITTE` (Schrittlimit), `MNEMO_AGENT_MODELL`,
`MNEMO_AGENT_KONTEXT` (Kontextgröße). Das Modell läuft auf der zweiten GPU.

---

## Erfolgskontrolle

`scripts/agents/lokal.sh --check` meldet `0 Fehler`, und ein kleiner Auftrag
endet mit „Änderungen zur Prüfung: …patch“.

---

## Typische Fehler

- **„Benutzer mnemo-ki fehlt“:** Installer ausführen (Phase KI).
- **Er findet sich nicht zurecht oder dreht sich im Kreis:** Nach 40
  Schritten bricht er ab. Auftrag kleiner und genauer formulieren.
- **Er gibt feste Beispielwerte zurück oder meldet „alle Tests grün“, obwohl sie
  rot sind:** passiert bei zu großen Aufträgen. Kleiner schneiden, Abnahme mit
  zufälligen Testdaten; `finish` und `lokal.sh` prüfen selbst.
- **Er schreibt fertige Dateien neu und macht Grünes kaputt:** eine Datei je
  Teilfunktion; das Umschreiben ganzer Dateien wird einmal abgelehnt.
- **Das Ergebnis ist umständlich:** Ein lokales 30B-Modell macht mehr Fehler
  als ein großes Cloud-Modell. Patches immer lesen, nicht blind übernehmen.

---

## Rückgängig machen

Nicht übernommene Patches einfach löschen. Ein übernommener Patch ist ein
normaler Commit und lässt sich mit `git revert` zurücknehmen. Alte
Arbeitskopien liegen unter `/srv/mnemo-ki/arbeit-*` und können gelöscht
werden.

---

## Weiterführende Artikel

- [Task erstellen](task-erstellen.md)
- [Arbeiten mit mnemo](arbeiten-mit-mnemo.md)
- [Ollama](../02-dienste/ollama.md)
