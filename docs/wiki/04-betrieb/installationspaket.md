# Installationspaket weitergeben

🇬🇧 [English](../../en/wiki/04-betrieb/installationspaket.md) · 🇩🇪 **Deutsch**

## Ziel

Ein sauberes Mnemosyneum-Installationspaket erzeugen und weitergeben, mit
dem jemand auf einem eigenen Server ein frisches Mnemosyneum aufsetzen
kann, **ohne persönliche Daten** dieser Installation.

## Voraussetzungen

- Zugriff auf den Server (SSH oder ein mnemo-Auftrag).

## Downloads

Öffne dein Dashboard im Heimnetz oder über VPN. An dessen Adresse findest du
den Flyer unter `/flyer.html`, das aktuelle Paket unter
`/download/mnemosyneum-latest.tar.gz` und die Prüfsumme unter
`/download/mnemosyneum-latest.tar.gz.sha256`.

## Automatischer Paketbau

Auf dem Entwicklungsserver baut der eingerichtete Git-Hook
(`scripts/git-hooks/post-commit`) nach jedem Commit das Paket und das
saubere Repository im Hintergrund neu. Den Stand siehst du mit
`mnemo doctor` in der Zeile „Installationspaket“ oder in
`generated/release/last-build.status`. Ein Commit auf einem anderen
Rechner löst diesen Vorgang auf dem Server nicht aus.

`mnemo doctor` vergleicht den Commit im Paketnamen mit dem aktuellen
Git-Stand. Direkt nach einem Commit kann der Bau noch laufen. Hinweise
zur Veröffentlichung erscheinen getrennt. Beim Wiki prüft der Probelauf
den lokalen Stand und zählt auch ausstehende Löschungen. Schlägt der
Abgleich fehl, bleibt der Wiki-Stand unbekannt. Die Warnungen ändern
die Startbedingungen für Aufträge nicht.

Der Bau verwendet einen festen Git-Commit für Dateien, Vorlagen und
Datenschutzregeln. Lokale Änderungen und vorgemerkte Dateien bleiben
außen vor. Die Apple-Projekte erhalten leere Signiereinstellungen. Wähle
dein eigenes Team in Xcode und ergänze dein Serverzertifikat.

Vor der Veröffentlichung prüft das Skript die Prüfsumme, Archivpfade,
Besitzerangaben, Apple-Projekte und die neutralen Vorlagen für Dashboard
und Sicherungen. Mit der zugehörigen SHA-256-Datei neben dem Paket kannst
du die Prüfung wiederholen.

```bash
python3 scripts/install/test-release.py mnemosyneum-DATUM-COMMIT.tar.gz
```

Auf dem Entwicklungsserver veröffentlicht `--auto --skip-sites` das Paket
über die eingerichteten Ziele, ohne unabhängige Websites neu auszurollen.
`mnemo doctor` prüft die Themenbeziehungen ohne Änderungen und zeigt bei
Fehlern den lokalen Prüfbefehl an.

## Sauberes Repository

Neben dem Archiv gibt es ein eigenes Git-Repository nur mit dem
Paketinhalt und eigener Historie (ein Commit je Paketstand):
`/Mnemosyneum/generated/release/mnemosyneum-clean`. Es enthält keine
Historie des privaten Haupt-Repositorys.

## Öffentlich auf GitHub, mit Spendenknopf

Das saubere Repository kann automatisch auf GitHub landen (ADR-0130).
Alles steht in der privaten Datei `config/mnemo/veroeffentlichung.json`
(Vorlage: `config/mnemo/veroeffentlichung.example.json`):

- `github.owner` und `github.repo` legen die öffentliche Adresse für
  die Git-Anleitung in README, Flyer, Wiki und `INSTALL.md` fest.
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

1. Wähle den Befehl für dein Ziel. Für einen **lokalen Probelauf** genügt
   `scripts/install/build-release.sh` im Projektordner. Für einen Download
   im Dashboard ergänze `--publish`. Der folgende Befehl mit `--auto` kann
   zusätzlich auf GitHub und der eingerichteten Website veröffentlichen.
   ```bash
   cd /Mnemosyneum && scripts/install/build-release.sh --auto     # Paket + Download + sauberes Repo
   ```
2. Öffne nach der Bereitstellung den Flyer unter `/flyer.html` im Dashboard.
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

Beim Packen erhalten alle Dateien und Ordner im Archiv die numerische
Benutzer- und Gruppenkennung 0. So gibt das Archiv den lokalen Konto- und
Gruppennamen des Rechners, der das Paket baut, nicht weiter.

**Sicherheitsnetz:** Vor dem Packen prüft ein Datenschutz-Scan das fertige
Paket (Namen, E-Mail-Adressen, Heimnetz-Adressen, Schlüsselmuster). Bei
einem Treffer wird **kein** Paket erzeugt. Fachlich nötige Ausnahmen stehen
in `scripts/install/release-scan-allow.txt`; die bewusst veröffentlichten
Spenden- und Repo-Adressen aus `veroeffentlichung.json` lässt der Scan
automatisch zu.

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
Personen außerhalb: das öffentliche GitHub-Repository nennen (falls
eingerichtet, siehe oben) oder das Paket per Datei weitergeben.
