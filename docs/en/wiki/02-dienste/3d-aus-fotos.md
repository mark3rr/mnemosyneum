# 3D from photos

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/3d-aus-fotos.md)

The **3D aus Fotos** tile on the dashboard turns photos of an object into a 3D
model – with a 3D preview in the browser and download as `.glb` or `.obj`.
Everything runs **on your own server**, nothing goes to a cloud. Only on your
home network or via VPN.

---

## Goal

You photograph an object (vase, figure, spare part …) and get a 3D model you can
rotate, share, load into a 3D program or process further for 3D printing.

There are two methods:

| | **Fast (AI)** | **Accurate (photogrammetry)** |
|---|---|---|
| Photos | 1 (the first one is used) | 20–50 all around (at least 8) |
| Duration | short | considerably longer, depending on the number of photos (neither systematically measured; the page shows the duration per model) |
| Shape | the back is **guessed** by the AI | real shape from all angles |
| Colour | rough colours per point, no photo texture | real photo texture |
| Good for | a quick impression, playing around | replicas, documentation, further editing |
| Technology | TripoSR | COLMAP + OpenMVS |

Neither method provides a **real scale** – sizes in the model are arbitrary.

---

## Requirements

- You are on your home network or connected via [VPN](../04-betrieb/vpn-zugriff.md).
- You have a **Job API key** (the same as for jobs, backup, knowledge). None yet?
  See [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md).
- The service is set up (the installer does it; by hand:
  `sudo scripts/3d-aus-fotos/einrichten.sh`). The top of the page shows
  "Schnell: bereit · Genau: bereit" (fast: ready · accurate: ready).

---

## Good photos

**Fast:** one photo, object centred and fully in the frame, calm background (the
background is removed automatically), good light.

**Accurate:**

- Walk **all around** once (better twice at different heights), taking a photo
  every few steps – each photo should **overlap the previous one by more than
  half**.
- **Sharp**, even light, no hard shadows, no flash.
- The object doesn't move (don't rotate it – you walk around).
- Difficult to impossible: shiny, reflective, transparent and plain surfaces
  without texture.
- iPhone: upload photos via "Choose photos"; Safari converts them to JPEG. JPEG,
  PNG and WebP up to 25 MB per photo are allowed.
- You **don't need to shrink** the photos: the browser scales each photo down to
  2000 px before uploading (the server only computes at that size anyway). So
  even 20–50 phone photos upload reliably.

---

## Step by step

1. Open the dashboard (`https://<server-ip>:1443/` or the installed app) and tap
   the **3D aus Fotos** tile.
2. Enter the **API key** at the top and tap **Merken** (remember; stored only in
   this browser).
3. Choose **Schnell (KI)** (fast) or **Genau (Photogrammetrie)** (accurate),
   optionally enter a name.
4. Drag photos into the area or tap it and choose them.
5. Tap **Hochladen und starten** (upload and start). Each photo is reduced to
   2000 px in the browser and uploaded individually; a briefly interrupted upload
   is retried up to three times automatically. The bar then shows progress and
   the current step.
6. When the model is ready: **3D-Vorschau** opens it for rotating (finger or
   mouse). **.glb speichern** and **.obj (ZIP) speichern** download it.
7. **Löschen** (delete) removes the model and all data immediately; during
   computation the button is called **Abbrechen** (cancel).

---

## What happens to your photos

- The photos live only in a separated work area on the server – not in the
  repository, not in backups, not in the knowledge base or search.
- Computation runs in two containers **without network access**: the photos
  cannot leave the server.
- The photos are **deleted right after computation** (also if it fails). Metadata
  such as the location is removed even before that.
- The finished model stays available for **7 days** and is then deleted
  automatically. The date is shown with the model.
- **Im Archiv ablegen** (store in archive; admin key only): copies only the
  finished model (`.glb` and `.obj` ZIP, never the photos) permanently to
  `Archive/3d-modelle/<date>-<name>-<method>-<id>/`. Meant only for your own
  objects – models from other people's photos don't belong in the archive.

---

## Verification

- After starting, the bar moves and the current step is shown below.
- Finished models show "fertig" (done), the number of faces, the duration and
  whether the GPU or CPU was used.
- The 3D preview shows the model rotating slowly.

---

## Common problems

| Observation | Cause | Solution |
|---|---|---|
| "API-Schlüssel ist falsch oder fehlt" | wrong key | enter the right key and "Merken" |
| "noch nicht eingerichtet" (not set up) | service missing | `sudo scripts/3d-aus-fotos/einrichten.sh` |
| "Schnell: läuft nicht" / "Genau: läuft nicht" | container stopped | `sudo scripts/3d-aus-fotos/einrichten.sh --ohne-bau` |
| "Nur JPEG, PNG oder WebP" | e.g. HEIC directly from a computer | export the photo as JPEG |
| "Die Fotos passten nicht zusammen" (accurate) | too little overlap, blurry, shiny | more photos, closer together, matte surface |
| "x von y Fotos passten ins Modell" (note) | some photos couldn't be matched | the model is still done; more overlap for more detail |
| Fast mode computes on the "Prozessor" (CPU) | GPU currently used by the chat model | intended – just takes a bit longer |
| "Höchstens 6 Aufträge gleichzeitig" | old models still stored | delete old ones |

---

## Undo

Stop the services: `sudo docker compose -p ki -f compose/ki/3d-aus-fotos.yml down`.
Hide the tile by removing the "3D aus Fotos" entry from
`services/system/mnemo-tools/dashboard/dashboard-config.js`.

---

## Technical notes

- The page `/3d` and the API `/v1/3d…` belong to the Job API
  (`scripts/jobs/dreid_manager.py`), all behind the API key. Preview and download
  use a short-lived **ticket** (10 minutes), because `<model-viewer>` and download
  links can't send a key – as with the [cameras](kameras.md).
- Computation runs in `mnemo-3d-schnell` and `mnemo-3d-genau`
  (`compose/ki/3d-aus-fotos.yml`): no network, own user `mnemo-3d`, read-only file
  system, only the job folder writable, CPU and memory limits, low priority.
- **GPU:** fast mode uses it only if at least 3.5 GB are free and occupies at most
  4.5 GB; afterwards it is completely free again. If the chat model is loaded,
  fast mode computes on the CPU. Accurate mode always computes on the CPU.
- Work area: `/var/lib/mnemo-3d/auftraege` (photos, results),
  `/var/lib/mnemo-3d/modelle` (AI weights, about 1.9 GB, downloaded during setup,
  not in the installation package).
- 3D preview: `<model-viewer>` 4.4.0, bundled locally (no CDN connection).
- Proof of isolation: `sudo scripts/3d-aus-fotos/isolation-check.py`; full test:
  `sudo scripts/3d-aus-fotos/e2e-test.py`.

---

## Further reading

- [Viewing cameras](kameras.md) – same ticket mechanism
- [Ollama](ollama.md) – the chat model that has priority on the GPU
- [VPN access](../04-betrieb/vpn-zugriff.md) – from away
- [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md) – API key
