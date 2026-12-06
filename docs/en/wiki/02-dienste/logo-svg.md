# Logo & SVG

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/logo-svg.md)

Describe a logo or graphic, have it drawn locally and download it as a clean
vector graphic (SVG). Colours and level of detail are set with sliders
A sketch can be given as well; there are iPhone and Apple Watch apps and a
push message as soon as the picture is done (ADR-0152, ADR-0153, ADR-0154).

---

## Goal

After this article you can turn a description or a picture of your own into
an SVG, fine-tune it with the sliders and download it.

---

## Prerequisites

- Image generation is set up (`sudo scripts/bilder-einrichten.sh`, which also
  installs the vectorizer under `/opt/mnemo-vektor`).
- A Job API key with administrator rights (as for the other tiles).

---

## Step-by-step guide

1. Open the **tile "Logo & SVG"** on the dashboard (address `/logo`).
2. **Describe** what it should show: motif, colours, style and the lettering
   in quotes, e.g.
   `ice cream parlour on the beach, turquoise and coral, lettering "Gelato Mare"`.
3. Choose **Logo** (emblem on white) or **Illustration** (scene) and tap
   **Bild zeichnen** (draw picture). After about a minute the picture (PNG)
   appears on the left.
   If you don't like it: **Anderes Bild zeichnen** (draw another picture).
   Same description, new picture.
4. The **vector graphic (SVG)** appears on the right. Adjust it with the
   sliders:
   - **Farben** (colours, 2-24): fewer colours give a simpler graphic, more
     colours come closer to the picture.
   - **Detail** (1-5): 1 gives few, smooth shapes, 5 keeps every small detail.
   - **Hintergrund transparent** (transparent background): leaves out the
     background colour. This is handy for logos on a coloured ground; the
     counters of letters stay open.
   Each setting takes 8-15 seconds. Variants already computed appear at once.
5. **SVG herunterladen** / **PNG herunterladen** (download).

**From a sketch:** tap **Skizze hinzufügen …** (add sketch) and choose a photo
of your drawing. On the phone the camera works too, and a scribble is enough.
Write in the text field what to keep or change, e.g.
`keep cup, steam and lettering "Bohne", warm browns, modern café style`.
The slider **Nähe zur Skizze** (closeness to the sketch) sets how freely the
picture may develop: 1 = only the idea, 5 = close to your lines. Then **Aus
Skizze zeichnen** (draw from sketch). Not happy: in the project change text and
closeness under **Beschreibung ändern** and tap **Neu zeichnen** (draw again).

**Change a picture by text:** below every finished picture, an uploaded one
too, there is **Dieses Bild per Text ändern** (change this picture by text).
Write what should be different, e.g. `strawberry pink ice cream, dark blue
lettering`, and tap **Bild ändern** (change picture). The edit model
(Qwen-Image-Edit) changes only what you name and leaves the rest as it is. The
result becomes a new version in the same project.

**History – back to an earlier state:** every drawing, redrawing and change by
text becomes a version (V1, V2, …); an uploaded picture is V1. Below the
picture is the **Verlauf** (history): tapping a state makes it the current one
again. Picture, SVG and further changes then start from there, and later
versions still stay in the list. Up to 20 versions per project; beyond that the
oldest go, V1 stays.

**Finished picture:** **Fertiges Bild umwandeln …** turns an existing PNG or
JPEG directly into an SVG (max. 15 MB), e.g. a logo from a flyer.

**Push message:** when the picture is drawn, "Logo fertig" arrives on iPhone
and watch (Mnemosyneum web app with notifications on, see App & Push). Tapping
it opens the project.

**iPhone and Apple Watch app:** tab or page **Logo**. Pair once: in the tile
tap **Kopplungscode erzeugen** (create pairing code), then enter the address
and the 6-digit code in the app under Settings → Logo (valid 10 minutes, once).
The iPhone has everything shown here, with the camera for sketches and
share/save for SVG and PNG. On the watch you dictate the idea; it vibrates
when the picture is done and shows it. Build guide: `apps/apple/LIESMICH.md`.

**From the chat:** if you write "logo as SVG for …" in Open WebUI, the tool
**SVG-Grafik** creates a project here. The chat shows the SVG with the link
**In der Kachel feinjustieren** (fine-tune in the tile).

---

## Verification

Below the SVG you see the number of shapes (a simple logo has 10-30, an
illustration 40-200). The downloaded SVG opens in every browser and in
graphics programs (Inkscape, Illustrator, Affinity) and scales without loss.

---

## Common errors

- **Letter counters (e, o, g) filled:** set Detail one step higher.
- **Too many small slivers:** lower Detail or fewer colours.
- **Two similar colours merge** (e.g. two greens): more colours.
- **Grey instead of white background:** the image model sometimes paints it
  grey. Then switch on **Hintergrund transparent**.
- **The sketch comes back almost unchanged (no colours):** lower the
  closeness (3 or 4).
- **The result has little to do with the sketch:** raise the closeness and
  say explicitly in the text what should stay.
- **App: "Kein gültiger Kopplungscode" (no valid pairing code):** the code
  expired, was used already or was entered wrongly five times. Create a new one.
- **No push message:** in the web app, More → Notifications, switch on push.
- **"Vektorisierer fehlt" (vectorizer missing):** run `sudo scripts/bilder-einrichten.sh`.
- **Image bridge unreachable:** `systemctl status mnemo-bild-bridge`.

---

## Undo

**Projekt löschen** (delete project) removes the picture and all SVG
variants. Projects are deleted automatically after 30 days, and the oldest
ones as soon as there are more than 40.

---

## Service reference

### Purpose

Logos and graphics as real vector graphics. The language model can only write
good SVG code for simple shapes. A drawn picture that is vectorized
afterwards looks like the picture.

### Architecture

- **Page `/logo`** of the Job API (`scripts/jobs/static/logo_ui.html`) and
  **`scripts/jobs/logo_manager.py`**: projects, cache, deletion deadline.
- **Picture:** image bridge `POST /v1/svg/generations` with `nur_vorlage`
  (`scripts/rag/image_server.py`, Qwen-Image on the GPU).
- **SVG:** `scripts/rag/vektorisieren.py` in the venv `/opt/mnemo-vektor`
  (pillow, numpy, scipy, vtracer). The picture is smoothed, reduced to N
  colours, cleared of slivers, smoothed at the edges and then traced.
- **Chat:** tool "SVG-Grafik" (`scripts/rag/openwebui_svg_tool.py`) with its
  own key that may only use `/v1/logo`.
- **Sketch:** the vectorizer prepares it in the sandbox (upright,
  transparency on white, at most 1600 px). The image bridge has the vision
  model `qwen2.5vl:7b` turn the sketch and the wish into an image description.
  Qwen-Image then draws starting from the sketch (img2img). Closeness 1-5 means
  a denoise of 0.95 to 0.72.
- **Change by text:** `POST /v1/logo/<id>/aendern` creates a new version,
  starting from the current one. The image bridge translates the
  instruction into English and has Qwen-Image-Edit-2511 (8 steps) edit the
  picture. Without the edit model, img2img is used instead (less precise).
- **Push:** `push_notify.send_all` with a generic text (no description).
- **Apps:** `apps/apple/` (iOS, watchOS, shared `shared/LogoClient.swift`).
  Pairing: `POST /v1/logo/kopplung` (admins) → code; `POST /v1/logo/koppeln`
  (no key) → own key `logo-…` with scope `logo`.

### Fact sheet

| | |
|---|---|
| Data | `/var/lib/mnemo-logo/<id>/` (root, 0700): `logo.json` (with history), `versionen/<nr>.png`, `skizze.png`, `vorlage.png` (current version), `svg/v<nr>-<colours>-<detail>-<transparent>.svg` |
| Deletion | after 30 days, at most 40 projects |
| Vectorizer | a throwaway sandbox per call (`systemd-run`, own user, no network, read-only system, 4 GB, 240 s) |
| Duration | picture ~1 min, SVG 8-15 s |
| Page | `/logo` (administrators, chat tool and paired apps) |
| Web app menu | More → Logo & SVG |

### Backup and restore

Deliberately not backed up: uploaded pictures can be customer data
(AGENTS.md "Fremde Daten"). Download what you want to keep.

### Users / passwords / API keys

Job API key with administrator rights. The chat tool has its own key
(`openwebui-logo`, scope `logo`). It is created by
`scripts/openwebui_seed_config.py` and is not in Git.

### Reverse proxy and TLS

`/logo` is in the `@jobapi` matcher of `services/system/proxy/Caddyfile`.

### Dependencies

[Open WebUI](open-webui.md) (image generation: image bridge and ComfyUI),
GPU with Qwen-Image or FLUX.

### Health check

`sudo python3 scripts/check-logo-trennung.py` checks folder permissions, the
deletion deadline, backups, the sandbox and the chat tool's key.

### Update process

New library versions: `/opt/mnemo-vektor/bin/pip install -U pillow numpy
scipy vtracer`. Then check one logo at every detail level.

### Maintenance

None. Old projects disappear by themselves.

### Troubleshooting

Errors while drawing are shown in the project (page) and in the image
bridge's journal (`journalctl -u mnemo-bild-bridge`). Errors while
vectorizing are shown on the page with the end of the error message.

### Known limitations

- Photos become posters with flat colour areas, not photos in vector form.
- Gradients become steps.
- Lettering in the SVG is made of shapes, not text. You can replace it in a
  graphics program.

---
