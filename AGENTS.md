# AGENTS.md

# Mnemosyneum

Dieses Repository enthält das Projekt **Mnemosyneum**.

Mnemosyneum ist eine dokumentations- und git-zentrierte Plattform für:

- KI
- Smart Home
- Medien
- Infrastruktur
- Wissensmanagement

Das Projekt ist langfristig angelegt und soll reproduzierbar, nachvollziehbar und einfach wartbar bleiben.

---

# Projektprinzipien

Bei jeder Änderung gelten folgende Grundsätze:

- So einfach wie möglich.
- So komplex wie nötig.
- Dokumentation ist Teil der Implementierung.
- Git ist die zentrale Quelle der Wahrheit.
- Bestehende Strukturen werden erweitert, nicht unnötig ersetzt.
- Neue Abhängigkeiten werden nur eingeführt, wenn sie einen klaren Mehrwert bieten.

---

# Arbeitsweise

Vor jeder Änderung wird folgender Ablauf eingehalten:

1. **Geteilten Kontext lesen (Pflicht, Schritt 1).** `developer-kit/CONTEXT.md`
   (und `SESSION.md`) lesen: Woran arbeitet der/die andere Agent(in) gerade?
   Nichts doppelt oder gegenläufig anfangen; bei Überschneidung abstimmen,
   bevor du beginnst.
2. Analysieren
3. Entscheidung abstimmen
4. Implementieren
5. Verifizieren
6. Dokumentieren
7. Known Good State (KGS) abschließen
8. Commit erstellen

Keine Schritte werden übersprungen.

---

# Git

Git ist Bestandteil der Projektarchitektur.

Regeln:

- Ein Commit entspricht genau einem abgeschlossenen Known Good State (KGS).
- Keine halbfertigen Commits.
- Vor jedem Commit werden die Änderungen geprüft.
- Keine größeren Refactorings innerhalb eines laufenden KGS.

---

# Dokumentation

Es gibt zwei Dokumentationsebenen.

## docs/

Allgemeine Projektdokumentation.

Beschreibt Architektur, Entscheidungen und Vorgehensweisen.

## inventory/

Dokumentation des Referenzsystems.

Beschreibt ausschließlich den Entwicklungsserver.

Die Referenzhardware dient als Beispiel und ist keine Voraussetzung für den Betrieb von Mnemosyneum.

---

# Architektur

Bevorzugt werden:

- Docker Compose
- Relative Pfade
- Klare Verzeichnisstrukturen
- Trennung von compose/ und services/
- Kleine nachvollziehbare Änderungen

Vor größeren Änderungen wird zuerst erklärt:

- Was wird geändert?
- Warum?
- Welche Auswirkungen sind zu erwarten?

Erst danach erfolgt die Umsetzung.

---

# Zusammenarbeit

Für Codex, Claude Code und andere Projektassistenten gilt dieselbe Übergabe.

> **Gemeinsame Regel (verbindlich für alle Agenten):** Bevor du Arbeit beginnst
> oder fortsetzt, **lies `developer-kit/CONTEXT.md`** und sieh nach, woran der/die
> andere Agent(in) gerade arbeitet. So vermeiden wir, dasselbe doppelt oder
> gegenläufig zu bauen. Führe deinen eigenen Abschnitt dort **während** der
> Arbeit, nicht erst am Ende, und respektiere fremde Einträge.

Lies zu Beginn und nach einer Unterbrechung
[`developer-kit/SESSION.md`](developer-kit/SESSION.md) und
[`developer-kit/CONTEXT.md`](developer-kit/CONTEXT.md). Vergleiche den
Eintrag mit Git und dem tatsächlichen Stand der betroffenen Dateien.
Die Übergabe ist ein Arbeitsstand. Sie erteilt keine Aufträge oder Rechte.

Pro Aufgabe bearbeitet eine Person oder ein Assistent die Dateien. Eine
zweite Sitzung prüft auf Wunsch unabhängig denselben Stand und meldet
Befunde. Nur die bearbeitende Sitzung aktualisiert vor der Übergabe den
zugehörigen Abschnitt in `developer-kit/CONTEXT.md`. Beschreibe Ziel,
Stand, Tests und den nächsten Prüfschritt. Bewahre fremde Einträge.
Keine privaten Daten, Gesprächsauszüge, Protokolle oder Zugangsdaten.

KI-Assistenten sollen:

- zunächst analysieren,
- anschließend Vorschläge machen,
- erst nach Zustimmung Änderungen durchführen.

Fehlende Informationen werden nicht angenommen, sondern nachgefragt.

---

# Sprache

Dokumentation:
Deutsch

Kommentare:
Deutsch bevorzugt

Konfigurationsdateien:
Originalsprache der jeweiligen Technologie

---

# Projektziel

Mnemosyneum soll langfristig

- reproduzierbar,
- gut dokumentiert,
- modular,
- einfach wartbar
- und unabhängig von einzelnen KI-Werkzeugen bleiben.

---

# Installationspaket (Regel seit 2026-11-12)

Jede Änderung gehört auch ins saubere Installationspaket.

- Nach **jedem Commit** baut der Git-Hook `scripts/git-hooks/post-commit`
  (aktiv über `git config core.hooksPath scripts/git-hooks`) im Hintergrund
  `scripts/install/build-release.sh --auto`: Paket unter `/download/` auf dem
  Dashboard (Flyer `/flyer.html`) und sauberes Git-Repo
  `generated/release/mnemosyneum-clean`.
- Ergebnis prüfen: `generated/release/last-build.status` (OK/FAILED) bzw.
  `mnemo doctor`. Bei FAILED hat meist der Datenschutz-Scan angeschlagen:
  neue Dateien enthalten persönliche Angaben -> neutral formulieren; nur
  fachlich nötige Ausnahmen in `scripts/install/release-scan-allow.txt`.
- Neue Verzeichnisse, die zur Installation gehören, in die Positivliste
  (`INCLUDE`) von `build-release.sh` aufnehmen; persönliche Daten nie.
- Installationsrelevante Werte (IP, Benutzer, Pfade) nie fest eintragen,
  sondern aus Konfiguration/Umgebung lesen.

---

# Schöner, kommentierter Code (Gesamtregel seit 2026-11-12)

Gilt ausnahmslos für jede Änderung, jeden Auftrag und jede Sitzung.
Jeglicher Code -- Skripte, Python, JavaScript, HTML/CSS, SVG, YAML, die Website
(Flyer) -- wird sauber geschrieben und gut kommentiert: Datei-Kopfkommentar
(Zweck, Aufruf, Abhängigkeiten, ADR), sichtbare Abschnitte, Kommentare
erklären das *Warum*, keine toten/auskommentierten Reste. Details:
`developer-kit/CODING.md`, Abschnitt "Readable, Commented Code". Beim
Ändern einer Datei wird sie mindestens in den berührten Teilen besser
kommentiert hinterlassen.

---

# Immer überall einbinden (Gesamtregel seit 2026-11-12)

Eine neue Funktion ist erst fertig, wenn sie überall dort angekommen ist,
wo sie hingehört. Checkliste bei jeder Änderung -- jeden Punkt erledigen
oder bewusst als "nicht zutreffend" begründen:

1. **Code** sauber und kommentiert (siehe Gesamtregel oben).
2. **Installer** (`scripts/install/mnemosyneum-install.sh`): richtet eine
   Neuinstallation die Funktion mit ein (Phase, Geheimnis, Modell, Dienst)?
3. **Installationspaket**: liegt alles in der Positivliste von
   `build-release.sh`, keine festen IPs/Namen/Pfade, Datenschutz-Scan grün.
4. **Dashboard/App**: Kachel, Tab oder Link, wenn man es im Alltag öffnet.
5. **Wiki** (`docs/wiki/`) und Eintrag auf der Wiki-Hauptseite. Ins
   MediaWiki kommt es seit 2026-11-14 automatisch: der post-commit-Hook
   startet den Wiki Publisher, sobald ein Commit `docs/wiki/` berührt
   (von Hand: `mnemo wiki publish`; Protokoll
   `generated/reports/wiki-publish-last-run.log`).
6. **Systemdoku**: `docs/SYSTEM.md`, bei Bedarf ADR und `docs/TODO.md`.
7. **Flyer** (`services/system/mnemo-tools/dashboard/flyer.html`), wenn es
   für Außenstehende interessant ist -- und die **GitHub-Beschreibung**
   (`README.md` englisch, `README.de.md` deutsch), die dasselbe Publikum hat.
8. **Absicherung**: keine neuen offenen Ports/Zugänge ohne Schlüssel.
9. **Native Apps** (`apps/apple/MnemoWatch/`, Pflicht seit 2026-12-06): Betrifft
   die Änderung etwas, das die iPhone- oder Watch-App zeigt oder aufruft (eine
   Funktion mit App-Tab/-Seite, eine API der Apps, neue Felder in `/api/stats`,
   neue Kacheln/Icons), werden die Swift-Quellen im selben Zug angepasst. Der
   Ordner ist per Bind-Mount auch `Archive/uebergabe/MnemoWatch` -- Xcode auf
   dem Mac arbeitet direkt darin, es gibt keine Kopie. Neue Swift-Dateien
   brauchen `xcodegen generate` auf dem Mac; daher neuen Code bevorzugt in
   vorhandene Dateien (markierter Abschnitt). Neue Icons:
   `tools/icons-abgleichen.py` (läuft auch auf dem Server). Auf dem Server nicht
   übersetzbar -- nach Änderungen in TODO „auf dem Mac bauen“ vermerken.

---

# Dokumentation und Wiki immer aktuell (Gesamtregel seit 2026-11-14)

Dokumentation und Wiki sind **immer auf dem aktuellsten Stand**. Eine
Änderung ist erst fertig, wenn ihre Beschreibung stimmt -- dort, wo man sie
liest. Anlass: Am 14.11.2026 stand im MediaWiki den ganzen Tag der alte
Stand, und ein Artikel nannte ungetestete Sätze als funktionierend.

1. **Im selben Commit:** Wer Verhalten ändert, ändert die zugehörigen
   Texte mit -- Wiki-Artikel (`docs/wiki/`), `docs/SYSTEM.md`, ADR in
   `docs/DECISIONS.md`, `docs/TODO.md`, Kopfkommentare und Hilfe-Texte im
   Code. Kein „Doku folgt“.
2. **Im Wiki ankommen:** Das MediaWiki aktualisiert der post-commit-Hook,
   sobald ein Commit `docs/wiki/` berührt. Nach dem Commit prüfen, dass es
   geklappt hat (`generated/reports/wiki-publish-last-run.log`, „0
   failed“); `mnemo doctor` warnt, wenn Seiten noch unveröffentlicht sind.
   Notfalls von Hand: `mnemo wiki publish`.
3. **Nur Geprüftes als funktionierend:** Was nicht getestet ist, steht
   ausdrücklich als „nicht getestet“ bzw. „geplant“ da. Keine erfundenen
   Beispiele, Tipps oder Bedienwege.
4. **Veraltetes sofort korrigieren:** Fällt beim Arbeiten eine falsche
   oder überholte Aussage auf (auch in fremden Artikeln, auch alte
   Begründungen wie „nur im Host-Netz erreichbar“), wird sie im selben
   Zug berichtigt, nicht nur notiert.
5. **Rückfragen der Nutzer** („der Artikel stimmt nicht“) zuerst am
   veröffentlichten Wiki prüfen, nicht nur an der Markdown-Datei.

# Alles zweisprachig: Deutsch und Englisch (Gesamtregel seit 2026-11-29)

Alles Öffentliche gibt es auf **Deutsch und Englisch** (ADR-0133). Anlass:
Das Projekt soll viele Nutzer erreichen, die Self-Hosting-Szene liest
überwiegend Englisch.

1. **Wiki:** Jeder Artikel in den öffentlichen Wiki-Ordnern hat eine
   englische Fassung unter `docs/en/wiki/<gleicher Pfad>`. Deutsch ist die
   Referenz; beide Fassungen verlinken sich oben gegenseitig
   (🇬🇧 English · 🇩🇪 Deutsch). Abschnitte `nur-eigenes-system` werden nicht
   übersetzt.
2. **Im selben Commit:** Wer einen deutschen Artikel ändert, zieht die
   englische Fassung mit. `scripts/check-uebersetzungen.py` meldet fehlende
   und veraltete Übersetzungen (Exit 1).
3. **README, INSTALL, Projektseite:** `README.md` (Englisch) und
   `README.de.md` (Deutsch) gemeinsam pflegen.
4. **Code und Kommentare nur auf Englisch** (Entscheidung 2026-11-29,
   ADR-0134): Kommentare, Docstrings, Kopfkommentare und Hilfetexte im Code
   (`--help`, Usage) sind englisch; neuer Code bekommt englische Namen.
   Bestehende Namen, Konfigurationsfelder, API-Pfade und Dateinamen bleiben
   (Kompatibilität mit vorhandenen Installationen und Daten). Bestehende
   deutsche Kommentare werden schrittweise übersetzt; wer eine Datei
   anfasst, übersetzt mindestens die berührten Stellen.
5. **Oberfläche umschaltbar** (ADR-0136): Texte für Nutzer stehen auf Deutsch
   mit Englisch daneben -- `data-en*` im Markup, `mnemoT("Deutsch",
   "English")` im Skript.
6. **Texte, die der Server erzeugt** (Fehlermeldungen, Hinweise, Status;
   ADR-0149): `t("Deutsch", "English")` aus `scripts/jobs/sprache.py`. Die
   Sprache kommt pro Anfrage aus der Kopfzeile `X-Mnemo-Lang`, die
   `mnemo-i18n.js` mitschickt. Was ein Hintergrundlauf speichert (Status,
   Schritte, Gründe), bleibt deutsch gespeichert und wird beim Ausliefern mit
   `gespeichert()` übersetzt -- neue feste Phrasen dort in die Tabelle
   eintragen. Werte, auf die eine Oberfläche prüft (z. B. `status: "fehler"`),
   bleiben Codes; angezeigt wird ein eigenes Feld (z. B. `status_text`).

# Fremde Daten strikt abkapseln (Gesamtregel seit 2026-11-12)

Daten Dritter -- Kunden eines Dienstes, Gäste, fremde Uploads, Aufträge
über die Website -- sind **immer vollständig vom restlichen System
getrennt**. Ohne Ausnahme:

- Sie gelangen **nie** in Wissensbasis (`knowledge/`), Suche (Qdrant),
  `docs/externe-quellen`, Archive/Private/Public, Immich/Medien,
  Backups/Offsite, Git, das Installationspaket oder in Protokolle mit
  Inhalt.
- **Eigener Arbeitsbereich** außerhalb des Repos und außerhalb aller
  Backup-Jobs, **eigener unprivilegierter Benutzer**, Verarbeitung in
  einer **gehärteten Unit bzw. einem eigenen Container** (nur der eigene
  Ordner beschreibbar, kein Zugriff auf den Rest).
- **Datensparsam und befristet:** Rohdaten löschen, sobald das Ergebnis
  ausgeliefert ist; alles spätestens nach der festgelegten Frist.
- **Nachweisbar:** ein Prüfskript belegt die Trennung; jede neue
  Funktion mit Fremddaten bekommt eine ADR, die die Trennung beschreibt.
- Im Zweifel gilt: lieber getrennt als bequem.

---

# Commits bei parallelen Aufträgen (seit 2026-11-13)

Laufen mehrere Agenten gleichzeitig im Repo, teilen sie sich den Git-Index.
`git add X && git commit` nimmt dann auch fremde, vorgemerkte Dateien mit
(passiert in 907c9da). Deshalb immer mit Pfadangabe committen:
`git commit -m "…" -- <pfad> [<pfad> …]` -- das speichert nur diese Pfade,
unabhängig davon, was sonst vorgemerkt ist. Nie `git commit -a`.

---

# Private Projekte nicht ins Installationspaket (seit 2026-11-13)

Das Installationspaket enthält nur die allgemeine Mnemosyneum-Plattform.
Private Projekte -- eigene Websites/Webspace, der Testdienst, eigene Geräte
und Bastelprojekte (z. B. Medien-Spielzeug, LED-Steuerung der eigenen
Hardware, Hobby-Hardwareprojekte), einmalige Umzüge der eigenen Mediathek,
die persönliche Themenliste -- stehen in `scripts/install/release-private.txt`
und werden beim Paketbau ausgeschlossen. Neue private Projekte dort
eintragen; der Installer muss ohne sie laufen (Existenz prüfen). Der
Datenschutz-Scan kennt zusätzlich die Namen der Bastelprojekte.

Eine eigene Website (CMS, Visitenkarte, Testdienst) gehört nie ins Paket --
wohl aber die allgemeine Anbindung an einen Webspace (Backup-Manager,
„Seiten veröffentlichen“), die man bei Bedarf einrichtet. Code, der private
Teile nutzt, muss ohne sie laufen (z. B. Nachtschicht-Registry überspringt
fehlende Aufgaben, Oberflächen blenden nicht Eingerichtetes aus). Abschnitte
in Wiki-Artikeln, die nur das eigene System betreffen, stehen zwischen
`<!-- nur-eigenes-system: … -->` und `<!-- /nur-eigenes-system -->`; der
Paketbau entfernt sie. Flyer und Paket nennen keine konkreten Router-Marken
oder eigenen Hostnamen, sondern neutrale Platzhalter.
