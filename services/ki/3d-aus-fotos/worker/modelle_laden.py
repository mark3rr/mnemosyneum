#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D aus Fotos: Modellgewichte einmalig laden (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/modelle_laden.py
# Aufruf  : Dienst "3d-modelle" (Profil "einrichten") in
#           compose/ki/3d-aus-fotos.yml -- der einzige Container dieses
#           Pakets MIT Netzwerk; er sieht keine Aufträge, nur /modelle.
#           Gestartet von scripts/3d-aus-fotos/einrichten.sh.
#
# Lädt (fest auf Revisionen gepinnt, gesamt ca. 1,9 GB):
#   stabilityai/TripoSR    config.yaml + model.ckpt          (MIT)
#   facebook/dino-vitb16   config.json (Bildkodierer-Aufbau) (Apache-2.0)
#   rembg u2net.onnx       Hintergrund freistellen           (Apache-2.0)
#
# Gewichte gehören NICHT ins Installationspaket und nicht nach Git: sie
# liegen unter /var/lib/mnemo-3d/modelle und werden bei jeder Installation
# frisch geladen. Ist alles da, endet das Skript sofort (idempotent).
# =============================================================================
from __future__ import annotations

import os
import sys
from pathlib import Path

MODELLE = Path(os.environ.get("DREID_MODELLE", "/modelle"))
TRIPOSR_REV = "5b521936b01fbe1890f6f9baed0254ab6351c04a"
DINO_REV = "f205d5d8e640a89a2b8ef0369670dfc37cc07fc2"


def main() -> int:
    # Für das Laden muss Netz erlaubt sein -- im Image ist es abgeschaltet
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

    # TripoSR baut seinen Bildkodierer aus dieser Konfiguration auf
    # (hf_hub_download zur Laufzeit -- offline aus diesem Zwischenspeicher)
    hf_hub_download("facebook/dino-vitb16", "config.json", revision=DINO_REV,
                    cache_dir=str(MODELLE / "hf" / "hub"))
    # TripoSR fragt ohne Revision ("main") -- auf die gepinnte zeigen lassen
    ref = MODELLE / "hf" / "hub" / "models--facebook--dino-vitb16" / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(DINO_REV)
    print("DINO-Konfiguration vorhanden", flush=True)

    os.environ["U2NET_HOME"] = str(MODELLE / "u2net")
    import rembg
    rembg.new_session("u2net", providers=["CPUExecutionProvider"])   # lädt u2net.onnx mit Prüfsumme
    print("u2net vorhanden", flush=True)
    print("FERTIG", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
