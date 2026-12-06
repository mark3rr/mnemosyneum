# Logo & SVG

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/logo-svg.md)

Ein Logo oder eine Grafik beschreiben, lokal zeichnen lassen und als saubere
Vektorgrafik (SVG) herunterladen. Farben und Detailgrad stellst du mit
Reglern ein. Auch eine Skizze lässt sich vorgeben, dazu iPhone- und
Apple-Watch-App und eine Push-Nachricht, sobald das Bild fertig ist
(ADR-0152, ADR-0153, ADR-0154).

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

**Aus einer Skizze:** Tippe auf **Skizze hinzufügen …** und wähle ein Foto
deiner Zeichnung. Am Handy geht auch direkt die Kamera, ein Gekritzel reicht.
Schreib ins Textfeld, was übernommen oder geändert werden soll, z. B.
`Übernimm Tasse, Dampf und Schriftzug "Bohne", warme Brauntöne, moderner Café-Stil`.
Der Regler **Nähe zur Skizze** legt fest, wie frei das Bild werden darf:
1 = nur die Idee, 5 = nah an deinen Linien. Dann **Aus Skizze zeichnen**.
Nicht zufrieden: im Projekt unter **Beschreibung ändern** Text und Nähe
anpassen und **Neu zeichnen**.

**Bild per Text ändern:** Unter jedem fertigen Bild, auch einem
hochgeladenen, steht **Dieses Bild per Text ändern**. Schreib, was anders
werden soll, z. B. `Eis erdbeerrosa, Schriftzug dunkelblau`, und tippe auf
**Bild ändern**. Das Edit-Modell (Qwen-Image-Edit) ändert nur das Genannte und
lässt den Rest, wie er ist. Das Ergebnis wird eine neue Version im selben
Projekt.

**Verlauf – zurück zu einem früheren Stand:** Jedes Zeichnen, Neuzeichnen und
jede Änderung per Text wird eine Version (V1, V2, …); ein hochgeladenes Bild
ist V1. Unter dem Bild steht der **Verlauf**: Antippen macht diesen Stand
wieder zum aktuellen. Bild, SVG und weitere Änderungen gehen dann von dort
aus, und spätere Versionen bleiben trotzdem in der Liste. Bis zu 20 Versionen
pro Projekt; darüber fallen die ältesten weg, V1 bleibt.

**Fertiges Bild:** Mit **Fertiges Bild umwandeln …** wird ein vorhandenes PNG
oder JPEG direkt zum SVG (höchstens 15 MB), z. B. ein Logo aus einem Flyer.

**Push-Nachricht:** Ist das Bild gezeichnet, kommt „Logo fertig“ auf iPhone
und Uhr (Mnemosyneum-Web-App mit eingeschalteten Benachrichtigungen, siehe
App & Push). Antippen öffnet das Projekt.

**iPhone- und Apple-Watch-App:** Tab bzw. Seite **Logo**. Einmal koppeln: In
der Kachel auf **Kopplungscode erzeugen** tippen, in der App unter
Einstellungen → Logo Adresse und den 6-stelligen Code eintragen (gilt
10 Minuten, nur einmal). Am iPhone gibt es alles wie hier, mit Kamera für
Skizzen und „Teilen/Sichern“ für SVG und PNG. Auf der Uhr diktierst du die
Idee; sie vibriert, wenn das Bild fertig ist, und zeigt es an.
Bauanleitung: `apps/apple/LIESMICH.md`.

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
- **Skizze wird fast unverändert übernommen (ohne Farben):** Nähe zur Skizze
  niedriger stellen (3 oder 4).
- **Ergebnis hat mit der Skizze wenig zu tun:** Nähe höher stellen und im Text
  ausdrücklich sagen, was bleiben soll.
- **App: „Kein gültiger Kopplungscode“:** Code ist abgelaufen, schon benutzt
  oder fünfmal falsch eingegeben. Einen neuen erzeugen.
- **Keine Push-Nachricht:** In der Web-App unter Mehr → Benachrichtigungen
  Push einschalten.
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
- **Skizze:** Der Vektorisierer bereitet sie in der Sandbox vor (aufrecht,
  Transparenz auf Weiß, höchstens 1600 px). Die Bild-Bridge lässt das
  Bildmodell `qwen2.5vl:7b` die Skizze mit dem Wunsch zu einer Bildbeschreibung
  verarbeiten. Qwen-Image zeichnet dann von der Skizze aus (Bild-zu-Bild). Die
  Nähe 1–5 entspricht einer Rauschstärke von 0,95 bis 0,72.
- **Ändern per Text:** `POST /v1/logo/<id>/aendern` legt eine neue Version an,
  ausgehend von der aktuellen. Die Bild-Bridge übersetzt die Anweisung ins
  Englische und lässt Qwen-Image-Edit-2511 (8 Schritte) das Bild bearbeiten.
  Ohne Edit-Modell wird ersatzweise Bild-zu-Bild genutzt (ungenauer).
- **Push:** `push_notify.send_all` mit allgemeinem Text (ohne Beschreibung).
- **Apps:** `apps/apple/` (iOS, watchOS, gemeinsam `shared/LogoClient.swift`).
  Kopplung: `POST /v1/logo/kopplung` (Verwalter) → Code;
  `POST /v1/logo/koppeln` (ohne Schlüssel) → eigener Schlüssel `logo-…` mit
  Bereich `logo`.

### Steckbrief

| | |
|---|---|
| Daten | `/var/lib/mnemo-logo/<id>/` (root, 0700): `logo.json` (mit Verlauf), `versionen/<nr>.png`, `skizze.png`, `vorlage.png` (aktuelle Version), `svg/v<nr>-<farben>-<detail>-<transparent>.svg` |
| Löschfrist | 30 Tage, höchstens 40 Projekte |
| Vektorisierer | je Aufruf eine Wegwerf-Sandbox (`systemd-run`, eigener Benutzer, kein Netz, System schreibgeschützt, 4 GB, 240 s) |
| Dauer | Bild ~1 min, SVG 8–15 s |
| Seite | `/logo` (Verwalter, Chat-Werkzeug und gekoppelte Apps) |
| Menü der Web-App | Mehr → Logo & SVG |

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
