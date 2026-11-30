# =============================================================================
# Mnemosyneum -- 3D from photos: store the result as GLB and OBJ (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/ausgabe.py
# Called by: schnell.py and genau.py (in the container)
#
# GLB (binary glTF) is the format for the browser preview (<model-viewer>)
# and for most 3D programs; OBJ is delivered as a ZIP, because a
# textured OBJ always also needs .mtl and texture images.
# =============================================================================
from __future__ import annotations

import zipfile
from pathlib import Path

import trimesh


def glb_schreiben(netz, ziel: Path) -> dict:
    """Netz/Szene als ergebnis/modell.glb; liefert Kennzahlen für die Seite."""
    daten = netz.export(file_type="glb")
    (ziel / "modell.glb").write_bytes(daten)
    geo = netz.geometry.values() if isinstance(netz, trimesh.Scene) else [netz]
    return {"eckpunkte": int(sum(len(g.vertices) for g in geo)),
            "flaechen": int(sum(len(g.faces) for g in geo if hasattr(g, "faces"))),
            "glb_bytes": len(daten)}


def obj_zip_schreiben(dateien: list[Path], ziel: Path) -> None:
    """OBJ samt .mtl und Texturen in ergebnis/modell.obj.zip packen."""
    with zipfile.ZipFile(ziel / "modell.obj.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for d in dateien:
            z.write(d, d.name)
