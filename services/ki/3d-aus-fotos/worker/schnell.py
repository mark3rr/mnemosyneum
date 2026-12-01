#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D from photos, method "Schnell (KI)": TripoSR (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/schnell.py
# Called  : laufen() from dreid_worker.py; starts itself as a child process
#           (python3 schnell.py --bild … --ziel …) for the actual computation
# Model   : TripoSR (Tripo AI & Stability AI, MIT) from /modelle/triposr,
#           DINO configuration from /modelle/hf, rembg model u2net from
#           /modelle/u2net -- downloaded by modelle_laden.py, never at runtime
#
# What the method can do (honestly): ONE photo -> mesh in seconds. TripoSR
# guesses the invisible sides; color comes as coarse vertex colors, no
# real photo texture. Good for a quick impression, not for measurements.
#
# GPU: on a small (6 GB) card the GPU belongs to the chat model. Therefore:
#   - computation in a CHILD PROCESS: after it ends the GPU memory is
#     completely free again (no permanently loaded model on the GPU).
#   - only if enough is free (DREID_GPU_MIN_FREI_MB), otherwise CPU.
#   - cap: set_per_process_memory_fraction limits our own usage
#     (DREID_GPU_DECKEL_MB), so a chat model loading later has room.
#   - if memory still runs over (CUDA out of memory): retry on the
#     CPU instead of failing.
# =============================================================================
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MODELL_ORDNER = Path(os.environ.get("DREID_MODELLE", "/modelle")) / "triposr"
MIN_FREI_MB = int(os.environ.get("DREID_GPU_MIN_FREI_MB", "3500"))
DECKEL_MB = int(os.environ.get("DREID_GPU_DECKEL_MB", "4500"))
AUFLOESUNG = int(os.environ.get("DREID_MC_AUFLOESUNG", "256"))   # grid for the mesh
STUECK = int(os.environ.get("DREID_CHUNK", "8192"))              # smaller = less GPU memory
THREADS = int(os.environ.get("DREID_THREADS", "6"))


# --- Part 1: call from the worker process ------------------------------------
def dienst_info() -> dict:
    """For the heartbeat: which method, is a GPU visible,
    are the models there? (without touching CUDA -- that's left to the child process)"""
    return {"verfahren": "TripoSR",
            "gpu_sichtbar": Path("/dev/nvidia0").exists(),
            "modelle_da": (MODELL_ORDNER / "model.ckpt").exists()}


def laufen(fotos, arbeit: Path, ergebnis: Path, auftrag) -> dict:
    """Erstes Foto aufbereiten und TripoSR im Kindprozess rechnen lassen."""
    import bilder
    import prozess
    if not (MODELL_ORDNER / "model.ckpt").exists():
        raise prozess.SchrittFehler("Modell fehlt -- einmal scripts/3d-aus-fotos/einrichten.sh ausführen.")
    hinweise = []
    if len(fotos) > 1:
        hinweise.append(f"Schnell nutzt nur das erste von {len(fotos)} Fotos.")
    sauber = bilder.einlesen(fotos[:1], arbeit / "bilder", 1024, auftrag)
    auftrag.melden(schritt="Modell laden", fortschritt=10)
    info: dict = {}

    def zeile(text: str) -> None:
        # The child process reports "FORTSCHRITT <number> <text>" and at the end "INFO {json}"
        if text.startswith("FORTSCHRITT "):
            _, zahl, rest = (text.split(" ", 2) + [""])[:3]
            auftrag.melden(schritt=rest, fortschritt=float(zahl))
        elif text.startswith("INFO "):
            info.update(json.loads(text[5:]))

    prozess.ausfuehren([sys.executable, __file__, "--bild", sauber[0], "--ziel", ergebnis],
                       auftrag, cwd=arbeit, zeile=zeile, zeitlimit_s=1800)
    info["hinweise"] = hinweise + info.get("hinweise", [])
    info["verfahren"] = "TripoSR"
    return info


# --- Part 2: child process (actual computation) ------------------------------
def melde(prozent: float, text: str) -> None:
    print(f"FORTSCHRITT {prozent:.0f} {text}", flush=True)


def geraet_waehlen(torch) -> tuple[str, str]:
    """GPU nur mit genug freiem Speicher und mit Deckel, sonst Prozessor."""
    if os.environ.get("DREID_GPU", "auto") == "aus" or not torch.cuda.is_available():
        return "cpu", "Prozessor (keine Grafikkarte freigegeben)"
    frei, gesamt = torch.cuda.mem_get_info(0)
    if frei < MIN_FREI_MB * 2**20:
        return "cpu", f"Prozessor (Grafikkarte belegt, nur {frei / 2**30:.1f} GB frei)"
    deckel = min(DECKEL_MB * 2**20, frei - 512 * 2**20)
    torch.cuda.set_per_process_memory_fraction(deckel / gesamt, 0)
    return "cuda:0", f"Grafikkarte (Deckel {deckel / 2**30:.1f} GB)"


def rechnen(bild_pfad: Path, ziel: Path) -> None:
    import numpy as np
    import rembg
    import torch
    from PIL import Image
    from tsr.system import TSR
    from tsr.utils import remove_background, resize_foreground

    import ausgabe

    torch.set_num_threads(THREADS)
    geraet, geraet_text = geraet_waehlen(torch)
    hinweise = []

    melde(15, "Hintergrund entfernen")
    # u2net runs on the CPU (onnxruntime CPU), a few seconds
    sitzung = rembg.new_session("u2net", providers=["CPUExecutionProvider"])
    bild = remove_background(Image.open(bild_pfad), sitzung)
    bild = resize_foreground(bild, 0.85)
    arr = np.array(bild).astype(np.float32) / 255.0
    arr = arr[:, :, :3] * arr[:, :, 3:4] + (1 - arr[:, :, 3:4]) * 0.5   # grey background as in training
    bild = Image.fromarray((arr * 255.0).astype(np.uint8))

    melde(30, f"Modell laden ({geraet_text})")
    modell = TSR.from_pretrained(str(MODELL_ORDNER), config_name="config.yaml", weight_name="model.ckpt")
    modell.renderer.set_chunk_size(STUECK)

    def durchlauf(dev: str):
        modell.to(dev)
        melde(45, "Form schätzen")
        with torch.no_grad():
            codes = modell([bild], device=dev)
        melde(65, "Netz erzeugen")
        return modell.extract_mesh(codes, True, resolution=AUFLOESUNG)[0]

    try:
        netz = durchlauf(geraet)
    except torch.cuda.OutOfMemoryError:
        # A chat model has loaded in the meantime or similar: better slower than not at all
        torch.cuda.empty_cache()
        geraet, geraet_text = "cpu", "Prozessor (Grafikspeicher reichte nicht)"
        hinweise.append("Grafikspeicher reichte nicht -- auf dem Prozessor gerechnet.")
        netz = durchlauf("cpu")

    melde(85, "Speichern")
    # Rotate TripoSR coordinates (z up) into the glTF convention (y up), otherwise
    # the object lies on its side in the preview
    import trimesh
    netz.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    if netz.volume < 0:          # make faces point outward (light/shadow)
        netz.invert()
    zahlen = ausgabe.glb_schreiben(netz, ziel)
    obj = ziel.parent / "arbeit" / "modell.obj"
    netz.export(obj, file_type="obj", include_color=True)
    ausgabe.obj_zip_schreiben([obj], ziel)
    print("INFO " + json.dumps({"geraet": geraet_text, "hinweise": hinweise, **zahlen}), flush=True)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="TripoSR-Rechnung für einen Auftrag (Kindprozess)")
    p.add_argument("--bild", type=Path, required=True)
    p.add_argument("--ziel", type=Path, required=True)
    a = p.parse_args()
    rechnen(a.bild, a.ziel)
