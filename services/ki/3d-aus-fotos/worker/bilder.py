# =============================================================================
# Mnemosyneum -- 3D aus Fotos: hochgeladene Fotos sicher einlesen (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : services/ki/3d-aus-fotos/worker/bilder.py
# Aufruf  : von schnell.py und genau.py (im Container)
#
# Warum hier und nicht in der Job-API: Fremde Dateien werden erst im
# abgeschotteten Container (kein Netz, kein root, nur der eigene Ordner)
# dekodiert. Bildbibliotheken sind ein klassisches Angriffsziel -- geht beim
# Dekodieren etwas schief, bleibt es im Container. Die Job-API prüft vorher
# nur Größe und Dateikennung (JPEG/PNG/WebP).
#
# Nebeneffekt mit Absicht: Die Fotos werden als frische JPEGs OHNE
# Metadaten neu geschrieben (kein GPS-Ort, keine Kamera-Seriennummer in
# Zwischendateien); die Ausrichtung aus EXIF wird vorher angewendet.
# =============================================================================
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

# Schutz vor "Dekompressionsbomben" (winzige Datei, riesiges Bild):
# 60 Megapixel reichen für jede Handykamera.
Image.MAX_IMAGE_PIXELS = 60_000_000


class BildFehler(Exception):
    def __init__(self, text: str):
        super().__init__(text)
        self.nutzer_meldung = text


def einlesen(fotos: list[Path], ziel: Path, max_seite: int, auftrag=None) -> list[Path]:
    """Fotos prüfen, drehen, verkleinern und metadatenfrei als JPEG ablegen.
    Liefert die Liste der sauberen Dateien (ziel/0001.jpg, …)."""
    ziel.mkdir(parents=True, exist_ok=True)
    sauber = []
    for i, quelle in enumerate(fotos, 1):
        if auftrag:
            auftrag.pruefe_abbruch()
        try:
            with Image.open(quelle) as bild:
                bild.verify()                 # Struktur prüfen (schnell)
            with Image.open(quelle) as bild:  # verify() verbraucht das Objekt
                bild = ImageOps.exif_transpose(bild).convert("RGB")
                bild.thumbnail((max_seite, max_seite), Image.LANCZOS)
                datei = ziel / f"{i:04d}.jpg"
                bild.save(datei, "JPEG", quality=92)   # ohne exif= -> keine Metadaten
                sauber.append(datei)
        except Image.DecompressionBombError as exc:
            raise BildFehler(f"Foto {i} ist zu groß (über 60 Megapixel).") from exc
        except Exception as exc:  # noqa: BLE001 -- defekte/fremde Formate
            raise BildFehler(f"Foto {i} ist kein lesbares Bild (JPEG, PNG oder WebP).") from exc
    if not sauber:
        raise BildFehler("Keine Fotos im Auftrag.")
    return sauber
