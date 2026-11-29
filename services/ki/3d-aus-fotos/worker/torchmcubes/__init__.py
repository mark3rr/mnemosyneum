# =============================================================================
# Mnemosyneum -- replacement for "torchmcubes" based on PyMCubes (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/torchmcubes/__init__.py
# Called by: TripoSR (tsr/models/isosurface.py: "from torchmcubes import
#           marching_cubes"), because /app comes before /opt/triposr in PYTHONPATH
#
# Why: torchmcubes doesn't exist as a ready-made package; it would have to be built
# with the CUDA compiler (devel image, several GB larger). PyMCubes is
# a ready-made package and fast enough on the CPU for a 256 grid.
#
# Axes: torchmcubes returns vertices in reversed axis order (z, y, x) --
# TripoSR then rotates them back with v_pos[..., [2, 1, 0]]. PyMCubes returns
# (x, y, z) in array order; so flip here, so TripoSR's own
# rotation is right again. schnell.py checks the face orientation (volume > 0).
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
