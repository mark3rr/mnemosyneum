#!/usr/bin/env python3
"""Shows the finished theme without a Recalbox: puts its pictures together as theme.xml places them.

A stand-in for the eyes, not a test of the frontend: it knows only the elements this theme uses.
    python3 vorschau.py <folder of bauen.py> <picture.png>
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

import pixel as p


class Theme:
    def __init__(self, ordner):
        self.ordner = Path(ordner) / "themes" / "mnemo-boy"
        self.wurzel = ET.parse(self.ordner / "theme.xml").getroot()

    def elemente(self, sicht):
        """name -> properties of a view, later blocks add to earlier ones as in the frontend."""
        aus = {}
        for v in self.wurzel.iter("view"):
            if sicht not in [n.strip() for n in v.get("name").split(",")]:
                continue
            for e in v:
                for name in e.get("name").split(","):
                    aus.setdefault(name.strip(), {}).update({k.tag: (k.text or "").strip() for k in e})
        return aus

    def bild(self, ziel, e, system, pfad=None):
        """One picture element at its place."""
        b = Image.open(self.ordner / (pfad or e["path"]).replace("$system", system)).convert("RGBA")
        zahl = lambda k, d: [float(x) for x in e.get(k, d).split()]
        (px, py), (ox, oy) = zahl("pos", "0 0"), zahl("origin", "0 0")
        if "size" in e:
            b = b.resize([round(s * m) for s, m in zip(zahl("size", ""), ziel.size)], Image.NEAREST)
        elif "maxSize" in e:
            mx, my = (s * m for s, m in zip(zahl("maxSize", ""), ziel.size))
            f = min(mx / b.width, my / b.height)
            b = b.resize((round(b.width * f), round(b.height * f)), Image.NEAREST)
        ziel.alpha_composite(b, (max(0, round(px * ziel.width - ox * b.width)), max(0, round(py * ziel.height - oy * b.height))))


HILFE = {"system": "+ WAHL  A OK  START MENÜ", "detailed": "+ WAHL  A START  B ZURÜCK"}


def systemwahl(t, systeme, i, anzahl):
    """The system selection with entry i of ``systeme``."""
    e, b, s = t.elemente("system"), Image.new("RGBA", (320, 240)), systeme[i % len(systeme)]
    t.bild(b, e["background"], s)
    k = e["systemcarousel"]
    cy, hoch = float(k["pos"].split()[1]) * 240, float(k["size"].split()[1]) * 240
    b.alpha_composite(Image.new("RGBA", (320, round(hoch)), (*p.RGB["nacht"], 204)), (0, round(cy - hoch / 2)))
    for n in range(-2, 3):
        klein = Image.open(t.ordner / e["logo"]["path"].replace("$system", systeme[(i + n) % len(systeme)]))
        if n:
            klein.putalpha(klein.getchannel("A").point(lambda a: a // 2))
        b.alpha_composite(klein, (round(160 + n * 64 - klein.width / 2), round(cy - klein.height / 2)))
    t.bild(b, e["auswahl"], s)
    p.text(b, (160, round(float(e["systemInfo"]["pos"].split()[1]) * 240) + 2), f"{anzahl} SPIELE", "gelb", mitte=True)
    p.text(b, (6, 227), HILFE["system"], "grau")
    t.bild(b, e["roehre"], s)
    return b


def liste(t, system, spiele, i, daten=(), bild=None):
    """The list of games with entry i selected."""
    e, b = t.elemente("detailed"), Image.new("RGBA", (320, 240))
    t.bild(b, e["background"], system)
    t.bild(b, e["logo"], system)
    x, y = (float(v) * m for v, m in zip(e["gamelist"]["pos"].split(), (320, 240)))
    for n, name in enumerate(spiele[:10]):
        if n == i:
            b.paste(p.RGB["cyan"], (round(x), round(y + n * 16), round(x + 178), round(y + n * 16 + 16)))
        p.text(b, (round(x) + 4, round(y + n * 16) + 4), name.upper()[:21], "nacht" if n == i else "hell")
    if bild is not None:
        b.paste(bild, (round(.796 * 320 - bild.width / 2), round(.367 * 240 - bild.height / 2)))
    for feld, wert in zip(("md_developer", "md_genre", "md_players"), daten):
        fx, fy = (float(v) * m for v, m in zip(e[feld]["pos"].split(), (320, 240)))
        p.text(b, (round(fx), round(fy)), wert.upper()[:14], "grau")
    p.text(b, (6, 227), HILFE["detailed"], "grau")
    t.bild(b, e["roehre"], system)
    return b


if __name__ == "__main__":
    t = Theme(sys.argv[1])
    reihe = ["gb", "gba", "snes", "megadrive", "amiga600", "c64", "fbneo", "tic80", "favorites"]
    bilder = [systemwahl(t, reihe, i, 12) for i in (0, 2, 4, 5, 6)]
    # Free games that exist, so that nothing here looks like a pirated collection.
    frei = ["Tobu Tobu Girl", "Libbet", "uCity", "Adjustris", "Dangan GB", "Infinitron"]
    bilder.append(liste(t, "gb", frei, 0, ("Tangram Games", "Plattform", "1 Spieler")))
    blatt = Image.new("RGB", (3 * 648, 2 * 488), (30, 30, 34))
    for n, b in enumerate(bilder):
        blatt.paste(p.gross(b.convert("RGB")), (n % 3 * 648 + 4, n // 3 * 488 + 4))
    blatt.save(sys.argv[2])
