# Wissensobjekte

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/03-wissenssystem/wissensobjekte.md)

Das fertige, dauerhaft gespeicherte Ergebnis der Wissensverarbeitung.

---

## Ziel

Nach diesem Artikel weißt du, wo ein verarbeitetes Dokument landet, wie
du es findest, und was passiert, wenn dieselbe Quelle später erneut
verarbeitet wird.

---

## Voraussetzungen

[Curatoren](curatoren.md) gelesen zu haben hilft beim Verständnis.

---

## Schritt-für-Schritt-Anleitung

1. **Ein Wissensobjekt ist eine einzelne Datei** unter
   `knowledge/<sammlung>/<id>.json` — `<sammlung>` ist eine der neun
   festen Kategorien (siehe [Qdrant](../02-dienste/qdrant.md)), `<id>`
   ein aus dem Titel abgeleiteter Name.
2. **So findest du ein bestimmtes Wissensobjekt:** in der passenden
   Sammlung (z. B. `knowledge/it/` für technische Themen) nach dem
   Dateinamen suchen, der dem Titel des Ursprungsdokuments ähnelt.
3. **Ein Wissensobjekt enthält u. a.:** Titel, Zusammenfassung,
   Stichworte, das zugrunde liegende Thema, in welche kleinere Abschnitte
   ("Chunks") der Text zerlegt wurde, und woher es stammt (welche
   Wissensquelle, welcher Curator).
4. **Wird eine Quelle später erneut verarbeitet** (z. B. weil sich das
   Ursprungsdokument geändert hat), entsteht ein **neues** Wissensobjekt,
   nicht eine Überschreibung des alten: das alte bekommt den Status
   `superseded` ("abgelöst") und einen Verweis auf das neue — die
   Geschichte bleibt komplett nachvollziehbar erhalten, nichts wird
   stillschweigend gelöscht.

5. **Die Sammlung ergibt sich aus dem Thema:** Jedes Thema legt fest,
   in welche Sammlung seine Wissensobjekte kommen. Gesundheit liegt
   seit 2026-11-11 in `knowledge/health/`, fast alles andere (noch) in
   `knowledge/it/`. Wird ein Thema umgestellt, sortiert
   `sudo scripts/sammlung-sync.py` die vorhandenen Objekte samt
   Suchindex um.

### Private Wissensobjekte

- **Privat ist**, was das Schlagwort `privat` trägt oder zu einem
  privaten Thema gehört — derzeit „Gesundheit“ (inkl. Befunden und
  eigenen Chats).
- **Ausnahme:** das Schlagwort `oeffentlich` hält ein Wissensobjekt
  trotz privatem Thema öffentlich — z. B. bei einer allgemeinen
  Fachrecherche (`recherche:<stichwort>`). Neue Recherchen in ein privates
  Thema sind zunächst privat; soll eine öffentlich sein, beim Anlegen
  das Schlagwort `oeffentlich` mitgeben.
- **Wer sieht private Inhalte?** Nur du als Eigentümer: in Open WebUI
  mit deinem eigenen Konto, im Terminal mit `mnemo ask --privat` bzw.
  `mnemo search --privat`. Andere Open-WebUI-Konten, Home Assistant,
  Alexa, die Apple Watch und das Wiki sehen sie **nicht** — sie
  bekommen die Antwort so, als gäbe es diese Inhalte nicht.
- **Dein Konto freischalten:** In `config/mnemo/privacy.json` unter
  `openwebui_owner_emails` die E-Mail-Adresse deines Open-WebUI-Kontos
  eintragen (genau wie beim Anmelden, mehrere durch Komma getrennt).
  Danach `sudo python3 scripts/openwebui_seed_config.py` ausführen, das
  überträgt sie in den Wissensfilter. Die Datei bleibt nur auf deinem
  Server, sie kommt weder ins Git noch ins Installationspaket. Der
  Installer legt sie leer an: Dann sieht niemand Privates.
- **Fragen über dich selbst** („Habe ich …?“, „Was steht in meinem
  Befund?“) bevorzugen deine privaten Dokumente vor allgemeinen Artikeln
  zum selben Thema. Ärztliche Befunde (Schlagwort `befund`) stehen dabei
  ganz vorn.
- **Deine Messwerte** (Apple Health, Strava) stehen nicht in der
  Wissensbasis. Der Chat holt sie bei Gesundheitsfragen direkt von der
  Seite Gesundheit, ebenfalls nur für dein Konto, siehe
  [Gesundheit](../09-integrationen/gesundheit-strava-apple-health.md).
- **Prüfen:** `python3 scripts/privat-check.py` meldet `0 Fehler`, wenn
  alles richtig abgeschirmt ist, auch dass nichts Privates in Git steht.

---

## Erfolgskontrolle

Mit `mnemo doctor` prüfst du auch private Dateien. Der Abschnitt
„Wissenssystem“ zeigt die Gesamtzahl und bei Fehlern die betroffenen
Datentypen. Für eine Übersicht aller vier Typen im Projektordner genügt
`python3 -B scripts/validate-knowledge-object.py --all --summary`.

`checked` zählt geprüfte Dateien. `invalid` zählt unlesbare oder ungültige
Dateien, jede höchstens einmal. Die Übersicht enthält weder Dateinamen
noch Inhalte. Exitcode 0 bedeutet, dass die Prüfung bestanden ist,
1 meldet fehlerhafte Dateien und 2 eine unvollständige Prüfung.
Ohne `--summary` können private Angaben erscheinen. Die ausführliche
Ausgabe gehört nur ins lokale Terminal.

Die Prüfung ändert keine Dateien. Sichere die Originale vor einer
Korrektur. Beim Vergessen über die [Wissenskarte](wissenskarte.md)
bleibt die Quelle deaktiviert. Grund und Zeitpunkt stehen in
`last_error`, damit der nächste Import sie nicht wieder einliest.

Du kannst zu einem bekannten Dokument (z. B. der Projekt-Charta) das
zugehörige, aktuell gültige Wissensobjekt unter `knowledge/it/` finden
und darin Titel, Zusammenfassung und die Quelle wiedererkennen.

---

## Typische Fehler

- **Ein Wissensobjekt manuell bearbeiten und erwarten, dass die Änderung
  bestehen bleibt:** Beim nächsten Verarbeitungslauf der zugehörigen
  Quelle wird ein neues Wissensobjekt erzeugt, keine manuelle Änderung am
  bestehenden vorgenommen — von Hand editierte Inhalte werden nicht
  automatisch berücksichtigt.
- **Zwei Wissensobjekte mit sehr ähnlichem Namen verwechseln:** Der
  Dateiname (`<id>`) wird automatisch aus dem von der KI erzeugten Titel
  abgeleitet. In einem realen Fall ist dabei aus zwei unterschiedlichen
  Test-Dokumenten zufällig derselbe Dateiname entstanden, wodurch ein
  bestehendes Wissensobjekt versehentlich überschrieben wurde. Das System
  erkennt so einen Namenszusammenstoß aktuell **nicht automatisch** — bei
  wichtigen Wissensobjekten lohnt sich ein gelegentlicher Blick, ob der
  Inhalt noch zum erwarteten Dokument passt. Diese Lücke ist bekannt und
  in `docs/TODO.md` als offener Punkt vermerkt.
- **Ein Wissensobjekt "fehlt" in einer Chat-Antwort:** Ist es privat
  (siehe oben), taucht es nur in deinem eigenen Open-WebUI-Konto bzw.
  mit `--privat` auf. Sonst prüfen, ob der Index nach der Verarbeitung
  gelaufen ist (`mnemo rag index`).

---

## Rückgängig machen

Ein einzelnes Wissensobjekt entfernen: die entsprechende Datei unter
`knowledge/<sammlung>/<id>.json` löschen. **Achtung:** Verweist ein
anderes, neueres Wissensobjekt per `supersedes`/`superseded_by` darauf,
prüfe vorher, ob dieser Verweis dadurch ins Leere zeigt — im Zweifel
zuerst sichern (`git status`/`git diff` vor dem Löschen), da diese
Dateien Teil der Versionsgeschichte sind (siehe
[Backups](../04-betrieb/backups.md)). **Ausnahme:** Private und persönliche
Wissensobjekte (Gesundheit, Befunde, deine importierten Chats und
Claude-Sitzungen) liegen seit 1.12.2026 nicht mehr in Git (ADR-0140). Für
sie gibt es keine Versionsgeschichte, gelöscht ist gelöscht. Sichere sie
über einen Backup-Job.

---

## Weiterführende Artikel

- [Curatoren](curatoren.md) — wer das Wissensobjekt erzeugt
- [Qdrant](../02-dienste/qdrant.md) — wo es durchsuchbar gemacht wird
- [Backups](../04-betrieb/backups.md) — wie Wissensobjekte gesichert sind
- [Glossar](../05-referenz/glossar.md) — Begriffe "Wissensobjekt",
  "Sammlung", "Chunk"
