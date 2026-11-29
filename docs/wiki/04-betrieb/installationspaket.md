# Installationspaket weitergeben

## Ziel

Ein sauberes Mnemosyneum-Installationspaket erzeugen und weitergeben, mit
dem jemand auf einem eigenen Server ein frisches Mnemosyneum aufsetzen
kann, **ohne persönliche Daten** dieser Installation.

## Voraussetzungen

- Zugriff auf den Server (SSH oder ein mnemo-Auftrag).

## Downloads

- Flyer: [mnemo-start.fritz.box/flyer.html](https://mnemo-start.fritz.box/flyer.html) · über VPN: [mnemosyneum.fritz.box:1443/flyer.html](https://mnemosyneum.fritz.box:1443/flyer.html)
- Paket (neuester Stand): [mnemosyneum-latest.tar.gz](https://mnemo-start.fritz.box/download/mnemosyneum-latest.tar.gz) · über VPN: [mnemosyneum-latest.tar.gz](https://mnemosyneum.fritz.box:1443/download/mnemosyneum-latest.tar.gz)
- Prüfsumme: [mnemosyneum-latest.tar.gz.sha256](https://mnemo-start.fritz.box/download/mnemosyneum-latest.tar.gz.sha256)

## Automatisch nach jedem Commit

Seit 2026-11-12 gilt: **jede Änderung landet im Installationspaket.** Nach
jedem Commit baut ein Git-Hook (`scripts/git-hooks/post-commit`) Paket und
sauberes Repository im Hintergrund neu. Status: `mnemo doctor` (Zeile
„Installationspaket“) oder `generated/release/last-build.status`.

## Sauberes Repository

Neben dem Archiv gibt es ein eigenes Git-Repository nur mit dem
Paketinhalt und eigener Historie (ein Commit je Paketstand):
`/Mnemosyneum/generated/release/mnemosyneum-clean`. Es enthält keine
Historie des privaten Haupt-Repositorys.

## Öffentlich auf GitHub, mit Spendenknopf

Das saubere Repository kann automatisch auf GitHub landen (ADR-0130).
Alles steht in der privaten Datei `config/mnemo/veroeffentlichung.json`
(Vorlage: `config/mnemo/veroeffentlichung.example.json`):

- `github.owner` / `github.repo`: Adresse des öffentlichen Repos. Damit
  zeigen README und Flyer die Installation per
  `git clone https://github.com/<owner>/<repo> /Mnemosyneum`.
- `github.push: true`: Jeder Paketbau lädt den neuen Stand hoch -- erst
  **nach** dem Datenschutz-Scan. Dafür liegt ein Deploy-Schlüssel unter
  `config/mnemo/zugaenge/github-deploy` (0600), der nur dieses eine Repo
  beschreiben darf (GitHub: Repo → Settings → Deploy keys, „Allow write
  access“).
- `spenden.github_sponsors` / `spenden.paypal`: erzeugt den Abschnitt
  „Unterstützen“ in README und Flyer und `.github/FUNDING.yml` -- GitHub
  zeigt dann oben im Repo einen „Sponsor“-Knopf. Leere Werte erscheinen
  nicht. GitHub Sponsors muss der Eigentümer einmal selbst bei GitHub
  beantragen.

Fehlt die Datei, bleibt das Paket neutral (Platzhalter, keine Spenden).
Lizenz: AGPL-3.0 (`LICENSE`).

## Von Hand bauen

1. Paket bauen und auf dem Dashboard bereitstellen:
   ```bash
   cd /Mnemosyneum && scripts/install/build-release.sh --auto     # Paket + Download + sauberes Repo
   ```
2. Den Flyer öffnen: **https://mnemo-start.fritz.box/flyer.html**
   (über VPN: `https://mnemosyneum.fritz.box:1443/flyer.html`).
   Er enthält Mindestvoraussetzungen, eine Schritt-für-Schritt-Anleitung
   und den Knopf „Installationspaket herunterladen“ mit Größe,
   Datum und SHA-256-Prüfsumme. Der Flyer lässt sich auch drucken bzw. als
   PDF speichern (helles Druck-Layout).
3. Das Paket (`mnemosyneum-<datum>-<commit>.tar.gz`) weitergeben. Die
   Installationsanleitung liegt im Paket als `INSTALL.md`.

## Was im Paket ist – und was nicht

**Enthalten:** Installer (`scripts/install/mnemosyneum-install.sh`), alle
Skripte, Compose-Dateien, n8n-Abläufe, Dashboard und App, Wiki-Grundlagen
(Einstieg, Dienste, Wissenssystem, Betrieb, mnemo, Sprache),
Wissens-Schema, Themen- und Kuratoren-Definitionen, Developer-Kit.

**Nie enthalten** (Positivliste, alles andere bleibt draußen):
Wissensobjekte und Quellen, importierte Chats, Gesundheitsdaten,
Inventar, Sprintberichte und ADRs, Backup-Verbindungen, `.env`-Dateien und
Schlüssel, eigene Home-Assistant-Automationen, eigene Dashboard-Kacheln,
das VPN-Profil des eigenen Heimnetzes.

**Neutralisiert:** Besitzer-Kennung → `admin`, Beispieladressen in der Doku
→ FRITZ!Box-Standardnetz `192.168.178.x`, Datenschutz-Einstellungen leer.

**Nur fürs eigene System:** Eine eigene Website (CMS, Visitenkarte,
Testdienst) ist nicht im Paket; enthalten ist nur die Anbindung an einen
Webspace (Backup-Manager, „Seiten veröffentlichen“). Wiki-Abschnitte, die
nur das eigene System betreffen, stehen zwischen
`<!-- nur-eigenes-system: … -->` und `<!-- /nur-eigenes-system -->` und
fallen beim Paketbau weg.

**Sicherheitsnetz:** Vor dem Packen prüft ein Datenschutz-Scan das fertige
Paket (Namen, E-Mail-Adressen, Heimnetz-Adressen, Schlüsselmuster). Bei
einem Treffer wird **kein** Paket erzeugt. Fachlich nötige Ausnahmen stehen
in `scripts/install/release-scan-allow.txt`.

## Erfolgskontrolle

- Ausgabe endet mit `OK: … Datenschutz-Scan ohne Treffer`.
- Der Flyer zeigt Dateiname, Größe und Prüfsumme an.

## Typische Fehler

- **„Datenschutz-Scan: n Treffer – KEIN Paket gebaut“:** eine neue Datei
  enthält persönliche Angaben. Stelle im Code/Text neutral formulieren oder,
  wenn fachlich nötig, die exakte Zeichenkette in
  `release-scan-allow.txt` aufnehmen.
- **Download-Knopf ausgegraut:** noch nicht mit `--publish` gebaut.

fallen beim Paketbau weg.

**Sicherheitsnetz:** Vor dem Packen prüft ein Datenschutz-Scan das fertige
Paket (Namen, E-Mail-Adressen, Heimnetz-Adressen, Schlüsselmuster). Bei
einem Treffer wird **kein** Paket erzeugt. Fachlich nötige Ausnahmen stehen
in `scripts/install/release-scan-allow.txt`.

## Erfolgskontrolle

- Ausgabe endet mit `OK: … Datenschutz-Scan ohne Treffer`.
- Der Flyer zeigt Dateiname, Größe und Prüfsumme an.

## Typische Fehler

- **„Datenschutz-Scan: n Treffer – KEIN Paket gebaut“:** eine neue Datei
  enthält persönliche Angaben. Stelle im Code/Text neutral formulieren oder,
  wenn fachlich nötig, die exakte Zeichenkette in
  `release-scan-allow.txt` aufnehmen.
- **Download-Knopf ausgegraut:** noch nicht mit `--publish` gebaut.


## Hinweis zur Weitergabe nach außen

Dashboard und Wiki sind nur im Heimnetz bzw. über VPN erreichbar. Für
Personen außerhalb: das Paket per Datei weitergeben oder über die
Veröffentlichen-Funktion auf einem eigenen Webspace bereitstellen.
