#!/usr/bin/env python3
"""Raster picture -> clean SVG with few shapes (ADR-0152).

Called by the image bridge (scripts/rag/image_server.py, endpoint
/v1/svg/generations) as a subprocess, with the interpreter of the venv
/opt/mnemo-vektor (pillow, numpy, scipy, vtracer; created by
scripts/bilder-einrichten.sh). The bridge itself stays standard-library only.

Usage:  vektorisieren.py [--farben N] < bild.png > bild.svg

Why not trace the picture directly: generated images carry soft gradients and
noise. Traced as they are (tried 2026-12-06), one flat illustration gave ~630
shapes with ragged edges and slivers between colours. So the picture is first
turned into a clean map of flat colour areas:
  1. upscale 2x, median filter     -- smoother curves, no noise
  2. reduce to N colours (k-means) -- one flat area per colour; near-identical
                                      colours are merged (a black-and-white logo
                                      must not keep six shades of white)
  3. drop slivers                  -- areas THINNER than SLIVER_WIDTH or smaller
                                      than MIN_AREA go to their neighbours
  4. smooth outlines               -- per-colour Gaussian vote, rounds jagged edges
  5. trace with vtracer
Why step 3 is by thickness and not by size: the first version dropped every
patch under 40x40 px -- that also filled the counters of letters (the holes in
"e", "o", "g", "B"; owner's feedback 2026-12-06). Counters are small but
compact, the slivers between colours are long but thin.
"""
from __future__ import annotations

import argparse
import io
import sys

import numpy as np
import vtracer
from PIL import Image, ImageFilter
from scipy import ndimage as ndi

# --- Settings (tuned on the "Biergarten" illustration, 2026-12-06) ------------
# Sizes are in pixels of the ORIGINAL picture; the code scales them by UPSCALE.
STANDARD_COLOURS = 14   # 10 lost the sun, 14 kept every element, more adds slivers
UPSCALE = 2
MEDIAN_SIZE = 5         # px at the upscaled size; 7 already rounded letter details
SLIVER_WIDTH = 8        # px; thinner areas are seams between colours, not shapes
MIN_AREA = 20           # px²; tinier blobs are noise (a letter counter is ~50 px² and up)
SMOOTH_SIGMA = 1.25     # px; 2 already closed the narrow slits of a script "B"
SPECKLE = 4             # vtracer's own speck filter: only true leftovers
CORNER_THRESHOLD = 90   # degrees; higher = rounder curves (script lettering)
MERGE_DISTANCE = 24     # RGB distance; closer colour centres are one colour
KMEANS_ROUNDS = 15
SAMPLE_STEP = 37        # every 37th pixel (~190k of 7M) is plenty to find the colours
CHUNK = 500_000         # pixels per distance computation (~100 MB RAM at 14 colours)


# --- Colour reduction ----------------------------------------------------------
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


def merge_close(centres: np.ndarray, sample: np.ndarray) -> np.ndarray:
    """Merge centres closer than MERGE_DISTANCE, most frequent colour first.
    2026-12-06: k-means always returns k colours -- on a black logo on white it
    split the white into six shades a few RGB steps apart, finely interleaved.
    drop_slivers then took them all for slivers and filled the background
    with black."""
    counts = np.bincount(nearest(sample, centres), minlength=len(centres))
    kept: list[np.ndarray] = []
    for j in np.argsort(-counts):
        if all(np.linalg.norm(centres[j] - c) >= MERGE_DISTANCE for c in kept):
            kept.append(centres[j])
    return np.array(kept)


# --- Clean-up of the colour map ------------------------------------------------
def drop_slivers(labels: np.ndarray, colours: int) -> np.ndarray:
    """Give thin or tiny areas to the nearest remaining area (step 3)."""
    keep = np.ones(labels.shape, dtype=bool)
    min_half_width = SLIVER_WIDTH * UPSCALE / 2   # distance transform = half the width
    min_area = MIN_AREA * UPSCALE * UPSCALE
    for colour in range(colours):
        mask = labels == colour
        areas, count = ndi.label(mask)
        if not count:
            continue
        index = np.arange(1, count + 1)
        half_width = ndi.maximum(ndi.distance_transform_edt(mask), areas, index)
        size = ndi.sum(mask, areas, index)
        bad = index[(half_width < min_half_width) | (size < min_area)]
        keep &= ~np.isin(areas, bad)
    rows, cols = ndi.distance_transform_edt(~keep, return_distances=False, return_indices=True)
    return labels[rows, cols]


def smooth_outlines(labels: np.ndarray, colours: int) -> np.ndarray:
    """Each pixel takes the colour with the most Gaussian-weighted votes around it (step 4).
    Done colour by colour with a running maximum: a stack of 14 float layers
    of 7M pixels would need ~400 MB."""
    best = np.full(labels.shape, -1.0, dtype=np.float32)
    out = labels.copy()
    for colour in range(colours):
        mask = labels == colour
        if not mask.any():
            continue
        votes = ndi.gaussian_filter(mask.astype(np.float32), SMOOTH_SIGMA * UPSCALE)
        better = votes > best
        best[better] = votes[better]
        out[better] = colour
    return out


def flatten(img: Image.Image, colours: int) -> Image.Image:
    """Steps 1-4: a picture of at most `colours` clean, flat colour areas."""
    img = img.convert("RGB")
    img = img.resize((img.width * UPSCALE, img.height * UPSCALE), Image.LANCZOS)
    img = img.filter(ImageFilter.MedianFilter(MEDIAN_SIZE))
    pixels = np.asarray(img).reshape(-1, 3).astype(np.float32)
    sample = pixels[::SAMPLE_STEP]
    centres = merge_close(kmeans(sample, colours), sample)
    labels = nearest(pixels, centres).reshape(img.height, img.width)
    labels = smooth_outlines(drop_slivers(labels, len(centres)), len(centres))
    return Image.fromarray(centres.round().astype(np.uint8)[labels])


# --- Tracing -------------------------------------------------------------------
def trace(img: Image.Image) -> str:
    """Step 5: SVG text, displayed at the original size via viewBox."""
    buf = io.BytesIO()
    img.save(buf, "PNG")
    config = vtracer.Config(filter_speckle=SPECKLE, color_precision=8, layer_difference=1,
                            corner_threshold=CORNER_THRESHOLD, length_threshold=6.0,
                            splice_threshold=45, path_precision=1)
    svg = config.convert_bytes(buf.getvalue(), "png")
    # vtracer writes the traced (upscaled) size; the viewBox keeps those
    # coordinates while width/height show -- and scale -- the original size.
    start = svg.index("<svg")
    end = svg.index(">", start)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {img.width} {img.height}" '
            f'width="{img.width // UPSCALE}" height="{img.height // UPSCALE}">')
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + head + svg[end + 1:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--farben", type=int, default=STANDARD_COLOURS, help="number of colours (4-32)")
    args = parser.parse_args()
    img = Image.open(io.BytesIO(sys.stdin.buffer.read()))
    sys.stdout.write(trace(flatten(img, max(4, min(args.farben, 32)))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
