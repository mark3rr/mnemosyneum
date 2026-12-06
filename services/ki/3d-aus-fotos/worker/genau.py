# =============================================================================
# Mnemosyneum -- 3D from photos, method "Genau": photogrammetry (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/genau.py
# Called by: laufen() from dreid_worker.py (container mnemo-3d-genau)
# Programs: COLMAP (camera poses, BSD-3) and OpenMVS (dense point cloud,
#           mesh, photo texture; AGPL-3.0, used unmodified) -- both in the image
#
# Flow (each line its own process, abortable, see prozess.py):
#   1. check photos, rotate, scale down to 2000 px, strip metadata
#   2. COLMAP: find features -> match photos pairwise -> camera
#      positions and sparse point cloud ("Structure from Motion")
#   3. COLMAP: undistort photos
#   4. OpenMVS: dense point cloud -> mesh -> texture from the real photos
#   5. textured PLY -> GLB (preview) + OBJ ZIP (download) with trimesh
#
# What the method can do (honestly): real shape and real photo texture, given
# 20-50 sharp photos all around with lots of overlap. Shiny,
# transparent or single-colored surfaces and moving objects typically
# fail. Scale and "up" are arbitrary (no reference).
# Runs on the CPU: minutes, depending on the number of photos.
# =============================================================================
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import bilder
import prozess

THREADS = str(int(os.environ.get("DREID_THREADS", "6")))
MAX_SEITE = int(os.environ.get("DREID_GENAU_MAX_SEITE", "2000"))
MIN_FOTOS = 8                 # below this COLMAP hardly finds connected poses
ZIEL_FLAECHEN = os.environ.get("DREID_GENAU_FLAECHEN", "300000")   # reduce the mesh: keeps the GLB manageable


def dienst_info() -> dict:
    return {"verfahren": "COLMAP + OpenMVS", "gpu_sichtbar": False,
            "modelle_da": shutil.which("colmap") is not None and shutil.which("TextureMesh") is not None}


def _fortschritt(auftrag, von: float, bis: float, muster: str, text: str):
    """Zeilenleser: "[i/n]"-artige Ausgaben auf einen Prozentbereich abbilden."""
    regex = re.compile(muster)

    def zeile(z: str) -> None:
        m = regex.search(z)
        if m:
            i, n = int(m.group(1)), max(1, int(m.group(2)))
            auftrag.melden(schritt=f"{text} ({i}/{n})", fortschritt=von + (bis - von) * min(i, n) / n)
    return zeile


def _bestes_modell(sparse: Path) -> tuple[Path, int]:
    """COLMAP may build several partial models -- pick the one with the most photos."""
    import struct
    beste, anzahl = None, 0
    for teil in sorted(sparse.iterdir()):
        datei = teil / "images.bin"
        if datei.exists():
            with datei.open("rb") as f:
                n = struct.unpack("<Q", f.read(8))[0]   # first 8 bytes: number of images
            if n > anzahl:
                beste, anzahl = teil, n
    if beste is None:
        raise prozess.SchrittFehler(
            "Die Fotos passten nicht zusammen (keine Kamerapositionen gefunden). "
            "Tipp: 20-50 scharfe Fotos rundherum, jedes mit viel Überlappung zum nächsten, "
            "matte Oberfläche, ruhiger Hintergrund.")
    return beste, anzahl


def laufen(fotos, arbeit: Path, ergebnis: Path, auftrag) -> dict:
    if len(fotos) < MIN_FOTOS:
        raise prozess.SchrittFehler(f"Genau braucht mindestens {MIN_FOTOS} Fotos (besser 20-50 rundherum).")
    bilder_dir = arbeit / "bilder"
    sauber = bilder.einlesen(fotos, bilder_dir, MAX_SEITE, auftrag)
    auftrag.melden(schritt="Merkmale finden", fortschritt=5)
    db, sparse, dense = arbeit / "db.db", arbeit / "sparse", arbeit / "dense"
    sparse.mkdir(exist_ok=True)
    run = prozess.ausfuehren

    # --- COLMAP: poses ----------------------------------------------------
    # Find features -- tuned for difficult objects. estimate_affine_shape
    # and domain_size_pooling are COLMAP's recommendation for hard datasets
    # (smooth, matte, single-colored surfaces): they give more robust features that
    # are found again better across different viewing angles. Both force
    # CPU (we use it anyway) and are much slower -- acceptable for a few dozen
    # photos. More features (16000 instead of 8192) and a lower
    # peak_threshold also pick up weak features on feature-poor surfaces.
    run(["colmap", "feature_extractor", "--database_path", db, "--image_path", bilder_dir,
         "--ImageReader.single_camera", "1", "--ImageReader.camera_model", "SIMPLE_RADIAL",
         "--SiftExtraction.use_gpu", "0", "--SiftExtraction.num_threads", THREADS,
         "--SiftExtraction.max_num_features", "16000",
         "--SiftExtraction.estimate_affine_shape", "1",
         "--SiftExtraction.domain_size_pooling", "1",
         "--SiftExtraction.peak_threshold", "0.004"],
        auftrag, cwd=arbeit, zeile=_fortschritt(auftrag, 5, 15, r"Processed file \[(\d+)/(\d+)\]", "Merkmale finden"))
    # guided_matching finds additional matches via the estimated
    # geometry -- helps when there are few anyway.
    run(["colmap", "exhaustive_matcher", "--database_path", db,
         "--SiftMatching.use_gpu", "0", "--SiftMatching.num_threads", THREADS,
         "--SiftMatching.guided_matching", "1"],
        auftrag, cwd=arbeit, zeile=_fortschritt(auftrag, 15, 25, r"Matching block \[(\d+)/(\d+)", "Fotos abgleichen"))
    auftrag.melden(schritt="Kamerapositionen berechnen", fortschritt=25)
    # Register more generously: with lots of overlap the baselines are small
    # (small triangulation angle), and feature-poor surfaces give
    # fewer matches. Lower thresholds bring more photos into the
    # model; clean datasets exceed them easily anyway, so they lose
    # no accuracy.
    run(["colmap", "mapper", "--database_path", db, "--image_path", bilder_dir, "--output_path", sparse,
         "--Mapper.num_threads", THREADS,
         "--Mapper.init_min_tri_angle", "4",
         "--Mapper.init_min_num_inliers", "50",
         "--Mapper.abs_pose_min_num_inliers", "15",
         "--Mapper.min_num_matches", "8"],
        auftrag, cwd=arbeit)
    modell, registriert = _bestes_modell(sparse)
    hinweise = []
    if registriert < len(sauber):
        hinweise.append(f"{registriert} von {len(sauber)} Fotos passten ins Modell.")
    # If only a few photos matched, the result is almost certainly unusable.
    # Mark that honestly instead of passing it off as a clean model -- the
    # most common reason is shiny/transparent/single-colored surfaces (e.g. glass).
    if registriert < max(6, round(0.5 * len(sauber))):
        hinweise.append("Achtung: So wenige Fotos passten zusammen, dass das Modell "
                        "wahrscheinlich unbrauchbar ist -- meist glänzende, durchsichtige "
                        "oder einfarbige Flächen (z. B. Glas) oder zu wenig Überlappung. "
                        "Für ein brauchbares Modell: matte Oberfläche und 20-50 Fotos rundherum.")
    if registriert < 3:
        raise prozess.SchrittFehler("Zu wenige Fotos passten zusammen (unter 3). Mehr Überlappung nötig.")

    auftrag.melden(schritt="Fotos entzerren", fortschritt=40)
    run(["colmap", "image_undistorter", "--image_path", bilder_dir, "--input_path", modell,
         "--output_path", dense, "--output_type", "COLMAP", "--max_image_size", str(MAX_SEITE)],
        auftrag, cwd=arbeit)
    # The originals are no longer needed from here -> delete early
    shutil.rmtree(bilder_dir, ignore_errors=True)

    # --- OpenMVS: density, mesh, texture -----------------------------------
    auftrag.melden(schritt="Szene übernehmen", fortschritt=43)
    run(["InterfaceCOLMAP", "-w", dense, "-i", dense, "-o", dense / "szene.mvs",
         "--image-folder", dense / "images", "--max-threads", THREADS], auftrag, cwd=dense)
    auftrag.melden(schritt="Dichte Punktwolke (dauert am längsten)", fortschritt=45)
    run(["DensifyPointCloud", "-w", dense, "szene.mvs", "--resolution-level", "1",
         "--max-threads", THREADS], auftrag, cwd=dense, zeitlimit_s=4 * 3600)
    auftrag.melden(schritt="Netz bauen", fortschritt=72)
    run(["ReconstructMesh", "-w", dense, "szene_dense.mvs", "-p", "szene_dense.ply",
         "--target-face-num", ZIEL_FLAECHEN, "--max-threads", THREADS],
        auftrag, cwd=dense, zeitlimit_s=2 * 3600)
    auftrag.melden(schritt="Textur aus den Fotos", fortschritt=82)
    # Output as PLY (+ modell0.png): the OBJ export of TextureMesh v2.3.0
    # crashes after texturing has finished (signal 11, tested 2026-11-18);
    # so trimesh writes OBJ and GLB from the PLY.
    # TextureMesh finishes writing modell.ply and then segfaults while cleaning up
    # (signal 11, also with PLY export). Tolerate the crash if the PLY is there.
    run(["TextureMesh", "-w", dense, "szene_dense.mvs", "-m", "szene_dense_mesh.ply",
         "-o", "modell.mvs", "--export-type", "ply", "--max-threads", THREADS],
        auftrag, cwd=dense, zeitlimit_s=2 * 3600,
        # The PLY must exist AND not be empty -- otherwise writing would have been cut off
        # mid-crash and the result unusable. trimesh.load below
        # then checks it completely.
        erfolg_wenn=lambda: (dense / "modell.ply").exists() and (dense / "modell.ply").stat().st_size > 2000)

    # --- Output -----------------------------------------------------------
    auftrag.melden(schritt="Speichern", fortschritt=95)
    import trimesh
    import ausgabe
    ply = dense / "modell.ply"
    if not ply.exists():
        raise prozess.SchrittFehler("OpenMVS hat kein texturiertes Netz erzeugt.")
    netz = trimesh.load(ply, process=False)          # reads texture coordinates + modell0.png
    zahlen = ausgabe.glb_schreiben(netz, ergebnis)
    obj_dir = arbeit / "obj"
    obj_dir.mkdir(exist_ok=True)
    netz.export(obj_dir / "modell.obj", file_type="obj")   # also writes .mtl and the texture image
    ausgabe.obj_zip_schreiben(sorted(obj_dir.iterdir()), ergebnis)
    return {"verfahren": "COLMAP + OpenMVS", "geraet": "Prozessor", "fotos_genutzt": registriert,
            "hinweise": hinweise, **zahlen}
