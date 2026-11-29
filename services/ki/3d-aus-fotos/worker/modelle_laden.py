#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D from photos: download model weights once (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/modelle_laden.py
# Called  : service "3d-modelle" (profile "einrichten") in
#           compose/ki/3d-aus-fotos.yml -- the only container of this
#           package WITH network; it sees no jobs, only /modelle.
#           Started by scripts/3d-aus-fotos/einrichten.sh.
#
# Downloads (pinned to revisions, about 1.9 GB in total):
#   stabilityai/TripoSR    config.yaml + model.ckpt          (MIT)
#   facebook/dino-vitb16   config.json (image encoder layout) (Apache-2.0)
#   rembg u2net.onnx       background removal                (Apache-2.0)
#
# Weights do NOT belong in the installation package or in Git: they
# live under /var/lib/mnemo-3d/modelle and are downloaded fresh on every
# installation. If everything is there, the script ends immediately (idempotent).
# =============================================================================
from __future__ import annotations

import os
import sys
from pathlib import Path

MODELLE = Path(os.environ.get("DREID_MODELLE", "/modelle"))
TRIPOSR_REV = "5b521936b01fbe1890f6f9baed0254ab6351c04a"
DINO_REV = "f205d5d8e640a89a2b8ef0369670dfc37cc07fc2"


def main() -> int:
    # Network must be allowed for downloading -- it is switched off in the image
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)
    from huggingface_hub import hf_hub_download

    ziel = MODELLE / "triposr"
    ziel.mkdir(parents=True, exist_ok=True)
    for name in ("config.yaml", "model.ckpt"):
        if not (ziel / name).exists():
            print(f"lade TripoSR/{name} …", flush=True)
            hf_hub_download("stabilityai/TripoSR", name, revision=TRIPOSR_REV, local_dir=str(ziel))
    print("TripoSR vorhanden", flush=True)

    # TripoSR builds its image encoder from this configuration
    # (hf_hub_download at runtime -- offline from this cache)
    hf_hub_download("facebook/dino-vitb16", "config.json", revision=DINO_REV,
                    cache_dir=str(MODELLE / "hf" / "hub"))
    # TripoSR asks without a revision ("main") -- point it to the pinned one
    ref = MODELLE / "hf" / "hub" / "models--facebook--dino-vitb16" / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(DINO_REV)
    print("DINO-Konfiguration vorhanden", flush=True)

    os.environ["U2NET_HOME"] = str(MODELLE / "u2net")
    import rembg
    rembg.new_session("u2net", providers=["CPUExecutionProvider"])   # downloads u2net.onnx with checksum
    print("u2net vorhanden", flush=True)
    print("FERTIG", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
