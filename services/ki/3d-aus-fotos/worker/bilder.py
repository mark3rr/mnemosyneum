# =============================================================================
# Mnemosyneum -- 3D from photos: read uploaded photos safely (ADR-0119)
# -----------------------------------------------------------------------------
# File    : services/ki/3d-aus-fotos/worker/bilder.py
# Called by: schnell.py and genau.py (in the container)
#
# Why here and not in the Job API: foreign files are only decoded in the
# isolated container (no network, no root, only its own folder).
# Image libraries are a classic attack target -- if something goes wrong while
# decoding, it stays in the container. The Job API only checks
# size and file signature (JPEG/PNG/WebP) beforehand.
#
# Intentional side effect: the photos are rewritten as fresh JPEGs WITHOUT
# metadata (no GPS location, no camera serial number in
# intermediate files); the EXIF orientation is applied first.
# =============================================================================
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

# Protection against "decompression bombs" (tiny file, huge image):
# 60 megapixels are enough for any phone camera.
Image.MAX_IMAGE_PIXELS = 60_000_000


class BildFehler(Exception):
    def __init__(self, text: str):
        super().__init__(text)
        self.nutzer_meldung = text


def einlesen(fotos: list[Path], ziel: Path, max_seite: int, auftrag=None) -> list[Path]:
    """Check, rotate, scale down photos and store them as JPEG without metadata.
    Returns the list of clean files (ziel/0001.jpg, …)."""
    ziel.mkdir(parents=True, exist_ok=True)
    sauber = []
    for i, quelle in enumerate(fotos, 1):
        if auftrag:
            auftrag.pruefe_abbruch()
        try:
            with Image.open(quelle) as bild:
                bild.verify()                 # check the structure (fast)
            with Image.open(quelle) as bild:  # verify() consumes the object
                bild = ImageOps.exif_transpose(bild).convert("RGB")
                bild.thumbnail((max_seite, max_seite), Image.LANCZOS)
                datei = ziel / f"{i:04d}.jpg"
                bild.save(datei, "JPEG", quality=92)   # without exif= -> no metadata
                sauber.append(datei)
        except Image.DecompressionBombError as exc:
            raise BildFehler(f"Foto {i} ist zu groß (über 60 Megapixel).") from exc
        except Exception as exc:  # noqa: BLE001 -- broken/foreign formats
            raise BildFehler(f"Foto {i} ist kein lesbares Bild (JPEG, PNG oder WebP).") from exc
    if not sauber:
        raise BildFehler("Keine Fotos im Auftrag.")
    return sauber
