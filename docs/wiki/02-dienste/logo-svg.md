# Logo & SVG

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/logo-svg.md)

Ein Logo oder eine Grafik beschreiben, lokal zeichnen lassen und als saubere
Vektorgrafik (SVG) herunterladen. Farben und Detailgrad stellst du mit
Reglern ein (ADR-0152, ADR-0153).

---

## Ziel

Nach diesem Artikel kannst du aus einer Beschreibung oder einem eigenen Bild
ein SVG machen, es mit den Reglern feinjustieren und herunterladen.

---

## Voraussetzungen

- Bilderzeugung ist eingerichtet (`sudo scripts/bilder-einrichten.sh`, legt
  auch den Vektorisierer unter `/opt/mnemo-vektor` an).
- Ein Job-API-Schlüssel mit Verwalterrechten (wie bei den anderen Kacheln).

---

## Schritt-für-Schritt-Anleitung

1. **Kachel „Logo & SVG“** im Dashboard öffnen (Adresse `/logo`).
2. **Beschreiben**, was zu sehen sein soll: Motiv, Farben, Stil und den
   Schriftzug in Anführungszeichen, z. B.
   `Eisdiele am Strand, türkis und koralle, Schriftzug "Gelato Mare"`.
3. **Logo** (Emblem auf weißem Grund) oder **Illustration** (Szene) wählen
   und auf **Bild zeichnen** tippen. Nach etwa einer Minute erscheint links
   das Bild (PNG).
   Gefällt es nicht: **Anderes Bild zeichnen**. Gleiche Beschreibung, neues Bild.
4. Rechts erscheint die **Vektorgrafik (SVG)**. Mit den Reglern einstellen:
   - **Farben** (2–24): weniger Farben ergeben eine schlichtere Grafik, mehr
     Farben kommen näher ans Bild.
   - **Detail** (1–5): 1 ergibt wenige, glatte Formen, 5 behält jedes kleine
     Detail.
   - **Hintergrund transparent:** lässt die Hintergrundfarbe weg. Das ist
     praktisch für Logos auf farbigem Grund; Buchstaben-Innenräume bleiben
     offen.
   Jede Einstellung braucht 8–15 Sekunden. Schon berechnete Varianten
   erscheinen sofort.
5. **SVG herunterladen** bzw. **PNG herunterladen**.

**Eigenes Bild:** Mit **Eigenes Bild hochladen …** wandelst du ein
vorhandenes PNG oder JPEG um (höchstens 15 MB), z. B. ein Logo aus einem
Flyer.

**Aus dem Chat:** Schreibst du in Open WebUI „Logo als SVG für …“, legt das
Werkzeug **SVG-Grafik** ein Projekt hier an. Im Chat erscheint das SVG mit dem
Link **In der Kachel feinjustieren**.

---

## Erfolgskontrolle

Unter dem SVG steht die Zahl der Flächen (ein schlichtes Logo hat 10–30, eine
Illustration 40–200). Das heruntergeladene SVG öffnet sich in jedem Browser und
in Grafikprogrammen (Inkscape, Illustrator, Affinity) und lässt sich ohne
Qualitätsverlust beliebig vergrößern.

---

## Typische Fehler

- **Buchstaben-Innenräume (e, o, g) gefüllt:** Detail eine Stufe höher stellen.
- **Zu viele kleine Splitter:** Detail niedriger oder weniger Farben.
- **Zwei ähnliche Farben verschmelzen** (z. B. zwei Grüntöne): mehr Farben.
- **Grauer statt weißer Hintergrund:** Das Bildmodell malt ihn manchmal grau.
  Dann **Hintergrund transparent** einschalten.
- **„Vektorisierer fehlt“:** `sudo scripts/bilder-einrichten.sh` ausführen.
- **Bild-Bridge nicht erreichbar:** `systemctl status mnemo-bild-bridge`.

---

## Rückgängig machen

**Projekt löschen** entfernt Bild und alle SVG-Varianten. Projekte werden nach
30 Tagen automatisch gelöscht, die ältesten auch, sobald es mehr als 40 sind.

---

## Dienst-Referenz

### Zweck

Logos und Grafiken als echte Vektorgrafik. Das Sprachmodell kann SVG-Code nur
für einfache Formen gut schreiben. Ein gezeichnetes Bild, das danach
vektorisiert wird, sieht wie das Bild aus.

### Architektur und Einordnung

- **Seite `/logo`** der Job API (`scripts/jobs/static/logo_ui.html`) und
  **`scripts/jobs/logo_manager.py`**: Projekte, Zwischenspeicher, Löschfrist.
- **Bild:** Bild-Bridge `POST /v1/svg/generations` mit `nur_vorlage`
  (`scripts/rag/image_server.py`, Qwen-Image auf der GPU).
- **SVG:** `scripts/rag/vektorisieren.py` im venv `/opt/mnemo-vektor`
  (pillow, numpy, scipy, vtracer). Das Bild wird geglättet, auf N Farben
  reduziert, von Splittern befreit, an den Kanten geglättet und dann
  nachgezeichnet.
- **Chat:** Werkzeug „SVG-Grafik“ (`scripts/rag/openwebui_svg_tool.py`) mit
  eigenem Schlüssel, der nur `/v1/logo` darf.

### Steckbrief

| | |
|---|---|
| Daten | `/var/lib/mnemo-logo/<id>/` (root, 0700): `logo.json`, `vorlage.png`, `svg/<farben>-<detail>-<transparent>.svg` |
| Löschfrist | 30 Tage, höchstens 40 Projekte |
| Vektorisierer | je Aufruf eine Wegwerf-Sandbox (`systemd-run`, eigener Benutzer, kein Netz, System schreibgeschützt, 4 GB, 240 s) |
| Dauer | Bild ~1 min, SVG 8–15 s |
| Seite | `/logo` (Verwalter und das Chat-Werkzeug) |

### Backup und Wiederherstellung

Bewusst nicht gesichert: Hochgeladene Bilder können Kundendaten sein
(AGENTS.md „Fremde Daten“). Was du behalten willst, lädst du herunter.

### Benutzerverwaltung / Passwortverwaltung / API-Keys

Job-API-Schlüssel mit Verwalterrechten. Das Chat-Werkzeug hat einen eigenen
Schlüssel (`openwebui-logo`, Bereich `logo`). Den legt
`scripts/openwebui_seed_config.py` an; er steht nicht in Git.

### Reverse-Proxy- und TLS-Konfiguration

`/logo` steht im `@jobapi`-Matcher von `services/system/proxy/Caddyfile`.

### Abhängigkeiten

[Open WebUI](open-webui.md) (Bilderzeugung: Bild-Bridge und ComfyUI),
GPU mit Qwen-Image oder FLUX.

### Healthcheck

`sudo python3 scripts/check-logo-trennung.py` prüft Ordnerrechte, Löschfrist,
Backups, die Sandbox und den Schlüssel des Chat-Werkzeugs.

### Updateprozess

Neue Bibliotheksversionen: `/opt/mnemo-vektor/bin/pip install -U pillow numpy
scipy vtracer`. Danach ein Logo mit allen Detailstufen gegenprüfen.

### Wartungsaufgaben

Keine. Alte Projekte verschwinden von selbst.

### Troubleshooting

Fehler beim Zeichnen stehen im Projekt (Seite) und im Journal der Bild-Bridge
(`journalctl -u mnemo-bild-bridge`). Fehler beim Vektorisieren zeigt die Seite
mit dem Ende der Fehlermeldung.

### Bekannte Einschränkungen

- Fotos werden zu Plakaten mit Farbflächen, nicht zu Fotos in Vektorform.
- Verläufe werden zu Stufen.
- Schrift im SVG besteht aus Flächen, nicht aus Text. Den Schriftzug kannst du
  in einem Grafikprogramm ersetzen.

---
