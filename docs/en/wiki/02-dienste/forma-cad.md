# Forma CAD and slicer

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/forma-cad.md)

Design parts in your browser with **Forma CAD** without a cloud service.
Your model stays in the browser until you click **Generate G-code** in the **Slicer**.
The slicer never starts a print.

## Goal

Create a box with rounded edges, inspect its layers and download the
G-code. If you already have your own STL file, start at step 5.

## Requirements

- Forma CAD comes with the public installation package. Use a desktop
  browser with WebGL 2 and WebAssembly.
- Slicing requires dashboard access, an administrator API key and
  PrusaSlicer on the Debian server (package `prusa-slicer`).
  Use only your own models.

## Step by step

1. Open **Erstellen → Forma CAD** (`/forma-cad/`) on the dashboard.
   Save any existing project with **File → Save** before choosing
   **File → New**. Some advanced dialogs still use German.
2. Type `Box 0 0 40 30 20` in the command line at the bottom and press
   Enter. The box measures 40 × 30 × 20 mm. The German command `Quader`
   takes the same arguments.
3. Select just the box. Type `Fillet 2` and press Enter to round all edges
   with a 2 mm radius. **F4** switches between one view and four views.
4. Save the project as a `.forma` file. Choose **Slicer** at the top of Forma.
   All visible solids transfer together as one STL in your browser. Enter
   your administrator key if prompted. Import the file within 15 minutes.
   Skip to step 6.
5. For a manual transfer, choose **Export → STL** in Forma or use
   an existing STL file. Open **Erstellen → Slicer** (`/slicer.html`)
   and enter your administrator key if prompted. Use **Choose STL** (up to **16 MiB**).
6. Choose a **printer** (generic Marlin or your **Anet ET5 X** with a 0.4 or
   0.8 mm nozzle) and a **material** (PLA/PETG/ABS/TPU) — or start from a
   **preset**. Keep the scale at 100% for the sample box.
7. Choose **Generate G-code**.
8. Inspect the **Layer preview** and choose **Download G-code**.

## Adjust the print profile

Every value is freely configurable and checked against safe bounds on the server.

| Setting | Effect |
|---|---|
| Printer | Build volume and nozzle (generic Marlin or Anet ET5 X · 0.4/0.8 mm). |
| Material | PLA, PETG, ABS, TPU — sets the default temperatures (overridable). |
| Layer height | 0.06–0.30 mm (up to 0.75 × nozzle for larger nozzles). Thinner = finer. |
| Infill + pattern | Density 0–100% and pattern (grid, gyroid, honeycomb, cubic …). |
| Walls / top & bottom | Number of outer walls and of solid bottom/top layers. |
| Speed | Print speed; the other speeds are derived from it. |
| Scale | 10–300%. Keep 100% for the original dimensions. |
| Brim | Width in mm; widens the first layer for more contact with the print bed. |
| Supports | On/off plus overhang angle, density, pattern and “from build plate only”. |
| Temperatures | Nozzle and bed — default from the material, overridable within safe bounds. |

**Profiles:** Start from a **preset** (e.g. “PETG · Standard”), adjust the
values and keep them with **Save as profile**. Saved profiles apply across
devices (stored centrally on the server). **Import from Cura** reads a Cura
profile (`.curaprofile` or `.cfg`) and takes over layer height, infill, walls,
temperatures, supports and brim — clamped to the safe bounds.

## Check the result

The preview shows the paths where the printer deposits material on each
layer. Look for rounded corners on a middle layer. Print time and filament
usage appear if the slicer provides them. Before
using the file on your printer, check the G-code, dimensions, build volume,
firmware and temperatures against your machine and filament.
A physical test print is still pending.

## Working offline and moving projects

Choose **File → Offline version** (`/forma-cad/Forma-Offline.zip`).
Extract the archive and open `Start.html` in a current browser. The bilingual quick start and German CAD guide are at `/forma-cad/Anleitung.txt` on your dashboard. To slice a
model, reconnect to the server and transfer an STL file as in step 5.

The browser remembers your last project locally. To move it between
devices, browsers and the offline version, copy the `.forma` file manually
and open it with **File → Open**. Save a copy before clearing browser data.

## Common issues

- **No model transferred** – Choose **Slicer** in Forma again or use an STL file.
- **Wrong size** – STL files have no units. Check dimensions in millimetres.
- **Missing geometry after export** – STEP supports only certain solids.
  Some parts may appear as meshes in 3DM. Full compatibility with Rhino
  is not guaranteed. Keep the original `.forma` file.

## Undo

Choose **Bearbeiten → Rückgängig** in Forma or reopen your saved project.
If the print settings were wrong, discard the downloaded G-code, adjust
the settings and slice again.

## Further reading

- [3D from photos](3d-aus-fotos.md) – create models from your own photos
- [Organise dashboard tiles](../04-betrieb/eigene-dashboard-kacheln.md) – find Forma and Slicer on the dashboard
