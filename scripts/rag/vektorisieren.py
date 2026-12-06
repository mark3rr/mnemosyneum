#!/usr/bin/env python3
"""Raster picture -> clean SVG with few shapes (ADR-0152).

Called by the image bridge (scripts/rag/image_server.py, endpoint
/v1/svg/generations) as a subprocess, with the interpreter of the venv
/opt/mnemo-vektor (pillow, numpy, vtracer; created by scripts/bilder-einrichten.sh).
The bridge itself stays standard-library only.

Usage:  vektorisieren.py [--farben N] < bild.png > bild.svg

Why not trace the picture directly: generated images carry soft gradients and
JPEG-like noise. Traced as they are (tried 2026-12-06), one flat illustration
gave ~630 shapes with ragged edges and slivers between colours. Flattening the
picture first gives ~150 shapes with clean outlines:
  1. upscale 2x       -- smoother curves from the tracer
  2. median filter    -- removes noise, keeps edges
  3. reduce to N colours (k-means)  -- one flat area per colour
  4. mode filter      -- swallows the anti-aliasing seams between areas
  5. trace with vtracer, dropping specks smaller than SPECKLE pixels
"""
from __future__ import annotations

import argparse
import io
import sys

import numpy as np
import vtracer
from PIL import Image, ImageFilter

# --- Settings (tuned on the "Biergarten" flat illustration, 2026-12-06) -------
STANDARD_COLOURS = 14   # 10 lost the sun, 14 kept every element, more adds slivers
UPSCALE = 2
MEDIAN_SIZE = 7         # px at the upscaled size; removes noise without rounding corners
MODE_SIZE = 9           # px; closes the seams the colour reduction leaves at edges
SPECKLE = 40            # px; smaller patches are merged into their surroundings
KMEANS_ROUNDS = 15
SAMPLE_STEP = 37        # every 37th pixel (~190k of 7M) is plenty to find the colours
CHUNK = 500_000         # pixels per distance computation (~100 MB RAM at 14 colours)


def flatten(img: Image.Image, colours: int) -> Image.Image:
    """Steps 1-4: a picture with `colours` flat colour areas."""
    img = img.convert("RGB")
    img = img.resize((img.width * UPSCALE, img.height * UPSCALE), Image.LANCZOS)
    img = img.filter(ImageFilter.MedianFilter(MEDIAN_SIZE))
    pixels = np.asarray(img).reshape(-1, 3).astype(np.float32)
    centres = kmeans(pixels[::SAMPLE_STEP], colours)
    labels = nearest(pixels, centres)
    flat = centres.round().astype(np.uint8)[labels].reshape(img.height, img.width, 3)
    return Image.fromarray(flat).filter(ImageFilter.ModeFilter(MODE_SIZE))


def nearest(pixels: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Index of the closest centre per pixel, in chunks (millions of pixels)."""
    out = np.empty(len(pixels), dtype=np.int32)
    for i in range(0, len(pixels), CHUNK):
        part = pixels[i:i + CHUNK]
        out[i:i + CHUNK] = ((part[:, None, :] - centres[None]) ** 2).sum(-1).argmin(1)
    return out


def kmeans(sample: np.ndarray, k: int) -> np.ndarray:
    """k colour centres: k-means++ start, then Lloyd rounds.
    Pillow's median cut (tried first) merged the two greens of the meadow and
    lost the grass; k-means keeps small but distinct colour groups."""
    rng = np.random.default_rng(0)               # same picture -> same SVG
    centres = [sample[rng.integers(len(sample))]]
    for _ in range(1, k):
        dist = ((sample[:, None, :] - np.array(centres)[None]) ** 2).sum(-1).min(1)
        centres.append(sample[rng.choice(len(sample), p=dist / dist.sum())])
    centres = np.array(centres)
    for _ in range(KMEANS_ROUNDS):
        labels = nearest(sample, centres)
        for j in range(k):
            members = sample[labels == j]
            if len(members):
                centres[j] = members.mean(0)
    return centres


def trace(img: Image.Image) -> str:
    """Step 5: SVG text, scaled back to the original size via viewBox."""
    buf = io.BytesIO()
    img.save(buf, "PNG")
    config = vtracer.Config(filter_speckle=SPECKLE, color_precision=8, layer_difference=1,
                            corner_threshold=70, length_threshold=6.0, splice_threshold=45,
                            path_precision=1)
    svg = config.convert_bytes(buf.getvalue(), "png")
    w, h = img.width // UPSCALE, img.height // UPSCALE
    # vtracer writes width/height of the traced (upscaled) picture; the viewBox
    # keeps those coordinates while the SVG displays -- and scales -- at the original size.
    start = svg.index("<svg")
    end = svg.index(">", start)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {img.width} {img.height}" '
            f'width="{w}" height="{h}">')
    return svg[:start].split("?>")[0] + "?>\n" + head + svg[end + 1:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--farben", type=int, default=STANDARD_COLOURS, help="number of colours (4-32)")
    args = parser.parse_args()
    img = Image.open(io.BytesIO(sys.stdin.buffer.read()))
    sys.stdout.write(trace(flatten(img, max(4, min(args.farben, 32)))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
