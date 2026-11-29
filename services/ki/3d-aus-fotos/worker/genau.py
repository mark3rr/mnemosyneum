# =============================================================================
# Mnemosyneum -- 3D aus Fotos, Verfahren "Genau": Photogrammetrie (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/genau.py
# Aufruf  : laufen() von dreid_worker.py (Container mnemo-3d-genau)
# Programme: COLMAP (Kameraposen, BSD-3) und OpenMVS (dichte Punktwolke,
#           Netz, Fototextur; AGPL-3.0, unverändert genutzt) -- beide im Image
#
# Ablauf (jede Zeile ein eigener Prozess, abbrechbar, siehe prozess.py):
#   1. Fotos prüfen, drehen, auf 2000 px verkleinern, ohne Metadaten
#   2. COLMAP: Merkmale finden -> Fotos paarweise abgleichen -> Kamera-
#      positionen und dünne Punktwolke ("Structure from Motion")
#   3. COLMAP: Fotos entzerren
#   4. OpenMVS: dichte Punktwolke -> Netz -> Textur aus den echten Fotos
#   5. texturiertes PLY -> GLB (Vorschau) + OBJ-ZIP (Download) mit trimesh
#
# Was das Verfahren kann (ehrlich): echte Form und echte Fototextur, wenn
# 20-50 scharfe Fotos rundherum mit viel Überlappung vorliegen. Glänzende,
# durchsichtige oder einfarbige Flächen und bewegte Objekte scheitern
# typischerweise. Maßstab und "oben" sind willkürlich (keine Referenz).
# Läuft auf dem Prozessor: Minuten, je nach Fotoanzahl.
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
MIN_FOTOS = 8                 # darunter findet COLMAP kaum zusammenhängende Posen
ZIEL_FLAECHEN = os.environ.get("DREID_GENAU_FLAECHEN", "300000")   # Netz verkleinern: GLB bleibt handlich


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
    """COLMAP kann mehrere Teilmodelle bauen -- das mit den meisten Fotos wählen."""
    import struct
    beste, anzahl = None, 0
    for teil in sorted(sparse.iterdir()):
        datei = teil / "images.bin"
        if datei.exists():
            with datei.open("rb") as f:
                n = struct.unpack("<Q", f.read(8))[0]   # erste 8 Byte: Anzahl Bilder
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

    # --- COLMAP: Posen ----------------------------------------------------
    # Merkmale finden -- auf schwierige Objekte ausgelegt. estimate_affine_shape
    # und domain_size_pooling sind COLMAPs Empfehlung für harte Datensätze
    # (glatte, matte, einfarbige Flächen): sie liefern robustere Merkmale, die
    # sich über verschiedene Blickwinkel besser wiederfinden. Beide erzwingen
    # CPU (nutzen wir ohnehin) und sind deutlich langsamer -- bei einigen Dutzend
    # Fotos vertretbar. Mehr Merkmale (16000 statt 8192) und eine niedrigere
    # peak_threshold holen auch schwache Merkmale auf merkmalsarmen Flächen mit.
    run(["colmap", "feature_extractor", "--database_path", db, "--image_path", bilder_dir,
         "--ImageReader.single_camera", "1", "--ImageReader.camera_model", "SIMPLE_RADIAL",
         "--SiftExtraction.use_gpu", "0", "--SiftExtraction.num_threads", THREADS,
         "--SiftExtraction.max_num_features", "16000",
         "--SiftExtraction.estimate_affine_shape", "1",
         "--SiftExtraction.domain_size_pooling", "1",
         "--SiftExtraction.peak_threshold", "0.004"],
        auftrag, cwd=arbeit, zeile=_fortschritt(auftrag, 5, 15, r"Processed file \[(\d+)/(\d+)\]", "Merkmale finden"))
    # guided_matching holt zusätzliche Übereinstimmungen über die geschätzte
    # Geometrie -- hilft, wenn es ohnehin wenige gibt.
    run(["colmap", "exhaustive_matcher", "--database_path", db,
         "--SiftMatching.use_gpu", "0", "--SiftMatching.num_threads", THREADS,
         "--SiftMatching.guided_matching", "1"],
        auftrag, cwd=arbeit, zeile=_fortschritt(auftrag, 15, 25, r"Matching block \[(\d+)/(\d+)", "Fotos abgleichen"))
    auftrag.melden(schritt="Kamerapositionen berechnen", fortschritt=25)
    # Großzügiger registrieren: bei viel Überlappung sind die Basislinien klein
    # (kleiner Triangulationswinkel), und auf merkmalsarmen Flächen gibt es
    # weniger Übereinstimmungen. Niedrigere Schwellen holen mehr Fotos ins
    # Modell; saubere Datensätze überschreiten sie ohnehin locker, verlieren also
    # nichts an Genauigkeit.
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
    # Passten nur wenige Fotos zusammen, ist das Ergebnis fast sicher unbrauchbar.
    # Das ehrlich kennzeichnen, statt es als sauberes Modell auszugeben -- der
    # häufigste Grund sind glänzende/durchsichtige/einfarbige Flächen (z. B. Glas).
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
    # Originale werden ab hier nicht mehr gebraucht -> früh löschen
    shutil.rmtree(bilder_dir, ignore_errors=True)

    # --- OpenMVS: Dichte, Netz, Textur -------------------------------------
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
    # Ausgabe als PLY (+ modell0.png): der OBJ-Export von TextureMesh v2.3.0
    # stürzt nach fertiger Texturierung ab (Signal 11, getestet 18.11.2026);
    # OBJ und GLB schreibt deshalb trimesh aus dem PLY.
    # TextureMesh schreibt modell.ply fertig und segfaultet dann beim Aufräumen
    # (Signal 11, auch mit PLY-Export). Absturz tolerieren, wenn die PLY da ist.
    run(["TextureMesh", "-w", dense, "szene_dense.mvs", "-m", "szene_dense_mesh.ply",
         "-o", "modell.mvs", "--export-type", "ply", "--max-threads", THREADS],
        auftrag, cwd=dense, zeitlimit_s=2 * 3600,
        # PLY muss da UND nicht leer sein -- sonst wäre das Schreiben mitten im
        # Absturz abgebrochen und das Ergebnis unbrauchbar. trimesh.load unten
        # prüft es danach vollständig.
        erfolg_wenn=lambda: (dense / "modell.ply").exists() and (dense / "modell.ply").stat().st_size > 2000)

    # --- Ausgabe ----------------------------------------------------------
    auftrag.melden(schritt="Speichern", fortschritt=95)
    import trimesh
    import ausgabe
    ply = dense / "modell.ply"
    if not ply.exists():
        raise prozess.SchrittFehler("OpenMVS hat kein texturiertes Netz erzeugt.")
    netz = trimesh.load(ply, process=False)          # liest Texturkoordinaten + modell0.png
    zahlen = ausgabe.glb_schreiben(netz, ergebnis)
    obj_dir = arbeit / "obj"
    obj_dir.mkdir(exist_ok=True)
    netz.export(obj_dir / "modell.obj", file_type="obj")   # schreibt auch .mtl und Texturbild
    ausgabe.obj_zip_schreiben(sorted(obj_dir.iterdir()), ergebnis)
    return {"verfahren": "COLMAP + OpenMVS", "geraet": "Prozessor", "fotos_genutzt": registriert,
            "hinweise": hinweise, **zahlen}
