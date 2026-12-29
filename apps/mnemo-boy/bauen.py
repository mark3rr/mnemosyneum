#!/usr/bin/env python3
"""Builds the Mnemo-Boy theme for Recalbox: retro, pixelated, a little broken, on an old tube.

Made for the 320 x 240 screen of a Retroflag GPi Case with a Pi Zero W, so everything is a small,
ready-made picture and nothing has to be animated or scaled on the slow device.
    python3 bauen.py [folder]             default: ausgabe/ next to this file
    python3 bauen.py --alles [folder]     also the music and the start film
    python3 bauen.py --deutsch ...        German names for favourites and the like
    python3 bauen.py --kacheln <folder>   only the sprites for the dashboard page
Result: <folder>/themes/mnemo-boy, to be copied to the share of the Recalbox.
Needs Pillow, numpy and rsvg-convert. Systems: systeme.json (names as Recalbox knows them).
"""
import json
import re
import shutil
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import pixel as p
import zeichnungen as z

HIER = Path(__file__).resolve().parent
B, H = 160, 120                               # half the screen; doubled when saved
# Kind of system -> (body, outline) of its sprite and the scene behind it.
ARTEN = {
    "handheld": ("violett2", "violett", "stadt"), "console": ("cyan2", "cyan", "stadt"), "computer": ("grau", "hell", "copper"),
    "arcade": ("rosa", "glut", "sonne"), "fantasy": ("violett2", "violett", "sonne"), "spiel": ("cyan2", "cyan", "sonne"),
}
# Type numbers of the Recalbox interface.
TYP = {1: "arcade", 2: "console", 3: "handheld", 4: "computer", 5: "fantasy", 6: "spiel", 7: "spiel", 8: "spiel", 9: "arcade"}
LINIEN_OFFEN = {"treppe", "ziel"}             # their first part is a line and must not be filled
KURZ = {                                      # folder -> name that is easier to read in pixel letters
    "nes": "NES", "snes": "SUPER NINTENDO", "mastersystem": "MASTER SYSTEM", "megadrive": "MEGA DRIVE", "gamegear": "GAME GEAR",
    "amstradcpc": "AMSTRAD CPC", "zxspectrum": "ZX SPECTRUM", "wonderswan": "WONDER SWAN", "wonderswancolor": "WONDER SWAN COLOR", "pc": "DOS",
    "oric": "ORIC ATMOS", "dragon": "DRAGON 32", "odyssey2": "ODYSSEY 2", "sg1000": "SEGA SG-1000", "ti994a": "TEXAS TI-99/4A", "msx1": "MSX", "msx2": "MSX 2",
    "msxturbor": "MSX TURBO R", "videopacplus": "VIDEOPAC G7400", "pcv2": "POCKET CHALLENGE", "fba": "FINALBURN ALPHA", "auto-strategy4x": "4X STRATEGY", "auto-sportfight": "FIGHTING SPORT",
}
DEUTSCH = {                                   # with --deutsch
    "favorites": "LIEBLINGE", "auto-lastplayed": "ZULETZT GESPIELT", "auto-allgames": "ALLE SPIELE", "auto-multiplayer": "MEHRSPIELER", "imageviewer": "BILDER",
    "arcade": "SPIELHALLE", "auto-puzzleandlogic": "RÄTSEL", "auto-adventure": "ABENTEUER", "auto-sports": "SPORT", "auto-strategy": "STRATEGIE", "auto-educative": "LERNSPIELE",
}


def zufall(name):
    """The same damage for the same system in every build."""
    return np.random.default_rng(zlib.crc32(name.encode()))


# --- Sprites -------------------------------------------------------------------------

def sprite(bild, art, breite, hoehe):
    """A line drawing as a filled sprite: body, screens dark cyan, buttons pink."""
    f, (koerper, umriss, _) = p.FARBEN, ARTEN[art]
    knopf = ("gelb", "hell") if art == "arcade" else ("rosa", "glut")
    aus = []
    for i, teil in enumerate(re.findall(r"<g .*?</g>|<[a-z]+ [^>]*/>", z.BILDER[bild])):
        if teil.startswith("<g"):
            innen, strich = "hell", "hell"
        elif i == 0 and bild not in LINIEN_OFFEN:
            innen, strich = koerper, umriss
        elif teil.startswith("<rect"):
            innen, strich = "cyan3", "cyan"
        elif teil.startswith(("<circle", "<ellipse")):
            innen, strich = knopf
        else:
            innen, strich = None, "nacht" if art in ("computer", "console") else "cyan"
        aus.append(f'<g fill="{f[innen] if innen else "none"}" stroke="{f[strich]}">{teil}</g>')
    quelle = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 72" shape-rendering="crispEdges" stroke-width="{1.6 * 64 / breite:.2f}">'
              + "".join(aus) + "</svg>")
    return p.rand(p.auf_palette(p.svg(quelle, breite, hoehe)))


# --- Scenes behind them ----------------------------------------------------------------

def sterne(bild, wuerfel, anzahl, bis):
    for _ in range(anzahl):
        x, y = int(wuerfel.integers(0, B)), int(wuerfel.integers(8, bis))
        bild.putpixel((x, y), (*p.RGB[str(wuerfel.choice(["grau", "linie", "hell", "cyan2"]))], 255))


def boden(bild, ab, farbe):
    """The floor of every eighties future: a grid that runs towards the horizon."""
    d = ImageDraw.Draw(bild)
    d.rectangle((0, ab, B, H), fill=p.RGB["nacht"])
    d.line((0, ab, B, ab), fill=p.RGB["cyan"])
    for i in range(1, 9):
        y = ab + round((H - ab) * (i / 8) ** 2)
        d.line((0, y, B, y), fill=p.RGB[farbe])
    for x in range(-14, 15):
        d.line((B // 2 + x * 7, ab + 1, B // 2 + x * 38, H), fill=p.RGB[farbe])


def szene(name):
    w = zufall("szene-" + name)
    if name == "stadt":                       # a city of memory at night, windows are memories
        bild = p.verlauf(B, H, ["nacht", "nacht", "tief", "violett3", "violett2"])
        sterne(bild, w, 60, 60)
        d = ImageDraw.Draw(bild)
        for farbe, licht, hoch, x in (("violett3", "violett2", 34, 0), ("tief", "gelb", 24, -4)):
            while x < B:
                breit, turm = int(w.integers(7, 17)), int(w.integers(8, hoch))
                d.rectangle((x, 78 - turm, x + breit, 80), fill=p.RGB[farbe])
                for fx in range(x + 2, x + breit - 1, 3):
                    for fy in range(80 - turm, 77, 3):
                        if w.random() < .33:
                            bild.putpixel((min(B - 1, max(0, fx)), fy), (*p.RGB[licht], 255))
                x += breit + int(w.integers(0, 3))
        boden(bild, 80, "violett3")
    elif name == "copper":                    # the colour bars of the home computers
        bild = p.verlauf(B, H, ["nacht", "tief", "nacht"])
        d = ImageDraw.Draw(bild)
        for mitte, reihe in ((18, ("violett3", "violett2", "violett")), (34, ("cyan3", "cyan2", "cyan")), (50, ("violett3", "rosa", "glut")), (66, ("cyan3", "gruen", "hell"))):
            for i, farbe in enumerate(reihe):
                d.rectangle((0, mitte - 4 + i, B, mitte + 4 - i), fill=p.RGB[farbe])
        boden(bild, 80, "cyan3")
    else:                                     # a sun that is only half remembered
        bild = p.verlauf(B, H, ["nacht", "violett3", "violett2", "rosa"])
        sterne(bild, w, 40, 40)
        sonne = Image.new("RGBA", (B, H))
        ImageDraw.Draw(sonne).ellipse((46, 16, 114, 84), fill=(255, 255, 255, 255))
        a, s = np.array(p.verlauf(B, H, ["gelb", "gelb", "glut", "rosa"])), np.array(sonne)[..., 3] > 0
        for y in range(44, 84):               # gaps grow towards the horizon
            if (y - 44) % 7 < (y - 38) // 9:
                s[y] = False
        ziel = np.array(bild)
        ziel[s] = a[s]
        bild = Image.fromarray(ziel)
        boden(bild, 80, "violett2")
    return stoerung(bild, w)


def stoerung(bild, w, baender=5):
    """Slipped bands and dead blocks in a whole picture."""
    a = np.array(bild.convert("RGBA"))
    for _ in range(baender):
        y, dicke, dx = int(w.integers(10, H - 8)), int(w.integers(1, 4)), int(w.integers(-14, 15))
        a[y:y + dicke] = np.roll(a[y:y + dicke], dx, 1)
        a[y:y + dicke, :, 0] = np.roll(a[y:y + dicke, :, 0], 3, 1)          # red comes later
    for _ in range(9):
        x, y = int(w.integers(0, B - 12)) // 4 * 4, int(w.integers(8, H - 6)) // 2 * 2
        a[y:y + 2, x:x + int(w.integers(1, 4)) * 4] = (*p.RGB[str(w.choice(["cyan", "rosa", "violett", "nacht"]))], 255)
    return Image.fromarray(a)


# --- Lettering -----------------------------------------------------------------------

def schriftzug(name, breite=320, hoehe=20):
    """The name of a system in glitched pixel letters, as large as it fits."""
    name = name.upper()
    gross = 16 if len(name) * 16 <= breite - 24 else 8
    while len(name) * gross > breite - 16:
        name = name[:-2].rstrip() + "."
    bild = Image.new("RGBA", (breite, hoehe))
    p.text(bild, (breite // 2, (hoehe - gross) // 2 + 1), name, "hell", gross, mitte=True)
    return p.glitch(bild, zufall(name), .9, 6)


def kopfzeile(bild, links):
    d = ImageDraw.Draw(bild)
    d.rectangle((0, 0, 320, 13), fill=p.RGB["nacht"])
    d.line((0, 13, 320, 13), fill=p.RGB["linie"])
    p.text(bild, (6, 3), links, "cyan")


def listenbild():
    """Background of the game list with the frames for list, picture and details."""
    bild = p.gross(stoerung(p.verlauf(B, H, ["nacht", "tief", "violett3"]), zufall("liste"), 3))
    d = ImageDraw.Draw(bild)
    d.rectangle((0, 0, 320, 30), fill=p.RGB["nacht"])
    for x1, y1, x2, y2, farbe in ((4, 36, 188, 218, "violett2"), (194, 36, 315, 140, "cyan2"), (194, 146, 315, 218, "linie")):
        d.rectangle((x1 + 2, y1 + 2, x2 + 2, y2 + 2), fill=p.RGB["nacht"])
        d.rectangle((x1, y1, x2, y2), fill=p.RGB["tief"], outline=p.RGB[farbe])
        for ex, ey in ((x1, y1), (x2 - 3, y1), (x1, y2 - 3), (x2 - 3, y2 - 3)):
            d.rectangle((ex, ey, ex + 3, ey + 3), fill=p.RGB["hell"])
    p.text(bild, (254, 84), "KEIN BILD", "linie", mitte=True)
    return p.leuchten(bild)


# --- Theme -----------------------------------------------------------------------------

THEME = """<theme name="Mnemo-Boy" version="1.0" recalbox="9.2" compatibility="hdmi,crt,jamma" resolutions="qvga,vga">
\t<!-- Written by bauen.py, change it there. -->
\t<formatVersion>4</formatVersion>

\t<view name="menu, system, basic, detailed, gameclip">
\t\t<helpsystem name="help">
\t\t\t<pos>0.02 0.942</pos>
\t\t\t<fontPath>./schrift/PressStart2P.ttf</fontPath>
\t\t\t<fontSize>8</fontSize>
\t\t\t<textColor>8898b6</textColor>
\t\t\t<iconColor>67e4ff</iconColor>
\t\t</helpsystem>
\t</view>

\t<!-- The glass of the tube lies over everything, over the list and the videos as well. -->
\t<view name="system, basic, detailed, gameclip">
\t\t<image name="roehre" extra="true"><pos>0 0</pos><origin>0 0</origin><size>1 1</size><path>./bild/roehre.png</path><zIndex>99</zIndex></image>
\t</view>

\t<view name="menu">
\t\t<menuBackground name="menubg"><color>10192b</color></menuBackground>
\t\t<menuSize name="menuSize"><height>0.8</height></menuSize>
\t\t<menuText name="menutitle"><fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><color>67e4ff</color></menuText>
\t\t<menuText name="menufooter"><fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><color>8898b6</color></menuText>
\t\t<menuTextSmall name="menutextsmall"><fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><color>a5b3cf</color></menuTextSmall>
\t\t<menuText name="menutext">
\t\t\t<fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize>
\t\t\t<color>f2f5ff</color><separatorColor>36497a</separatorColor><selectorColor>67e4ff</selectorColor><selectedColor>060912</selectedColor>
\t\t</menuText>
\t</view>

\t<feature supported="carousel">
\t\t<view name="system">
\t\t\t<carousel name="systemcarousel">
\t\t\t\t<type>horizontal</type>
\t\t\t\t<origin>0.5 0.5</origin><pos>0.5 0.825</pos><size>1 0.15</size>
\t\t\t\t<color>060912cc</color>
\t\t\t\t<logoSize>0.15 0.15</logoSize><logoScale>1</logoScale><maxLogoCount>5</maxLogoCount>
\t\t\t\t<defaultTransition>instant</defaultTransition>
\t\t\t\t<zIndex>20</zIndex>
\t\t\t</carousel>
\t\t</view>
\t</feature>

\t<view name="system">
\t\t<image name="background" extra="true"><pos>0 0</pos><origin>0 0</origin><size>1 1</size><path>./szenen/$system.png</path><zIndex>1</zIndex></image>
\t\t<image name="logo"><path>./klein/$system.png</path></image>
\t\t<image name="auswahl" extra="true"><pos>0.5 0.825</pos><origin>0.5 0.5</origin><size>0.1625 0.15</size><path>./bild/auswahl.png</path><zIndex>30</zIndex></image>
\t\t<text name="systemInfo">
\t\t\t<origin>0 0</origin><pos>0 0.678</pos><size>1 0.05</size><alignment>center</alignment>
\t\t\t<fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><forceUppercase>1</forceUppercase>
\t\t\t<color>ffcd75</color><backgroundColor>00000000</backgroundColor><zIndex>25</zIndex>
\t\t</text>
\t</view>

\t<view name="basic, detailed">
\t\t<image name="background"><pos>0 0</pos><origin>0 0</origin><size>1 1</size><path>./bild/liste.png</path></image>
\t\t<image name="logo"><pos>0.5 0.063</pos><origin>0.5 0.5</origin><maxSize>1 0.0834</maxSize><path>./name/$system.png</path></image>
\t\t<textlist name="gamelist">
\t\t\t<pos>0.022 0.167</pos><origin>0 0</origin><size>0.556 0.729</size><horizontalMargin>0.012</horizontalMargin>
\t\t\t<selectorColor>67e4ff</selectorColor><selectedColor>060912</selectedColor><primaryColor>f2f5ff</primaryColor><secondaryColor>b59aff</secondaryColor>
\t\t\t<fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><forceUppercase>1</forceUppercase><lineSpacing>2</lineSpacing><alignment>left</alignment>
\t\t\t<zIndex>10</zIndex>
\t\t</textlist>
\t\t<image name="md_image"><pos>0.796 0.367</pos><origin>0.5 0.5</origin><maxSize>0.366 0.416</maxSize><zIndex>11</zIndex></image>
\t\t<video name="md_video"><pos>0.796 0.367</pos><origin>0.5 0.5</origin><maxSize>0.366 0.416</maxSize><animations>none</animations><zIndex>12</zIndex></video>
\t\t<rating name="md_rating"><pos>0.622 0.633</pos><size>0.25 0.05</size><zIndex>13</zIndex></rating>
\t\t<text name="md_developer, md_genre, md_players">
\t\t\t<fontPath>./schrift/PressStart2P.ttf</fontPath><fontSize>8</fontSize><forceUppercase>1</forceUppercase><color>a5b3cf</color><zIndex>13</zIndex>
\t\t</text>
\t\t<text name="md_developer"><pos>0.622 0.7</pos><size>0.35 0.04</size></text>
\t\t<text name="md_genre"><pos>0.622 0.76</pos><size>0.35 0.04</size></text>
\t\t<text name="md_players"><pos>0.622 0.82</pos><size>0.35 0.04</size></text>
\t\t<!-- No room for these: out of the picture. -->
\t\t<text name="md_lbl_rating, md_lbl_publisher, md_publisher, md_lbl_lastplayed, md_lbl_playcount, md_playcount, md_lbl_releasedate, md_lbl_genre, md_lbl_developer, md_lbl_players, md_description, md_folder_name"><pos>1 1</pos></text>
\t\t<datetime name="md_lastplayed, md_releasedate"><pos>1 1</pos></datetime>
\t</view>
</theme>
"""


def auswahlrahmen():
    bild = Image.new("RGBA", (26, 18))
    d = ImageDraw.Draw(bild)
    for x, y, dx, dy in ((0, 0, 1, 1), (25, 0, -1, 1), (0, 17, 1, -1), (25, 17, -1, -1)):
        d.line((x, y, x + 5 * dx, y), fill=p.RGB["gelb"])
        d.line((x, y, x, y + 4 * dy), fill=p.RGB["gelb"])
    return p.gross(bild)


def systembild(hintergrund, system, titel, art):
    """The whole picture of the system selection: scene, large sprite and name in one."""
    bild = hintergrund.copy()
    w = zufall(system)
    figur = p.glitch(sprite(z.zeichnung(system), art, 64, 48), w, .7, 5)
    schatten = Image.new("RGBA", bild.size)
    ImageDraw.Draw(schatten).ellipse((50, 78, 110, 85), fill=(*p.RGB["nacht"], 255))
    bild.alpha_composite(schatten)
    bild.alpha_composite(figur, (48, 29 - 48 // 6))
    bild = p.gross(bild)
    kopfzeile(bild, "MNEMO-BOY")
    balken = Image.new("RGBA", (320, 40), (*p.RGB["nacht"], 215))
    bild.alpha_composite(balken, (0, 138))
    bild.alpha_composite(schriftzug(titel), (0, 141))
    return p.leuchten(bild)


def bauen(ziel, sprache="en"):
    ordner = ziel / "themes" / "mnemo-boy"
    shutil.rmtree(ordner, ignore_errors=True)
    for teil in ("szenen", "klein", "name", "bild", "schrift"):
        (ordner / teil).mkdir(parents=True)
    szenen = {n: szene(n) for n in ("stadt", "copper", "sonne")}
    systeme = json.loads((HIER / "systeme.json").read_text())
    for s in systeme:
        art = TYP.get(s["typ"], "spiel")
        name = (DEUTSCH.get(s["ordner"]) if sprache == "de" else None) or KURZ.get(s["ordner"], s["name"])
        systembild(szenen[ARTEN[art][2]], s["ordner"], name, art).save(ordner / "szenen" / f"{s['ordner']}.png", optimize=True)
        sprite(z.zeichnung(s["ordner"]), art, 48, 36).save(ordner / "klein" / f"{s['ordner']}.png", optimize=True)
        schriftzug(name).save(ordner / "name" / f"{s['ordner']}.png", optimize=True)
    listenbild().save(ordner / "bild" / "liste.png", optimize=True)
    p.roehrenglas().save(ordner / "bild" / "roehre.png", optimize=True)
    auswahlrahmen().save(ordner / "bild" / "auswahl.png")
    for datei in ("PressStart2P.ttf", "PressStart2P-OFL.txt"):
        shutil.copy(HIER / "schrift" / datei, ordner / "schrift")
    (ordner / "theme.xml").write_text(THEME)
    return len(systeme)


def kacheln(ziel):
    """The sprites for the page /spiele.html of the dashboard, one per system it knows."""
    sys.path.insert(0, str(HIER.parents[1] / "scripts" / "jobs"))
    import spiele_manager
    ziel.mkdir(parents=True, exist_ok=True)
    arten = {s["ordner"]: TYP.get(s["typ"], "spiel") for s in json.loads((HIER / "systeme.json").read_text())}
    for system in spiele_manager.SYSTEME:
        p.gross(sprite(z.zeichnung(system), "computer" if system == "dos" else arten.get(system, "spiel"), 48, 36)).save(ziel / f"{system}.png", optimize=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--kacheln"]:
        kacheln(Path(sys.argv[2]))
        raise SystemExit
    alles, sprache = "--alles" in sys.argv, "de" if "--deutsch" in sys.argv else "en"
    sys.argv = [a for a in sys.argv if a not in ("--alles", "--deutsch")]
    ziel = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER / "ausgabe"
    print(bauen(ziel, sprache), "systems ->", ziel / "themes" / "mnemo-boy")
    if alles:                                 # the folders are those on the share of the Recalbox
        import subprocess
        import musik
        for ordner, skript, datei, *mehr in (("bootvideos", "startfilm.py", "mnemo-boy.mp4"), *(("music", "musik.py", f"{n}.ogg", n) for n in musik.STUECKE)):
            (ziel / ordner).mkdir(parents=True, exist_ok=True)
            subprocess.run([sys.executable, str(HIER / skript), str(ziel / ordner / datei), *mehr], check=True)
