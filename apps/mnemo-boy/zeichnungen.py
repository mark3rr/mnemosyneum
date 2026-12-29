"""Line drawings of the Mnemo-Boy theme, one per kind of console or game.

Drawn by hand in the style of mnemo-icons.js: strokes only, no fill, no maker's logo. Every drawing
fits into 96 x 72; bauen.py colours and scales them. ZUORDNUNG says which system gets which one.
"""

# Parts that many devices share, placed with <g transform>.
KREUZ = '<path d="M-2.6-8h5.2v5.4H8v5.2H2.6V8h-5.2V2.6H-8v-5.2h5.4z"/>'


def an(x, y, teil, mass=1.0):
    return f'<g transform="translate({x} {y}) scale({mass})">{teil}</g>'


def punkt(x, y, r=3.2):
    return f'<circle cx="{x}" cy="{y}" r="{r}"/>'


BILDER = {
    # --- handhelds ---
    "hochkant": '<path d="M34 3h28a4 4 0 0 1 4 4v50a12 12 0 0 1-12 12H34a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4z"/><rect x="36" y="10" width="24" height="20" rx="2"/>'
                + an(41, 44, KREUZ, .78) + punkt(59, 41) + punkt(52, 46) + '<path d="M40 58h5M48 58h5M57 62l3-5M53 64l2-3"/>',
    "quer": '<path d="M20 17h56c9 0 14 8 14 19s-5 19-14 19H20C11 55 6 47 6 36s5-19 14-19z"/><rect x="29" y="23" width="38" height="26" rx="2"/>'
            + an(17.5, 35, KREUZ, .82) + punkt(81, 32) + punkt(75, 39) + '<path d="M15 48h5M76 48h5"/>',
    "schwan": '<rect x="8" y="18" width="80" height="36" rx="6"/><rect x="28" y="23" width="36" height="26" rx="2"/>'
              + an(18, 28, KREUZ, .62) + an(18, 44, KREUZ, .62) + punkt(80, 31, 2.8) + punkt(73, 38, 2.8) + '<path d="M71 48h10"/>',
    "klappe": '<rect x="24" y="4" width="48" height="30" rx="4"/><rect x="33" y="9" width="30" height="20" rx="1"/><rect x="24" y="37" width="48" height="31" rx="4"/>'
              + an(35, 53, KREUZ, .72) + punkt(62, 53, 4) + '<path d="M27 34v3M69 34v3M46 62h6"/>',
    # --- pads and consoles ---
    "pad2": '<rect x="10" y="20" width="76" height="33" rx="4"/><path d="M38 20v33M56 20v33M41 40h5M49 40h5M38 32h18"/>' + an(24, 37, KREUZ, .92) + punkt(65, 41, 4) + punkt(77, 41, 4),
    "pad2eckig": '<rect x="10" y="20" width="76" height="33" rx="2"/><rect x="16" y="26" width="20" height="21" rx="3"/>' + punkt(26, 36.5, 4.5) + punkt(61, 40, 5) + punkt(75, 40, 5) + '<path d="M44 27h36"/>',
    "pad2rund": '<rect x="10" y="20" width="76" height="33" rx="9"/>' + punkt(26, 37, 10) + an(26, 37, KREUZ, .72) + punkt(63, 41, 5) + punkt(76, 35, 5) + '<path d="M42 45h4M49 45h4"/>',
    "pad4": '<path d="M25 18h46a18 18 0 1 1-13 30H38A18 18 0 1 1 25 18z"/>' + an(25, 36, KREUZ, .92) + punkt(71, 28.5) + punkt(71, 43.5) + punkt(63.5, 36) + punkt(78.5, 36) + '<path d="M41 39l4-4M49 39l4-4M20 18c1-4 4-5 9-5M76 18c-1-4-4-5-9-5"/>',
    "pad3": '<path d="M27 19c8-3 34-3 42 0 13 2 19 14 19 26 0 7-3 11-8 11-8 0-9-9-17-9H33c-8 0-9 9-17 9-5 0-8-4-8-11 0-12 6-24 19-26z"/>' + punkt(26, 35, 9) + an(26, 35, KREUZ, .62) + punkt(61, 39) + punkt(69, 35) + punkt(77, 31) + '<path d="M44 29h7"/>',
    "padgriff": '<path d="M22 18h12l3 4h22l3-4h12c7 0 9 8 12 22 2 10 2 18-4 18-7 0-9-13-15-13H29c-6 0-8 13-15 13-6 0-6-8-4-18 3-14 5-22 12-22z"/>' + an(27, 32, KREUZ, .7) + '<path d="M69 23l3.5 5.5h-7z"/><rect x="59" y="29.500" width="5" height="5"/>' + punkt(76, 32, 2.8) + '<path d="M66.500 37l5 5M71.500 37l-5 5M42 35h4M50 35h4"/>',
    "knueppel": '<path d="M30 46h36l6 18H24z"/><path d="M46 46l1-24h2l1 24"/>' + punkt(48, 15, 7) + '<ellipse cx="48" cy="46" rx="9" ry="3"/>' + punkt(33, 54, 2.8),
    "kasten": '<path d="M10 40l8-14h60l8 14v14H10z"/><path d="M10 40h76M34 26l-2 8h32l-2-8M18 47h10M34 47h4"/>' + punkt(74, 47, 2.6) + punkt(65, 47, 2.6),
    "stick4": '<path d="M8 28l8-8h64l8 8v26H8z"/><path d="M8 28h80"/><path d="M27 41V22"/>' + punkt(27, 14, 6) + '<ellipse cx="27" cy="42" rx="7" ry="3"/>' + punkt(49, 43, 3.6) + punkt(59, 38, 3.6) + punkt(69, 38, 3.600) + punkt(79, 41, 3.6),
    "scheibe": punkt(48, 36, 30) + punkt(48, 36, 9) + punkt(48, 36, 3) + '<path d="M29 21a24 24 0 0 1 10-7M67 51a24 24 0 0 1-10 7"/>',
    "automat": '<path d="M30 4h34l4 12-3 18 7 8v27H26V42l5-8-4-18z"/><path d="M27 16h41M32 21h31l-2 13H34zM31 34h34M26 42h46"/><path d="M38 42v-3" /><path d="M41 53h16v10H41z"/><path d="M45 58h8M35 10h24"/>',
    "roehre": '<rect x="24" y="3" width="48" height="58" rx="4"/><rect x="30" y="9" width="36" height="40" rx="3"/><path d="M30 61v7h36v-7M34 55h8M58 55h6M40 38l8-14 8 14z"/>',
    # --- computers ---
    "tastatur": '<path d="M8 30h58l6 26H2z"/><path d="M10 38h58M8 46h62M17 30l-4 16M27 30l-2.500 16M37 30v16M47 30l2.500 16M57 30l4 16M22 51h32"/><path d="M8 30l3-7h52l3 7"/><rect x="76" y="34" width="17" height="18" rx="1.500"/><path d="M80 34v6h8v-6M80 52v-6h9v6"/>',
    "rechner": '<rect x="24" y="4" width="48" height="38" rx="3"/><rect x="30" y="9" width="36" height="26" rx="1.500"/><path d="M16 46h64v12H16zM22 52h16M66 52h8M12 66h72l-4-8H16z"/><path d="M36 17l5 4-5 4M45 26h9"/>',
    "kassette": '<rect x="14" y="14" width="68" height="44" rx="4"/><rect x="22" y="20" width="52" height="22" rx="3"/>' + punkt(35, 31, 5.500) + punkt(61, 31, 5.500) + '<path d="M44 31h8M28 58l4-10h32l4 10"/>',
    # --- everything that is no console ---
    "modul": '<path d="M24 6h48v46l-6 6v8H30v-8l-6-6z"/><rect x="31" y="13" width="34" height="28" rx="2"/><path d="M36 66v-6M42 66v-6M48 66v-6M54 66v-6M60 66v-6"/><path d="M48 35l-9-8v-6h5l4 4 4-4h5v6z"/>',
    "fenster": '<rect x="12" y="10" width="72" height="52" rx="4"/><path d="M12 21h72M42 32l16 10-16 10z"/>' + punkt(19, 15.5, 1.200) + punkt(25, 15.5, 1.200) + punkt(31, 15.5, 1.200),
    "stern": '<path d="M48 6l9.200 18.800 20.800 3-15 14.600 3.500 20.600L48 53.300 29.500 63 33 42.400 18 27.800l20.800-3z"/>',
    "uhr": punkt(48, 36, 29) + '<path d="M48 18v18l12 8M48 7v4M48 61v4M19 36h4M73 36h4"/>',
    "raster": '<rect x="18" y="8" width="26" height="24" rx="4"/><rect x="52" y="8" width="26" height="24" rx="4"/><rect x="18" y="40" width="26" height="24" rx="4"/><path d="M65 41v22M54 52h22"/>',
    "zwei": punkt(34, 22, 10) + punkt(64, 24, 8.500) + '<path d="M14 62c0-14 8-23 20-23s20 9 20 23zM59 40c13-3 23 7 23 22H62"/>',
    "bild": '<rect x="12" y="10" width="72" height="52" rx="5"/>' + punkt(30, 26, 5.500) + '<path d="M84 50L64 32 38 62M46 53l-10-9-24 16"/>',
    "mond": '<path d="M58 8a29 29 0 1 0 22 41A24 24 0 0 1 58 8z"/><path d="M72 12v10M67 17h10M84 28v6M81 31h6"/>',
    # --- kinds of games ---
    "blitz": '<path d="M54 4L24 40h20l-6 28 32-38H50z"/>',
    "treppe": '<path d="M10 62h20V50h20V38h20V26h16"/>' + punkt(37, 20, 6) + '<path d="M37 26v10M37 29l9-4M37 29l-8 5M37 36l7 5M37 36l-6 7"/>',
    "ziel": punkt(48, 36, 22) + punkt(48, 36, 9) + '<path d="M48 6v16M48 50v16M18 36h16M62 36h16"/>',
    "schiff": '<path d="M48 6l7 24 23 18-23-4-3 14h-8l-3-14-23 4 23-18z"/><path d="M48 18v14M24 14v8M72 14v8M44 63l4 6 4-6"/>',
    "faust": '<path d="M26 34V22a5 5 0 0 1 10 0v-4a5 5 0 0 1 10 0v2a5 5 0 0 1 10 0v4a5 5 0 0 1 10 0v18c0 12-8 20-20 20S26 56 26 46z"/><path d="M36 22v10M46 20v12M56 24v8M26 34h22a5 5 0 0 1 0 10H36M76 14l6-6M80 24h8"/>',
    "kompass": punkt(48, 36, 29) + '<path d="M60 24l-7 17-17 7 7-17z"/><path d="M48 7v5M48 60v5M19 36h5M72 36h5"/>' + punkt(48, 36, 2),
    "schwert": '<path d="M76 6L42 40l-3 9 9-3 34-34V6zM30 38l20 20M37 51L20 68M17 62l9 9" transform="translate(0 -2)"/>',
    "lenkrad": punkt(48, 36, 29) + punkt(48, 36, 7) + '<path d="M20 31c12-5 18-3 22 2M76 31c-12-5-18-3-22 2M48 43v22"/>',
    "turm": '<path d="M30 8h9v8h5V8h8v8h5V8h9v18l-7 6v18l9 14H28l9-14V32l-7-6z"/><path d="M37 32h22M35 52h26"/>',
    "ball": punkt(48, 36, 29) + '<path d="M48 23l12 9-4.500 14h-15L36 32zM48 23V8M60 32l15-6M55.500 46l9 13M40.500 46l-9 13M36 32l-15-6"/>',
    "flagge": '<path d="M26 68V6M26 8h48v32H26M42 8v32M58 8v32M26 19h48M26 29.500h48"/>',
    "teil": '<path d="M22 20h18c-4-12 16-12 12 0h20v17c12-4 12 16 0 12v17H52c4-12-16-12-12 0H22V49c12 4 12-16 0-12z" transform="translate(0 -5)"/>',
    "wuerfel": '<path d="M48 5l28 15v31L48 67 20 51V20z"/><path d="M20 20l28 16 28-16M48 36v31"/>' + punkt(48, 20, 2.200) + punkt(30, 38, 2.200) + punkt(38, 52, 2.200) + punkt(62, 47, 2.200),
}

# System folder of Recalbox -> drawing. What is not listed is found by ART or gets "fenster".
ZUORDNUNG = {
    "hochkant": "gb gbc ngp ngpc pokemini arduboy pcv2 palm supervision",
    "quer": "gba gamegear lynx",
    "schwan": "wonderswan wonderswancolor",
    "klappe": "gw",
    "pad2": "nes fds multivision scv uzebox",
    "pad2eckig": "mastersystem sg1000",
    "pad2rund": "pcengine pcenginecd supergrafx",
    "pad4": "snes",
    "pad3": "megadrive sega32x segacd pico",
    "padgriff": "psx",
    "knueppel": "atari2600 atari5200 atari7800 gx4000",
    "kasten": "channelf colecovision intellivision odyssey2 videopacplus",
    "stick4": "neogeo neogeocd auto-arcade-neogeo auto-arcade-snk",
    "roehre": "vectrex virtualboy",
    "tastatur": "amiga600 amiga1200 amigacd32 amstradcpc atari800 atarist bbcmicro c64 dragon msx1 msx2 msxturbor oric spectravideo to8 trs80coco vic20 ti994a vg5000 bk",
    "kassette": "zx81 zxspectrum",
    "rechner": "dos apple2 apple2gs pc pc88 pc98 x1 x68000 zmachine scummvm",
    "modul": "pico8 tic80 wasm4 lowresnx lutro",
    "stern": "favorites",
    "uhr": "auto-lastplayed",
    "raster": "auto-allgames auto-compilation",
    "zwei": "auto-multiplayer auto-party",
    "bild": "imageviewer",
    "mond": "moonlight",
    "treppe": "auto-actionplatformer princeofpersia xrick cavestory",
    "ziel": "auto-actionshootwithgun auto-actionfirstpersonshooter auto-actionplatformshooter doom quake wolfenstein3d auto-simulationfishandhunt",
    "schiff": "auto-actionshootemup auto-simulationscifi",
    "faust": "auto-actionfighting auto-actionbeatemup openbor auto-sportfight",
    "flagge": "outrun auto-sportracing",
    "wuerfel": "auto-board auto-casino auto-casual auto-digitalcard auto-trivia mrboom",
    "teil": "auto-puzzleandlogic 2048 auto-educative",
    "schwert": "solarus easyrpg",
}
# Beginning of the folder name -> drawing, the longest one wins.
ART = {"auto-arcade": "automat", "auto-action": "blitz", "auto-adventure": "kompass", "auto-rpg": "schwert", "auto-simulation": "lenkrad",
       "auto-strategy": "turm", "auto-sport": "ball", "auto-pinball": "ball", "auto-demoscene": "scheibe",
       "arcade": "automat", "fba": "automat", "fbneo": "automat", "mame": "automat", "daphne": "automat"}

_NACH_SYSTEM = {s: bild for bild, liste in ZUORDNUNG.items() for s in liste.split()}


def zeichnung(system: str) -> str:
    """Name of the drawing for a system folder."""
    if system in _NACH_SYSTEM:
        return _NACH_SYSTEM[system]
    treffer = [a for a in ART if system.startswith(a)]
    return ART[max(treffer, key=len)] if treffer else "fenster"
