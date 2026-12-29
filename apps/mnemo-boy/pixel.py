"""Pixel drawing for Mnemo-Boy: few colours, coarse pixels, dithering, and pictures that fall apart.

Everything is drawn on a small canvas and doubled at the end, so one picture dot covers 2 x 2 dots
of the 320 x 240 screen. The palette is the one of the Mnemosyneum dashboard, reduced to 16 colours.
Needs Pillow, numpy and rsvg-convert.
"""
import io
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HIER = Path(__file__).resolve().parent
FARBEN = {
    "nacht": "#060912", "tief": "#10192b", "tafel": "#1c2947", "linie": "#36497a", "grau": "#8898b6", "hell": "#f2f5ff",
    "cyan": "#67e4ff", "cyan2": "#2a8fb8", "cyan3": "#14506e", "violett": "#b59aff", "violett2": "#6d4fc4", "violett3": "#38246e",
    "glut": "#ffae82", "rosa": "#ff5f8f", "gelb": "#ffcd75", "gruen": "#73e8b3",
}
RGB = {n: tuple(int(f[i:i + 2], 16) for i in (1, 3, 5)) for n, f in FARBEN.items()}
_PALETTE = np.array(list(RGB.values()), dtype=int)
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + 1 / 32


def schrift(groesse=8):
    """The pixel font is only sharp in multiples of 8."""
    return ImageFont.truetype(str(HIER / "schrift" / "PressStart2P.ttf"), groesse)


def text(bild, xy, inhalt, farbe="hell", groesse=8, schatten=None, mitte=False):
    d = ImageDraw.Draw(bild)
    d.fontmode = "1"                       # no smoothing
    f = schrift(groesse)
    x, y = xy
    if mitte:
        x -= int(d.textlength(inhalt, font=f)) // 2
    if schatten:
        d.text((x + groesse // 8, y + groesse // 8), inhalt, font=f, fill=RGB[schatten])
    d.text((x, y), inhalt, font=f, fill=RGB[farbe])


def verlauf(breite, hoehe, stufen):
    """Vertical gradient over the named colours, mixed dot by dot (Bayer) like on old machines."""
    ziel = np.zeros((hoehe, breite, 3), dtype=np.uint8)
    muster = np.tile(BAYER, (hoehe // 4 + 1, breite // 4 + 1))[:hoehe, :breite]
    for y in range(hoehe):
        lage = y / max(1, hoehe - 1) * (len(stufen) - 1)
        i = min(int(lage), len(stufen) - 2)
        oben, unten = RGB[stufen[i]], RGB[stufen[i + 1]]
        ziel[y] = np.where((muster[y] < lage - i)[:, None], unten, oben)
    return Image.fromarray(ziel).convert("RGBA")


def auf_palette(bild):
    """Nearest palette colour for every dot; half transparent dots become solid or vanish."""
    a = np.array(bild.convert("RGBA")).astype(int)
    abstand = ((a[:, :, None, :3] - _PALETTE[None, None]) ** 2).sum(-1)
    aus = np.zeros(a.shape, dtype=np.uint8)
    aus[..., :3] = _PALETTE[abstand.argmin(-1)]
    aus[..., 3] = np.where(a[..., 3] > 110, 255, 0)
    return Image.fromarray(aus)


def svg(quelle, breite, hoehe):
    png = subprocess.run(["rsvg-convert", "-w", str(breite), "-h", str(hoehe)], input=quelle.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def gross(bild, mal=2):
    return bild.resize((bild.width * mal, bild.height * mal), Image.NEAREST)


def rand(bild, farbe="nacht"):
    """A dark outline of one dot, so that a sprite stands out from any background."""
    a = np.array(bild)
    voll = a[..., 3] > 0
    um = np.zeros_like(voll)
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        um |= np.roll(voll, (dy, dx), (0, 1))
    a[um & ~voll] = (*RGB[farbe], 255)
    return Image.fromarray(a)


def glitch(bild, zufall, staerke=1.0, weite=5):
    """A damaged memory: some bands slip sideways, red and cyan ghosts part, single dots drop out.

    ``zufall`` is a numpy generator; the same seed gives the same damage."""
    a = np.array(bild)
    h, b = a.shape[:2]
    voll = a[..., 3] > 0
    aus = np.zeros_like(a)
    versatz = np.zeros(h, dtype=int)
    for _ in range(max(1, round(h / 14 * staerke))):
        oben, dicke = int(zufall.integers(0, h)), int(zufall.integers(1, 5))
        versatz[oben:oben + dicke] = zufall.integers(-weite, weite + 1)
    for y in range(h):
        v, spalt = versatz[y], 1 if versatz[y] == 0 else 2
        for farbe, dx in (("rosa", v - spalt), ("cyan", v + spalt)):
            m = np.roll(voll[y], dx)
            aus[y][m] = (*RGB[farbe], 255)
        zeile, m = np.roll(a[y], v, 0), np.roll(voll[y], v)
        aus[y][m] = zeile[m]
    for _ in range(round(b * h / 700 * staerke)):       # lost blocks
        x, y = int(zufall.integers(0, b - 4)), int(zufall.integers(0, h - 1))
        stueck = aus[y:y + 1, x:x + int(zufall.integers(2, 5))]
        if stueck[..., 3].any():
            stueck[:] = (*RGB[str(zufall.choice(["cyan", "rosa", "gelb", "nacht"]))], 255)
    return Image.fromarray(aus)


# --- The tube: how an old television shows it ---------------------------------------------

def leuchten(bild, staerke=.45):
    """Bright dots spill light onto their neighbours."""
    a = np.array(bild.convert("RGB")).astype(float)
    schein = np.array(Image.fromarray(np.clip(a * 1.3 - 70, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.6))).astype(float)
    return Image.fromarray(np.clip(a + schein * staerke, 0, 255).astype(np.uint8))


def roehrenglas(breite=320, hoehe=240):
    """Transparent picture for the very top: dark lines, darker edges, round corners, a reflection."""
    y, x = np.mgrid[0:hoehe, 0:breite].astype(float)
    nx, ny = (x + .5) / breite * 2 - 1, (y + .5) / hoehe * 2 - 1
    dunkel = np.where(y % 2 == 1, .30, 0.0)                              # the gaps between the lines
    dunkel = 1 - (1 - dunkel) * (1 - np.clip((nx ** 2 + ny ** 2 - .75) * .42, 0, .6))
    radius = 16                                                           # corners of the glass
    ex, ey = np.maximum(np.abs(x + .5 - breite / 2) - (breite / 2 - radius), 0), np.maximum(np.abs(y + .5 - hoehe / 2) - (hoehe / 2 - radius), 0)
    dunkel = np.maximum(dunkel, np.clip(np.hypot(ex, ey) - radius + 1, 0, 1))
    glanz = np.clip(1 - np.hypot((nx + .62) * 1.5, (ny + .78) * 3.2), 0, 1) ** 2 * .13
    alpha = np.maximum(dunkel, glanz)
    farbe = np.where((glanz > dunkel)[..., None], 255, 0) * np.ones(3)
    return Image.fromarray(np.dstack([farbe, alpha * 255]).astype(np.uint8), "RGBA")
