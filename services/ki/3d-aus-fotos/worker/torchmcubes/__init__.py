# =============================================================================
# Mnemosyneum -- Ersatz für "torchmcubes" auf Basis von PyMCubes (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/torchmcubes/__init__.py
# Aufruf  : von TripoSR (tsr/models/isosurface.py: "from torchmcubes import
#           marching_cubes"), weil /app im PYTHONPATH vor /opt/triposr liegt
#
# Warum: torchmcubes gibt es nicht als fertiges Paket; es müsste mit dem
# CUDA-Compiler gebaut werden (devel-Image, mehrere GB größer). PyMCubes ist
# ein fertiges Paket und für ein 256er-Gitter auf dem Prozessor schnell genug.
#
# Achsen: torchmcubes liefert Eckpunkte in umgekehrter Achsfolge (z, y, x) --
# TripoSR dreht sie danach mit v_pos[..., [2, 1, 0]] zurück. PyMCubes liefert
# (x, y, z) in Feldreihenfolge; deshalb hier umdrehen, damit TripoSRs eigene
# Drehung wieder stimmt. Die Flächenorientierung prüft schnell.py (Volumen > 0).
# =============================================================================
import mcubes
import numpy as np
import torch


def marching_cubes(volumen: torch.Tensor, schwelle: float):
    """Gleiche Schnittstelle wie torchmcubes.marching_cubes (CPU)."""
    feld = volumen.detach().cpu().numpy().astype(np.float32)
    ecken, flaechen = mcubes.marching_cubes(feld, schwelle)
    ecken = np.ascontiguousarray(ecken[:, ::-1])          # (x,y,z) -> (z,y,x)
    return (torch.from_numpy(ecken.astype(np.float32)),
            torch.from_numpy(flaechen.astype(np.int64)))
