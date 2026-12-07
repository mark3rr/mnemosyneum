#!/usr/bin/env python3
"""Mnemosyneum logo as ASCII art for the Mac app's run window (ADR-0172).

Usage:  python3 tools/logo-ascii.py [spalten] > Design/logo-ascii.txt
        (default 48 columns; needs Pillow)

Draws the same geometry as the favicon (services/system/mnemo-tools/dashboard/
favicon.svg: hexagon, "M", three nodes) on a large canvas and samples it per
character cell. Terminal/monospace cells are about twice as high as wide, so
the canvas is sampled with half as many rows as columns. Characters by
coverage: light strokes get thin characters, the nodes get "@" -- the app and
the web draft colour each character along the cyan -> violet gradient and let
a brightness wave run through it.
"""
import sys
from PIL import Image, ImageDraw

SPALTEN = int(sys.argv[1]) if len(sys.argv) > 1 else 48
ZEILEN = SPALTEN // 2                # cell aspect ~1:2
GROESSE = 640                        # canvas pixels (favicon units x 10)
F = GROESSE / 64                     # favicon viewBox is 64x64
ZEICHEN = " .:-=+*#%"                # by coverage, thin to full


def p(x, y):
    return (x * F, y * F)


bild = Image.new("L", (GROESSE, GROESSE), 0)
z = ImageDraw.Draw(bild)
sechseck = [p(32, 7), p(53.6, 19.5), p(53.6, 44.5), p(32, 57), p(10.4, 44.5), p(10.4, 19.5), p(32, 7)]
z.line(sechseck, fill=255, width=int(3.6 * F), joint="curve")
z.line([p(21, 42), p(21, 23), p(32, 35), p(43, 23), p(43, 42)], fill=255, width=int(4.8 * F), joint="curve")
for cx, cy in ((32, 7), (53.6, 44.5), (10.4, 44.5)):
    r = 3.6 * F
    z.ellipse([cx * F - r, cy * F - r, cx * F + r, cy * F + r], fill=255)
knoten = [(32, 7), (53.6, 44.5), (10.4, 44.5)]

zw, zh = GROESSE / SPALTEN, GROESSE / ZEILEN
for zeile in range(ZEILEN):
    out = []
    for spalte in range(SPALTEN):
        box = (int(spalte * zw), int(zeile * zh), int((spalte + 1) * zw), int((zeile + 1) * zh))
        abdeckung = sum(bild.crop(box).getdata()) / (255 * (box[2] - box[0]) * (box[3] - box[1]))
        mx, my = (spalte + .5) * zw / F, (zeile + .5) * zh / F
        if abdeckung > .3 and any((mx - kx) ** 2 + (my - ky) ** 2 < 4.2 ** 2 for kx, ky in knoten):
            out.append("@")          # the three nodes pulse on their own
        else:
            out.append(ZEICHEN[min(len(ZEICHEN) - 1, int(abdeckung * len(ZEICHEN) * 1.4))])
    print("".join(out).rstrip())
