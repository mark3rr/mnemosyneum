#!/usr/bin/env python3
"""The start film of Mnemo-Boy: an old television comes on, a home computer remembers who it is.

Its sound is the start sound of the Mnemo-Terminal and Mnemo-Voice, so all three belong together.
    python3 startfilm.py <film.mp4>
Needs Pillow, numpy, ffmpeg and rsvg-convert. 320 x 240, H.264, as the start films of Recalbox are.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import pixel as p

HIER = Path(__file__).resolve().parent
TON = HIER.parent / "mnemo-terminal" / "sd-card" / "startton.wav"
BILDER = 25                                    # per second
TON_AB = .45                                   # the tube needs a moment before the drive starts
ENDE = 6.2
# What the computer writes: (second, line, colour). Timed to the drive, the chip and the modem.
ZEILEN = [
    (.55, "MNEMO-BOY  BIOS 19.84", "cyan"), (.80, "BASIERT AUF MNEMOSYNEUM", "grau"), (1.05, "SPEICHER  512 MB  OK", "hell"),
    (1.35, "PIXEL 76800  OK", "hell"), (1.60, "ERINNERUNGEN  SUCHE ...", "gelb"), (2.05, "NEUROMODEM  PIEP KRRR", "violett"), (3.00, "VERBUNDEN.", "gruen"),
]
LOGO_AB = 3.25                                 # the logo falls with the two tones "connected"
_SECHSECK = [(32, 7), (53.6, 19.5), (53.6, 44.5), (32, 57), (10.4, 44.5), (10.4, 19.5)]


def logo(groesse=48):
    """The Mnemosyneum mark, reduced to coarse dots."""
    f = p.FARBEN
    ecken = " ".join(f"{x},{y}" for x, y in _SECHSECK)
    return p.rand(p.auf_palette(p.svg(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="4 0 56 64" shape-rendering="crispEdges"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{f["cyan"]}"/><stop offset="1" stop-color="{f["violett"]}"/></linearGradient></defs>'
        f'<polygon points="{ecken}" fill="{f["tief"]}" stroke="url(#g)" stroke-width="4"/>'
        f'<path d="M21 42V23l11 12 11-12v19" fill="none" stroke="url(#g)" stroke-width="3.600"/></svg>', groesse, round(groesse * 64 / 56))))


def buchstaben(wort, groesse=16):
    b = Image.new("RGBA", (len(wort) * groesse + 8, groesse + 6))
    p.text(b, (4, 3), wort, "hell", groesse, "violett2")
    return b


def bild(t, w, marke, wort, stadt):
    """The picture at second t, still without the tube."""
    b = Image.new("RGBA", (320, 240), (*p.RGB["nacht"], 255))
    if t < LOGO_AB:
        y = 26
        for ab, zeile, farbe in ZEILEN:
            if t >= ab:
                p.text(b, (22, y), zeile[:int((t - ab) * 70) + 1], farbe)
                y += 18
        if int(t * 5) % 2 == 0:
            ImageDraw.Draw(b).rectangle((22, y, 29, y + 7), fill=p.RGB["cyan"])
        if t > LOGO_AB - .22:                  # shortly before the change the picture tears apart
            a = np.array(b)
            for _ in range(16):
                oben, dicke = int(w.integers(0, 230)), int(w.integers(2, 12))
                a[oben:oben + dicke] = np.roll(a[oben:oben + dicke], int(w.integers(-90, 90)), 1)
            b = Image.fromarray(a)
        return b
    s = t - LOGO_AB
    b.alpha_composite(stadt)
    ruhig = max(0, 1 - s / 1.1)                # the damage heals
    oben = round(np.interp(s, (0, .55), (-110, 46)) / 2) * 2
    schaden = ruhig > .02 or .0 < (s - 1.9) < .16
    m = p.glitch(marke, w, .5 + 2.5 * ruhig, 3 + round(9 * ruhig)) if schaden else marke
    m = p.gross(m)
    b.alpha_composite(m, (160 - m.width // 2, max(0, oben)), (0, max(0, -oben)))
    if s > .5:
        q = p.glitch(wort, w, .4 + 2 * ruhig, 4 + round(14 * ruhig)) if schaden else wort
        b.alpha_composite(Image.new("RGBA", (320, 26), (*p.RGB["nacht"], 210)), (0, 164))
        b.alpha_composite(q, (160 - q.width // 2, 166))
    if s > 1.2:
        p.text(b, (160, 196), "WIR ERINNERN UNS"[:int((s - 1.2) * 26)], "cyan", mitte=True)
    return b


def fernseher(b, t, glas):
    """Light, glass, a rolling bright bar, and the picture opening and closing like a tube."""
    a = np.array(p.leuchten(b, .6)).astype(float)
    y, x = np.mgrid[0:240, 0:320].astype(float)
    nx, ny = (x - 159.5) / 160, (y - 119.5) / 120
    quer, hoch = 1.0, 1.0
    if t < .42:                                # on: a dot, a line, a picture
        quer, hoch = np.interp(t, (0, .16), (.01, 1)), np.interp(t, (.14, .40), (.008, 1))
    elif t > ENDE - .30:
        quer, hoch = np.interp(t, (ENDE - .14, ENDE), (1, .01)), np.interp(t, (ENDE - .30, ENDE - .12), (1, .008))
    # No curvature: bent lines would break the 8 dot letters. The round corners do the trick.
    qx, qy = nx / quer * 160 + 159.5, ny / hoch * 120 + 119.5
    drin = (qx >= 0) & (qx <= 319) & (qy >= 0) & (qy <= 239)
    aus = a[np.clip(qy.round(), 0, 239).astype(int), np.clip(qx.round(), 0, 319).astype(int)] * drin[..., None]
    if hoch < 1:                               # the smaller the picture, the brighter it glows
        aus = np.where(drin[..., None], np.clip(aus + 255 * (1 - hoch) ** .5, 0, 255), 0)
    aus *= (1 + .07 * np.exp(-(((y - (t * 95) % 300) / 16) ** 2)))[..., None]
    fertig = Image.fromarray(np.clip(aus, 0, 255).astype(np.uint8)).convert("RGBA")
    fertig.alpha_composite(glas)
    return fertig.convert("RGB")


def film(ziel, mal=1):
    import bauen                               # the city of the theme is the background
    w = np.random.default_rng(7)
    marke, wort, glas = logo(), buchstaben("MNEMOSYNEUM"), p.roehrenglas()
    stadt = p.gross(bauen.szene("stadt"))
    befehl = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{320 * mal}x{240 * mal}", "-r", str(BILDER), "-i", "-",
              "-i", str(TON), "-filter_complex", f"[1:a]adelay={int(TON_AB * 1000)}:all=1,apad,atrim=0:{ENDE},aresample=44100[a]", "-map", "0:v", "-map", "[a]",
              "-c:v", "libx264", "-profile:v", "baseline", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-map_metadata", "-1", "-movflags", "+faststart", str(ziel)]
    lauf = subprocess.Popen(befehl, stdin=subprocess.PIPE)
    for i in range(round(ENDE * BILDER)):
        t = i / BILDER
        b = fernseher(bild(t, w, marke, wort, stadt), t, glas)
        lauf.stdin.write((p.gross(b, mal) if mal > 1 else b).tobytes())
    lauf.stdin.close()
    if lauf.wait():
        raise SystemExit("ffmpeg failed")


if __name__ == "__main__":
    film(sys.argv[1])
