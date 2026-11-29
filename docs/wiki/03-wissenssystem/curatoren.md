# Curatoren

Wer im Hintergrund aus einem Dokument tatsächlich Wissen macht.

---

## Ziel

Nach diesem Artikel verstehst du, was ein "Curator" ist, was die
"Pipeline" damit zu tun hat, und welche Arten von Dokumenten aktuell
tatsächlich verarbeitet werden können.

---

## Voraussetzungen

[Wissensquellen hinzufügen](wissensquellen-hinzufuegen.md) gelesen zu
haben hilft beim Verständnis, ist aber nicht zwingend.

---

## Schritt-für-Schritt-Anleitung

Kein technischer Ablauf zum Selbst-Ausführen — stattdessen die
Funktionsweise in einfachen Worten:

1. **Der Ablauf im Hintergrund heißt "Pipeline"** und läuft in n8n (siehe
   [n8n](../02-dienste/n8n.md)) automatisch, in mehreren Schritten:
   Er sieht nach, welche Wissensquellen es gibt, prüft, ob sich seit dem
   letzten Mal etwas geändert hat, sucht das passende Thema und den
   passenden Curator heraus, lässt den Text durch die KI aufbereiten,
   prüft das Ergebnis auf Vollständigkeit, speichert es dauerhaft als
   Wissensobjekt (siehe [Wissensobjekte](wissensobjekte.md)) und merkt sich
   den Erfolg.
2. **Ein "Curator" ist genau der eine Baustein in diesem Ablauf, der
   den eigentlichen Inhalt liest und mit der KI zusammenfasst** — Titel,
   Zusammenfassung, Stichworte, Wichtigkeit. Alles andere (welche Quelle
   dran ist, wohin das Ergebnis gespeichert wird, ob es schon einmal
   verarbeitet wurde) entscheidet der Ablauf selbst, nicht der Curator.
3. **Für jede Art von Dokument gibt es einen eigenen, austauschbaren
   Curator.** Einsatzbereit sind aktuell **drei**: der Curator für
   Markdown-Textdateien (`.md`), seit Sprint 039 der Curator für
   **Webseiten** (`source_type: "website"`) und seit Sprint 040 der Curator
   für **YouTube/Medien** (`source_type: "youtube"`). Für PDF, RSS, Podcasts,
   Office-Dokumente, Bilder (OCR) und sonstiges Audio/Video sind Platzhalter
   vorbereitet — sie werden erkannt, aber noch nicht verarbeitet.
4. **Nachsehen, welche Curatoren es gibt und welche aktiv sind:** die
   Dateien unter `knowledge/curators/` — jede Datei hat ein Feld
   `active`: `true` bedeutet einsatzbereit, `false` bedeutet vorbereitet,
   aber noch nicht umgesetzt.

---

## Webseiten-Curator (seit Sprint 039)

Eine Wissensquelle mit `source_type: "website"` und einer `http(s)://`-Adresse
als `uri` wird jetzt echt verarbeitet:

1. Der **Pipeline Controller** behandelt entfernte Quellen (Webseite/YouTube)
   neutral — es gibt keine lokale Datei, also reicht er die URL als
   `resolved_path` an den Curator durch. Change-Detection per Datei-Prüfsumme
   entfällt; eine entfernte Quelle wird **einmal** verarbeitet und danach nicht
   automatisch erneut geladen (schont Netz und, bei YouTube, Whisper). Erneut
   kuratieren = in der Quelldatei `last_known_checksum` leeren.
2. Der **Website-Curator** (`workflows/Knowledge-Curator-Website-V1.json`) lädt
   die Seite, löst den **Haupttext** heraus (Navigation, Skripte, Kopf-/Fußzeilen
   werden entfernt, `<article>`/`<main>` bevorzugt), **filtert PR/Pressemitteilungen
   aus** (gleiche Logik wie der Recherche-Crawler, `ist_pr_oder_presse`) und lässt
   den Text wie beim Markdown-Curator von der KI (qwen3:8b) zu Titel,
   Zusammenfassung, Stichworten und Wichtigkeit aufbereiten.
3. **Fremddaten:** Der geladene Seiteninhalt ist Drittinhalt — er wird nur im
   Arbeitsspeicher verarbeitet, nichts Rohes landet in Git, Logs oder Paket; nur
   das kuratierte Wissensobjekt bleibt dauerhaft. Statt des fehlenden
   Datei-Checksums speichert der Curator einen **Inhalts-Prüfsummenwert**
   (`content_checksum`).

Der Website-Curator läuft vollständig **im n8n-Container** (nur `HTTP` nötig),
daher ohne zusätzliche Host-Dienste.

## YouTube-/Medien-Curator (seit Sprint 040)

Eine Wissensquelle mit `source_type: "youtube"` und einer Video-Adresse als
`uri` wird jetzt echt verarbeitet — aus dem gesprochenen Wort wird Wissen:

1. Der **Pipeline Controller** reicht die URL wie bei Webseiten neutral als
   `resolved_path` durch (einmalige Verarbeitung, schont Whisper; erneut
   kuratieren = `last_known_checksum` leeren).
2. Der **YouTube-Curator** (`workflows/Knowledge-Curator-YouTube-V1.json`) holt
   das Transkript vom **Host-Transkript-Dienst** und lässt es — wie die anderen
   Curatoren — von der KI (qwen3:8b) zu Titel, Zusammenfassung, Stichworten und
   Wichtigkeit aufbereiten.
3. **Host-Transkript-Dienst** (`services/ki/transkript/transkript_dienst.py`,
   Dienst `mnemo-transkript.service`, Port **5072**): lädt mit `yt-dlp` nur die
   Audiospur und transkribiert sie lokal mit **Whisper** (`faster-whisper`,
   Modell „small"). Diese Werkzeuge laufen **nicht** im n8n-Container, darum ein
   eigener Host-Dienst; n8n erreicht ihn über `host.docker.internal:5072`
   (`extra_hosts` in `compose/ki/ollama.yml`; der Pipeline-Lauf setzt denselben
   Host zusätzlich per `--add-host`, weil er in einem Einmal-Container läuft).
4. **Fremddaten-Kapselung (zentral hier):** YouTube-Audio ist Drittinhalt. Der
   Dienst läuft unter **eigenem, unprivilegiertem Benutzer** (`mnemo-transkript`)
   in einer **gehärteten** systemd-Unit (`NoNewPrivileges`, `ProtectSystem`,
   `PrivateTmp`, …). Das Roh-Audio wird **sofort nach dem Transkribieren
   gelöscht**; nichts Rohes landet in Git, Logs oder Paket — nur das kuratierte
   Wissensobjekt bleibt.

**Grenzen (ehrlich):** YouTube drosselt wiederholte Abrufe desselben Videos
(dann scheitert nur diese eine Quelle, nicht der Lauf). Sehr lange Videos kosten
entsprechend Transkriptionszeit (CPU). Untertitel werden nicht als Abkürzung
genutzt — es wird immer sauber transkribiert.

---

## Erfolgskontrolle

Du kannst erklären, warum eine neu hinzugefügte PDF-Datei aktuell noch
nicht automatisch verarbeitet werden kann, eine neu hinzugefügte
Markdown-Datei aber schon.

---

## Typische Fehler

- **Erwartung, dass jede Art von Dokument schon funktioniert:** Aktiv sind
  aktuell `source_type: "markdown"`, `"website"` und `"youtube"` (siehe
  Schritt 3/4). Eine Wissensquelle mit einem anderen `source_type`
  schlägt bei der Verarbeitung mit einer klaren Fehlermeldung fehl
  ("no active curator registered for source_type ...") — das ist kein
  Fehler, sondern der erwartete, dokumentierte Stand.
- **Ein Curator "verbessert" Titel/Zusammenfassung nicht so, wie
  erwartet:** Die KI erzeugt diese Felder automatisch; bei
  unbefriedigenden Ergebnissen hilft aktuell nur eine erneute
  Verarbeitung (z. B. nach einer inhaltlichen Änderung der Quelle), keine
  manuelle Korrektur einzelner Felder.

---

## Rückgängig machen

Entfällt hier direkt — ein Curator selbst speichert nichts, das
rückgängig zu machende Ergebnis ist immer ein Wissensobjekt (siehe
[Wissensobjekte](wissensobjekte.md), Abschnitt "Rückgängig machen").

---

## Weiterführende Artikel

- [Wissensquellen hinzufügen](wissensquellen-hinzufuegen.md)
- [Wissensobjekte](wissensobjekte.md) — das Ergebnis der Curator-Arbeit
- [n8n](../02-dienste/n8n.md) — wo die Pipeline tatsächlich läuft
- [Glossar](../05-referenz/glossar.md) — Begriffe "Curator", "Pipeline"
