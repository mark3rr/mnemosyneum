"""DOS classics that may be passed on (ADR-0227, addendum): shareware and freeware from RGB Classic
Games (classicdosgames.com), a non-profit archive that keeps only such games.

Used by spiele_manager.py. The list of all games that are ready to start is fetched once and kept,
so searching is local. A game is packed so that it starts by itself on the handheld, and the local
language model reads its instructions to put the keys on the buttons.

Downloaded programs are never run here. Their ZIP files are only repacked, with limits on size.
"""
from __future__ import annotations

import html
import io
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from sprache import t

SEITE = "https://www.classicdosgames.com"
HALTBAR = 21 * 86400               # the list changes a few times a year
MAX_ZIP, MAX_OFFEN = 40 * 1024 * 1024, 200 * 1024 * 1024
MAX_ANLEITUNG = 9000               # characters of instructions for the model
START = "MNEMO.BAT"
_SLUG = re.compile(r"[\w$.-]{1,40}")
LIZENZ = {"Shareware": ("Shareware, erster Teil frei", "shareware, first part free"), "Freeware": ("Freeware, komplett", "freeware, complete")}

# Buttons of the handheld and what they may be put on (names of Recalbox' pad to keyboard).
KNOEPFE = ("up", "down", "left", "right", "a", "b", "x", "y", "l1", "r1", "start", "select")
TASTEN = {*"abcdefghijklmnopqrstuvwxyz0123456789", *(f"f{i}" for i in range(1, 13)), "esc", "backspace", "tab", "enter", "space", "leftctrl", "leftshift", "rightshift", "leftalt",
          "rightctrl", "rightalt", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "insert", "delete", "kpplus", "kpminus",
          "mouse.button.left", "mouse.button.right", "mouse.move.up", "mouse.move.down", "mouse.move.left", "mouse.move.right"}
# Fits most games of that time: Ctrl and Alt act, Space and Enter choose, Y and N answer.
STANDARD = {"up": "up", "down": "down", "left": "left", "right": "right", "a": "leftctrl", "b": "leftalt", "x": "space", "y": "enter", "l1": "y", "r1": "n", "start": "enter", "select": "esc"}
MAUS = {"up": "mouse.move.up", "down": "mouse.move.down", "left": "mouse.move.left", "right": "mouse.move.right", "a": "mouse.button.left", "b": "mouse.button.right"}


# Games whose instructions are missing or do not help. Lemmings first asks for the graphics card: 1.
BEKANNT = ((r"lemmings", {**MAUS, "l1": "z", "r1": "x", "x": "f11", "y": "f12", "start": "1", "select": "esc"}),)


class DosFehler(Exception):
    pass


def _holen(pfad: str, grenze: int) -> bytes:
    adresse = f"{SEITE}/{urllib.parse.quote(pfad)}"
    with urllib.request.urlopen(urllib.request.Request(adresse, headers={"User-Agent": "Mnemosyneum"}), timeout=30) as r:
        if urllib.parse.urlsplit(r.url).hostname != urllib.parse.urlsplit(SEITE).hostname:
            raise DosFehler("redirect")
        daten = r.read(grenze + 1)
    if len(daten) > grenze:
        raise DosFehler("too large")
    return daten


def _text(stueck: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", stueck))).strip()


# --- The list ----------------------------------------------------------------------
def lesen(seite: str) -> list[dict]:
    """All games of the page "Play DOS games online"."""
    aus = []
    for klasse, zeile in re.findall(r'<tr class="(Shareware|Freeware)">(.*?)</tr>', seite, re.S):
        spiel = re.search(r'href="/?game/([^"]+)\.html"[^>]*>(.*?)</a>', zeile, re.S)
        start = re.search(r'href="/?online/([^"]+)\.html"', zeile)
        if not spiel or not start or not _SLUG.fullmatch(urllib.parse.unquote(start[1])):
            continue
        firmen = re.findall(r'href="/?company/[^"]*"[^>]*>(.*?)</a>', zeile, re.S)
        art, jahr = re.search(r'/genre/[^"]*"[^>]*>(.*?)</a>', zeile, re.S), re.search(r"/year/(\d{4})", zeile)
        aus.append({"slug": urllib.parse.unquote(start[1]), "titel": _text(spiel[2]), "seite": html.unescape(urllib.parse.unquote(spiel[1])), "von": _text(firmen[0]) if firmen else "",
                    "art": _text(art[1]) if art else "", "jahr": int(jahr[1]) if jahr else 0, "lizenz": klasse})
    return aus


def katalog(datei: Path) -> list[dict]:
    """The kept list; an old one is better than none if the site does not answer."""
    try:
        gemerkt = json.loads(datei.read_text())
    except (OSError, ValueError):
        gemerkt = {}
    if gemerkt.get("spiele") and time.time() - gemerkt.get("stand", 0) < HALTBAR:
        return gemerkt["spiele"]
    try:
        spiele = lesen(_holen("online.html", 3_000_000).decode("utf-8", "replace"))
    except (OSError, DosFehler):
        spiele = []
    if len(spiele) < 50:                                       # not the page we know
        return gemerkt.get("spiele") or []
    datei.write_text(json.dumps({"stand": int(time.time()), "spiele": spiele}, ensure_ascii=False))
    return spiele


# --- One game ----------------------------------------------------------------------------
def befehle(seite: str) -> tuple[str, list[str]]:
    """(name of the ZIP file, DOS commands) from the page that plays the game in the browser."""
    paket, start = re.search(r'fs\.extract\("zip/([^"/]+\.zip)"\)', seite), re.search(r"main\((\[.*?\])\)", seite, re.S)
    try:
        liste = json.loads(start[1]) if start else []
    except ValueError:
        liste = []
    zeilen = [liste[i + 1] for i, x in enumerate(liste[:-1]) if x == "-c" and isinstance(liste[i + 1], str)]
    if not paket or not zeilen or any(not re.fullmatch(r"[\x20-\x7e]{1,120}", z) for z in zeilen):
        raise DosFehler("no start command")
    return paket[1], zeilen


def takt(jahr: int) -> int:
    """Instructions per millisecond. A Pi Zero W keeps up with about 3000; early games need less and
    would race with more. 0 = as fast as possible."""
    return 1000 if jahr and jahr <= 1989 else 1500 if jahr and jahr <= 1992 else 3000 if jahr == 1993 else 0


def packen(roh: bytes, zeilen: list[str], jahr: int) -> bytes:
    """The untouched game files plus a start file and settings for DOSBox Pure."""
    ziel = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(roh)) as alt, zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as neu:
        if sum(i.file_size for i in alt.infolist()) > MAX_OFFEN:
            raise DosFehler("too large")
        for i in alt.infolist():
            if not i.is_dir() and i.filename.upper() not in (START, "DOS.YML"):
                neu.writestr(i, alt.read(i))
        neu.writestr(START, "@echo off\r\n" + "\r\n".join(zeilen) + "\r\n")
        # The path has to be complete: version 9.2.3 of Recalbox crashes on a bare name (2026-12-29).
        neu.writestr("DOS.YML", f"run_path: C:\\{START}\n" + (f"cpu_cycles: {takt(jahr)}\n" if takt(jahr) else ""))
    return ziel.getvalue()


def anleitung(roh: bytes) -> str:
    """What the game says about its keys, from the text files in its package."""
    texte = []
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        for i in z.infolist():
            name = i.filename.lower()
            if i.file_size < 400_000 and (name.endswith((".doc", ".txt", ".me", ".1st", ".hlp", ".man")) or "read" in name or "help" in name):
                texte.append(re.sub(r"[^\x20-\x7e\n]+", " ", z.read(i).decode("cp437", "replace")))
    text = "\n".join(texte)
    stellen = [m.start() for m in re.finditer(r"\b(?:keys?|keyboard|controls?|joystick|mouse|cursor|arrow)\b", text, re.I)]
    if not stellen:
        return ""
    # The part where most of these words stand close together.
    beste = max(stellen, key=lambda s: sum(s <= x < s + MAX_ANLEITUNG for x in stellen))
    teil = text[max(0, beste - 400):beste + MAX_ANLEITUNG]
    # Licence texts speak of "key points". Real instructions name several actions and keys; without
    # them the model would only guess, and the usual keys are the better guess.
    taten = {w.lower() for w in re.findall(r"\b(jump|fire|shoot|move|up|down|left|right|select|pause|quit|throw|duck|climb)\b", teil, re.I)}
    namen = {w.lower() for w in re.findall(r"\b(ctrl|control|alt|space ?bar|space|enter|esc|escape|shift|F1|arrow|mouse button)\b", teil, re.I)}
    return re.sub(r"[ \t]{3,}", "  ", teil) if len(taten) >= 4 and len(namen) >= 3 else ""


def tasten(titel: str, art: str, text: str, modell) -> dict:
    """Button -> key. ``modell(rules, question)`` asks the local model; nonsense is thrown away."""
    bekannt = next((b for muster, b in BEKANNT if re.search(muster, titel, re.I)), None)
    if bekannt or not text:
        return dict(bekannt or STANDARD)
    regeln = ("Du belegst die Knöpfe eines kleinen Handhelds für ein altes DOS-Spiel. Knöpfe: " + ", ".join(KNOEPFE) + ". Erlaubte Tasten: " + ", ".join(sorted(TASTEN)) + ". "
              "Lies in der Anleitung, welche Tasten das Spiel WÄHREND DES SPIELENS braucht. a ist die wichtigste Aktion (springen oder schießen), b die zweite. "
              "up, down, left, right bleiben die Pfeiltasten, außer das Spiel nutzt andere Tasten zum Bewegen. Kann man das Spiel mit der Maus spielen (Zeiger, Klicken), dann "
              "up=mouse.move.up, down=mouse.move.down, left=mouse.move.left, right=mouse.move.right, a=mouse.button.left, b=mouse.button.right. "
              "start ist enter oder die Taste, die das Spiel beginnt; select ist esc. Lass Knöpfe weg, für die du nichts findest. "
              'Antworte nur mit JSON, zum Beispiel {"a":"leftctrl","b":"leftalt"}.')
    try:
        roh = modell(regeln, f"Spiel: {titel} ({art})\n\nAnleitung:\n{text}")
    except Exception:  # noqa: BLE001 -- without the model the usual keys are fine
        roh = {}
    gut = {k: str(v).lower() for k, v in roh.items() if k in KNOEPFE and str(v).lower() in TASTEN} if isinstance(roh, dict) else {}
    if any(v.startswith("mouse.move") for v in gut.values()):
        gut.update(MAUS)                                       # half a mouse is of no use
    belegt = {**STANDARD, **gut}
    # A key the model already put somewhere is not needed a second time as a default.
    return {k: v for k, v in belegt.items() if k in gut or v not in gut.values()}


def tastendatei(titel: str, belegung: dict) -> str:
    return f"# {titel}: buttons as keys, written by Mnemosyneum\n" + "".join(f"0:{k} = {belegung[k]}\n" for k in KNOEPFE if k in belegung)


# Beside the game on the handheld: the emulator must not read the buttons as well, or every press counts twice.
KERN = 'dosbox_pure_auto_mapping = "false"\n'
RETROARCH = 'input_libretro_device_p1 = "0"\ninput_auto_game_focus = "1"\n'


def holen(spiel: dict, modell) -> dict:
    """{"datei", "inhalt", "bild", "text", "tasten"} of a game from the list."""
    paket, zeilen = befehle(_holen(f"online/{spiel['slug']}.html", 500_000).decode("utf-8", "replace"))
    roh = _holen(f"online/zip/{paket}", MAX_ZIP)
    text, bild = beschreibung(spiel)
    name = re.sub(r"[^\w .,()!&'+-]", "", spiel["titel"]).strip(" .")[:80] or spiel["slug"]
    return {"datei": f"{name}.zip", "inhalt": packen(roh, zeilen, spiel["jahr"]), "bild": bild, "text": text,
            "tasten": tasten(spiel["titel"], spiel["art"], anleitung(roh), modell)}


def beschreibung(spiel: dict, mit_bild: bool = True) -> tuple[str, bytes]:
    try:
        seite = _holen(f"game/{spiel['seite']}.html", 500_000).decode("utf-8", "replace")
    except (OSError, DosFehler):
        return "", b""
    text = max((_text(p) for p in re.findall(r"<p>(.*?)(?=<p|</article|<h3|<div)", seite, re.S | re.I)[:4]), key=len, default="")[:900]
    bilder = re.findall(r'src="/(images/screenshots/[^"]+)"', seite)
    bild = b""
    if mit_bild and bilder:
        bilder.sort(key=lambda b: ("vga" not in b, "ega" not in b))                    # the most colourful one
        try:
            bild = _holen(html.unescape(urllib.parse.unquote(bilder[0])), 2_000_000)
        except (OSError, DosFehler):
            pass
    return text, bild


# --- Finding by a wish ----------------------------------------------------------------------
def glatt(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’`]", "", text.lower())).strip()


def naehe(wunsch: str, titel: str) -> float:
    """0 to 1: how much of the wish is in the title, forgiving typing errors."""
    import difflib
    a, b = glatt(wunsch), glatt(titel)
    if not a or not b:
        return 0
    if a in b:
        return .75 + .25 * len(a) / len(b)
    worte = [w for w in a.split() if len(w) > 2] or a.split()
    teil = sum(max(difflib.SequenceMatcher(None, w, x).ratio() for x in b.split()) for w in worte) / len(worte)
    return max(difflib.SequenceMatcher(None, a, b).ratio(), teil * .85)


def aehnliche(wunsch: str, spiele: list[dict], modell) -> list[dict]:
    """Games of the list the local model finds fitting for a wish in plain words.

    Two questions instead of one: with all 370 games before it the model soon only counts them off
    in alphabetical order. So it first says which kinds and which known games are meant, and then
    chooses from the few that are left."""
    arten = sorted({s["art"] for s in spiele if s["art"]})
    try:
        plan = modell("Jemand nennt ein altes Computerspiel oder beschreibt, was es spielen will. Übersetze das für eine Suche nach DOS-Spielen der Jahre 1981 bis 1998. "
                      "\"arten\": 1 bis 2 passende Arten aus dieser Liste: " + ", ".join(arten) + ". \"titel\": bis zu 12 bekannte DOS-Spiele oder Spielereihen, die genau das bieten (englische Titel, ohne Nummern). "
                      'Antworte nur mit JSON: {"arten":["..."],"titel":["..."]}.', wunsch[:300])
        titel = [str(x)[:60] for x in plan.get("titel") or []][:12]
        gemeint = {str(a).lower() for a in plan.get("arten") or []}
        bekannt = [s for s in spiele if any(naehe(x, s["titel"]) >= .8 for x in [wunsch, *titel] if len(glatt(x)) > 2)]
        rest = [s for s in spiele if s["art"].lower() in gemeint and s not in bekannt]
        auswahl = (bekannt + rest)[:110]
        if not auswahl:
            return []
        liste = "\n".join(f"{i}|{s['titel']}|{s['art']}|{s['jahr']}" for i, s in enumerate(auswahl))
        nummern = modell("Wähle aus der Liste (Nummer|Titel|Art|Jahr) höchstens 6 Spiele, die wirklich zum Wunsch passen, das beste zuerst. Nimm nur Spiele, die du kennst und bei denen du sicher bist. "
                         'Lieber wenige gute als viele. Antworte nur mit JSON: {"nummern":[..]}.\n\n' + liste, wunsch[:300]).get("nummern") or []
    except Exception:  # noqa: BLE001 -- the plain search still works
        return []
    gewaehlt = [auswahl[n] for n in dict.fromkeys(n for n in nummern if isinstance(n, int)) if 0 <= n < len(auswahl)][:6]
    return gewaehlt or bekannt[:6]


def lizenz(spiel: dict) -> str:
    return t(*LIZENZ[spiel["lizenz"]])
