# Skills: Erweiterungen installieren

🇬🇧 [English](../../en/wiki/02-dienste/skills.md) · 🇩🇪 **Deutsch**

Mit **`mnemo skill`** installierst du eine kleine Erweiterung („Skill") aus einem
Git-Repo (oder einem lokalen Ordner) ins Mnemosyneum -- ohne fremden Marktplatz.
Zwei Arten gibt es zurzeit:

- **`dashboard-tile`** – eine zusätzliche **Kachel** im Dashboard (ein Link).
- **`openwebui-tool`** – ein **Werkzeug für Open WebUI** (eine Python-Datei).

Wichtig: Fremder Code ist unvertraut. Deshalb wird ein Skill zuerst nur in eine
**Quarantäne** geholt (nichts wird ausgeführt), und **erst nach deiner Prüfung
und Freigabe** aktiv.

## Ablauf

```
mnemo skill add <git-url|ordner> [ref]   # holen (nur prüfen, nichts aktiv)
mnemo skill show <name>                  # Beschreibung und Dateien ansehen
mnemo skill enable <name>                # aktivieren
mnemo skill list                         # alle Skills und ihr Zustand
mnemo skill disable <name>               # abschalten
mnemo skill remove <name>                # entfernen (Quarantäne löschen)
```

- Eine **Kachel** erscheint nach `enable` beim nächsten Öffnen des Dashboards
  (kein Neustart nötig).
- Ein **Open-WebUI-Werkzeug** bleibt in der Quarantäne; `enable` zeigt dir den
  Pfad, den du in Open WebUI (Admin → Werkzeuge) einfügst und dort freischaltest.
  So läuft fremder Code nur im ohnehin gesandboxten Open WebUI.

## Die `skill.json`

Jeder Skill beschreibt sich in einer `skill.json` in seinem Wurzelverzeichnis:

```json
{
  "name": "wetter",
  "version": "0.1.0",
  "kind": "dashboard-tile",
  "title": "Wetter",
  "title_en": "Weather",
  "description": "Aktuelles Wetter",
  "description_en": "Current weather",
  "author": "Name",
  "license": "MIT",
  "tile": { "url": "https://wetter.example.com", "icon": "🌦" }
}
```

Für ein Open-WebUI-Werkzeug stattdessen:

```json
{
  "name": "pdf-werkzeug",
  "version": "0.1.0",
  "kind": "openwebui-tool",
  "title": "PDF-Werkzeug",
  "entry": "tool.py",
  "requirements": ["pypdf"],
  "network": ["api.example.com"]
}
```

- `name` – Kurzname (Kleinbuchstaben, Ziffern, Bindestriche), eindeutig.
- `kind` – `dashboard-tile` oder `openwebui-tool`.
- `tile.url` – nur `http(s)` (eine Kachel ist ein Link).
- `entry` – die einzufügende `.py`-Datei (relativer Pfad, ohne `..`).
- `requirements`/`network` – was das Werkzeug braucht; wird dir beim Prüfen
  angezeigt, aber **nicht** automatisch installiert oder freigegeben.

## Sicherheit

- `add` führt **nichts** aus und verwirft das `.git` des Repos; der Klon liegt
  nur in `generated/mnemo-skills/` (nicht in Git, Paket, Backups oder Logs).
- Nichts wird ohne dein `enable` aktiv.
- Kachel-Texte werden sicher gerendert (kein Einschleusen von JavaScript).
- Werkzeug-Code wird nie in den getrackten Baum kopiert.

Technik und Entscheidung: ADR-0189.
