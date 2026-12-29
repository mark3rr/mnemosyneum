"""Games (ADR-0227): the owner's collection for the handheld Mnemo-Boy, in the style of OpenEmu.

Used by job_api.py (/v1/spiele...), page /spiele.html. Three places:
  LIBRARY  <storage>/Spiele/<system>/<file>   own games and free ones, with .spiele.json (index)
           and .bilder/<id>.<ext> (pictures)
  FREE     Homebrew Hub (gbdev.io): games their authors publish for everybody, and DOS classics
           that may be passed on (spiele_dos.py). Only these are searched; there is deliberately
           no search for commercial games, because copies of them from the net are not legal.
  DEVICE   a Recalbox in the home network, over its network share. Nothing runs on the device.

Games are never started or unpacked on the server; of a ZIP file only the list of names is read.
Neither the knowledge base nor Git nor the installation package contains any of this.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import spiele_dos
import studio_manager
from sprache import t

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
EINSTELLUNG = REPO / "config" / "mnemo" / "spiele.json"
ORDNER, INDEX, BILDER, STAENDE = "Spiele", ".spiele.json", ".bilder", ".spielstaende"
MAX_SPIEL = 256 * 1024 * 1024      # far above every cartridge; CD images are too slow for the handheld
MAX_BILD = 5 * 1024 * 1024
MIN_FREI = 2 * 10 ** 9
DESIGN = REPO / "apps" / "mnemo-boy" / "bauen.py"
DESIGN_FERTIG = REPO / "generated" / "mnemo-boy"
# What the design needs in recalbox.conf on the device: our theme, and only our start film.
DESIGN_WERTE = {"emulationstation.theme.folder": "mnemo-boy", "system.splash.select": "custom"}
FREI = "https://hh3.gbdev.io"
DOS = "dos~"                       # marks a DOS classic among the names of the free games
FREI_PLATTFORM = {"GB": "gb", "GBC": "gbc", "GBA": "gba", "NES": "nes"}
SEITE = 40                         # results per page of the free library
# Folder of Recalbox -> (name, endings). Only systems a small handheld can play.
SYSTEME = {
    "gb": ("Game Boy", "gb"), "gbc": ("Game Boy Color", "gbc cgb"), "gba": ("Game Boy Advance", "gba"), "nes": ("NES", "nes"),
    "snes": ("Super Nintendo", "sfc smc"), "megadrive": ("Mega Drive", "md gen smd"), "mastersystem": ("Master System", "sms"),
    "gamegear": ("Game Gear", "gg"), "pcengine": ("PC Engine", "pce"), "ngp": ("Neo Geo Pocket", "ngp"), "ngpc": ("Neo Geo Pocket Color", "ngc"),
    "wonderswan": ("WonderSwan", "ws"), "wonderswancolor": ("WonderSwan Color", "wsc"), "lynx": ("Atari Lynx", "lnx"), "atari2600": ("Atari 2600", "a26"),
    "atari7800": ("Atari 7800", "a78"), "c64": ("Commodore 64", "d64 t64 prg crt"), "amiga600": ("Amiga 600", "adf ipf"), "atarist": ("Atari ST", "st stx"),
    "vectrex": ("Vectrex", "vec"), "virtualboy": ("Virtual Boy", "vb"), "pokemini": ("Pokémon Mini", "min"), "arduboy": ("Arduboy", "hex"),
    "tic80": ("TIC-80", "tic"), "pico8": ("PICO-8", "p8"), "wasm4": ("WASM-4", "wasm"), "fbneo": (("Spielhalle", "Arcade"), ""), "dos": ("DOS-PC", ""),
}
ENDUNG = {e: s for s, (_, endungen) in SYSTEME.items() for e in endungen.split()}
_ID = re.compile(r"[0-9a-f]{16}")
_NAME = re.compile(r'[^"\\/\x00-\x1f]{1,200}')              # may stand between quotes in a command of smbclient
_BILDART = {b"\x89PNG": "png", b"GIF8": "gif", b"\xff\xd8\xff": "jpg", b"RIFF": "webp"}

_lock = threading.RLock()
_auftrag: dict = {"laeuft": False}


class SpieleFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- Library -----------------------------------------------------------------
def bibliothek() -> Path:
    """Next to the other media if this installation has a storage disk, else on the server."""
    eingang = studio_manager.inbox()
    ordner = (eingang.parent if eingang else Path("/var/lib")) / (ORDNER if eingang else "mnemo-spiele")
    if not ordner.exists():
        ordner.mkdir(parents=True)
        eltern = ordner.parent.stat()
        os.chown(ordner, eltern.st_uid if eingang else 0, eltern.st_gid if eingang else 0)
        ordner.chmod(0o2770 if eingang else 0o700)
    return ordner


def _index() -> dict:
    try:
        return json.loads((bibliothek() / INDEX).read_text())
    except (OSError, ValueError):
        return {}


def _index_speichern(index: dict) -> None:
    neu = bibliothek() / (INDEX + ".neu")
    neu.write_text(json.dumps(index, ensure_ascii=False, indent=1))
    neu.replace(bibliothek() / INDEX)


def _wie_eltern(pfad: Path) -> None:
    """New files belong to whom the folder belongs, so they can be used on the network share."""
    st = pfad.parent.stat()
    os.chown(pfad, st.st_uid, st.st_gid)
    pfad.chmod(0o770 if pfad.is_dir() else 0o660)


def systemname(ordner: str) -> str:
    name = SYSTEME[ordner][0]
    return t(*name) if isinstance(name, tuple) else name


def _titel(datei: str) -> str:
    """"Tobu_Tobu_Girl (World) [!].gb" -> "Tobu Tobu Girl"."""
    name = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", Path(datei).stem)
    return re.sub(r"[_\s]+", " ", name).strip()[:120] or Path(datei).stem[:120]


def _dateiname(name: str) -> str:
    """Safe on every file system and between quotes; the ending stays."""
    name = re.sub(r"[^\w .,()\[\]!&'+-]", "_", Path(str(name)).name).strip(" .")
    stamm, punkt, endung = name.rpartition(".")
    if not punkt or not stamm.strip(" ._"):
        raise SpieleFehler(t("Diese Datei hat keinen brauchbaren Namen", "this file has no usable name"))
    return f"{stamm[:120].strip()}.{endung.lower()[:8]}"


def erkennen(pfad: Path, name: str, wunsch: str = "") -> str:
    """The system of a game by its ending; a ZIP is judged by the names inside."""
    endung = name.rsplit(".", 1)[-1].lower()
    if endung == "zip":
        try:
            with zipfile.ZipFile(pfad) as z:
                endungen = {n.rsplit(".", 1)[-1].lower() for n in z.namelist()[:2000]}
                gefunden = {ENDUNG[e] for e in endungen if e in ENDUNG}
                if endungen & {"exe", "com", "bat"}:
                    gefunden = {"dos"}
        except (zipfile.BadZipFile, OSError) as exc:
            raise SpieleFehler(t("Diese ZIP-Datei ist beschädigt", "this ZIP file is damaged")) from exc
        if wunsch in SYSTEME:
            return wunsch
        return gefunden.pop() if len(gefunden) == 1 else "fbneo"       # arcade games are ZIP files full of chips
    if endung not in ENDUNG:
        raise SpieleFehler(t(f"Mit „.{endung}“ kann der Mnemo-Boy nichts anfangen", f"Mnemo-Boy cannot use “.{endung}”"))
    return wunsch if wunsch in SYSTEME and endung in SYSTEME[wunsch][1].split() else ENDUNG[endung]


def _ablegen(quelle: Path, name: str, wunsch: str = "", felder: dict | None = None, bild: bytes = b"") -> dict:
    """Moves a complete file into the library. The same content is kept only once."""
    name = _dateiname(name)
    system = erkennen(quelle, name, wunsch)
    kennung = hashlib.sha256(quelle.read_bytes()).hexdigest()[:16]
    with _lock:
        index = _index()
        if kennung in index:
            quelle.unlink(missing_ok=True)
            return {**_oeffentlich(kennung, index[kennung]), "schon_da": True}
        ordner = bibliothek() / system
        if not ordner.exists():
            ordner.mkdir()
            _wie_eltern(ordner)
        ziel, n = ordner / name, 2
        while ziel.exists():
            ziel, n = ordner / f"{Path(name).stem} {n}{Path(name).suffix}", n + 1
        shutil.move(quelle, ziel)
        _wie_eltern(ziel)
        spiel = {"titel": _titel(name), "system": system, "datei": ziel.name, "groesse": ziel.stat().st_size, "seit": int(time.time()), "stern": False, **(felder or {})}
        if bild and (art := next((a for kopf, a in _BILDART.items() if bild.startswith(kopf)), None)):
            bilder = bibliothek() / BILDER
            bilder.mkdir(exist_ok=True)
            (bilder / f"{kennung}.{art}").write_bytes(bild)
            spiel["bild"] = art
        index[kennung] = spiel
        _index_speichern(index)
    return _oeffentlich(kennung, spiel)


def _oeffentlich(kennung: str, spiel: dict) -> dict:
    return {"id": kennung, **{f: spiel.get(f) for f in ("titel", "system", "datei", "groesse", "seit", "stern", "bild", "von", "lizenz", "seite", "frei", "text", "tasten", "jahr")}}


def _spiel(index: dict, kennung: str) -> dict:
    if not _ID.fullmatch(str(kennung)) or kennung not in index:
        raise SpieleFehler(t("Dieses Spiel gibt es nicht", "there is no such game"), 404)
    return index[kennung]


def datei(kennung: str) -> Path:
    s = _spiel(_index(), kennung)
    return bibliothek() / s["system"] / s["datei"]


def bild(kennung: str) -> Path:
    s = _spiel(_index(), kennung)
    pfad = bibliothek() / BILDER / f"{kennung}.{s.get('bild')}"
    if not s.get("bild") or not pfad.is_file():
        raise SpieleFehler(t("Kein Bild", "no picture"), 404)
    return pfad


def hochladen(name: str, wunsch: str, lesen, groesse: int) -> dict:
    if not 0 < groesse <= MAX_SPIEL:
        raise SpieleFehler(t("Die Datei ist zu groß (höchstens 256 MB)", "the file is too large (256 MB at most)"), 413)
    ort = bibliothek()
    if shutil.disk_usage(ort).free < groesse + MIN_FREI:
        raise SpieleFehler(t("Auf der Festplatte ist kein Platz mehr", "the disk is full"), 507)
    with tempfile.NamedTemporaryFile(dir=ort, prefix=".neu-", delete=False) as ziel:
        weg = Path(ziel.name)
        try:
            rest = groesse
            while rest:
                stueck = lesen(min(rest, 1024 * 1024))
                if not stueck:
                    raise SpieleFehler(t("Übertragung abgebrochen", "transfer broke off"))
                ziel.write(stueck)
                rest -= len(stueck)
            ziel.flush()
            return _ablegen(weg, name, wunsch)
        finally:
            weg.unlink(missing_ok=True)


def aendern(kennung: str, daten: dict) -> dict:
    with _lock:
        index = _index()
        s = _spiel(index, kennung)
        if isinstance(daten.get("titel"), str) and daten["titel"].strip():
            s["titel"] = re.sub(r"\s+", " ", daten["titel"]).strip()[:120]
        if isinstance(daten.get("stern"), bool):
            s["stern"] = daten["stern"]
        if isinstance(daten.get("tasten"), dict) and s["system"] == "dos":
            s["tasten"] = {k: v for k, v in daten["tasten"].items() if k in spiele_dos.KNOEPFE and v in spiele_dos.TASTEN}
        _index_speichern(index)
        return _oeffentlich(kennung, s)


def loeschen(kennung: str) -> dict:
    with _lock:
        index = _index()
        s = _spiel(index, kennung)
        (bibliothek() / s["system"] / s["datei"]).unlink(missing_ok=True)
        if s.get("bild"):
            (bibliothek() / BILDER / f"{kennung}.{s['bild']}").unlink(missing_ok=True)
        del index[kennung]
        _index_speichern(index)
    return {"ok": True}


def uebersicht() -> dict:
    index = _index()
    spiele = sorted((_oeffentlich(k, s) for k, s in index.items() if s.get("system") in SYSTEME), key=lambda s: s["titel"].lower())
    return {"spiele": spiele, "systeme": [{"id": s, "name": systemname(s)} for s in SYSTEME], "geraet": _adresse(), "auftrag": dict(_auftrag), "design": "vorher" in _einstellung(), "wartet": len(_einstellung().get("wartet") or [])}


# --- Free games (Homebrew Hub) -------------------------------------------------
def _holen(adresse: str, grenze: int) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(adresse, headers={"User-Agent": "Mnemosyneum"}), timeout=25) as r:
        if urllib.parse.urlsplit(r.url).hostname != urllib.parse.urlsplit(FREI).hostname:
            raise SpieleFehler(t("Unerwartete Weiterleitung", "unexpected redirect"), 502)
        daten = r.read(grenze + 1)
    if len(daten) > grenze:
        raise SpieleFehler(t("Die Datei ist zu groß", "the file is too large"), 413)
    return daten


def _frei_fragen(**fragen) -> dict:
    try:
        return json.loads(_holen(f"{FREI}/api/search?{urllib.parse.urlencode({k: v for k, v in fragen.items() if v})}", 4_000_000))
    except (OSError, ValueError) as exc:
        raise SpieleFehler(t("Die Sammlung freier Spiele antwortet gerade nicht", "the library of free games does not answer"), 502) from exc


def _frei_adresse(e: dict, name: str) -> str:
    return f"{FREI}/static/{urllib.parse.quote(str(e.get('basepath', '')))}/entries/{urllib.parse.quote(str(e['slug']))}/{urllib.parse.quote(name)}"


def _frei_datei(e: dict) -> str:
    """The file to play; "" if this entry has none the handheld could use."""
    dateien = [d for d in e.get("files") or [] if str(d.get("filename", "")).rsplit(".", 1)[-1].lower() in ENDUNG]
    dateien.sort(key=lambda d: (not d.get("default"), not d.get("playable")))
    return dateien[0]["filename"] if dateien else ""


def _frei_eintrag(e: dict) -> dict:
    leute = e.get("developer") or ""
    leute = leute if isinstance(leute, list) else [leute]
    seite = e.get("website") or e.get("repository") or ""
    seite = seite[0] if isinstance(seite, list) and seite else seite
    bilder = [str(b) for b in e.get("screenshots") or []]
    return {"slug": e["slug"], "titel": str(e.get("title") or e["slug"])[:120], "system": FREI_PLATTFORM.get(e.get("platform"), ""),
            "von": ", ".join(str(p.get("name", "") if isinstance(p, dict) else p) for p in leute)[:120],
            "lizenz": str(e.get("gameLicense") or e.get("license") or "")[:60], "text": str(e.get("description") or "")[:900],
            "seite": seite if str(seite).startswith("https://") else "", "bild": bilder[0] if bilder else "", "art": e.get("typetag") or ""}


def frei_suchen(suche: str = "", system: str = "", seite: int = 1) -> dict:
    klassiker = _dos_suchen(suche) if system in ("", "dos") else []
    if system == "dos":
        seite = max(1, int(seite))
        return {"treffer": klassiker[(seite - 1) * SEITE:seite * SEITE], "anzahl": len(klassiker), "seite": seite, "seiten": max(1, -(-len(klassiker) // SEITE))}
    plattform = next((p for p, s in FREI_PLATTFORM.items() if s == system), "")
    d = _frei_fragen(q=str(suche)[:80].strip(), platform=plattform, typetag="game", sort="rating" if not suche else "", order="desc" if not suche else "",
                     results=SEITE, page=max(1, min(int(seite), 200)))
    da = {s.get("frei") for s in _index().values()}
    treffer = [{**_frei_eintrag(e), "da": e["slug"] in da} for e in d.get("entries") or [] if e.get("slug") and _frei_datei(e)]
    if suche and int(d.get("page_current") or 1) == 1:              # the few classics that fit stand first
        treffer = klassiker[:20] + treffer
    return {"treffer": treffer, "anzahl": int(d.get("results") or 0) + (len(klassiker[:20]) if suche else 0), "seite": int(d.get("page_current") or 1), "seiten": int(d.get("page_total") or 1)}


def _dos_liste() -> list[dict]:
    return spiele_dos.katalog(bibliothek() / ".dos-katalog.json")


def _dos_eintrag(s: dict, da: set) -> dict:
    return {"slug": DOS + s["slug"], "titel": s["titel"], "system": "dos", "von": s["von"], "lizenz": spiele_dos.lizenz(s), "text": "", "jahr": s["jahr"],
            "seite": f"{spiele_dos.SEITE}/game/{urllib.parse.quote(s['seite'])}.html", "bild": "ja", "art": "game", "da": DOS + s["slug"] in da}


def _dos_suchen(suche: str) -> list[dict]:
    liste, da = _dos_liste(), {s.get("frei") for s in _index().values()}
    if suche:
        punkte = sorted(((spiele_dos.naehe(suche, s["titel"]), s) for s in liste), key=lambda p: -p[0])
        liste = [s for p, s in punkte if p >= .75]
    return [_dos_eintrag(s, da) for s in liste]


def _dos_spiel(slug: str) -> dict:
    s = next((s for s in _dos_liste() if DOS + s["slug"] == slug), None)
    if not s:
        raise SpieleFehler(t("Dieses Spiel gibt es nicht", "there is no such game"), 404)
    return s


def _modell(regeln: str, frage: str) -> dict:
    """The local chat model, always with the shared context size, else Ollama would load it anew."""
    import sys
    sys.path.insert(0, str(REPO / "scripts" / "rag"))
    import core
    koerper = {"model": core.ANSWER_MODEL, "think": False, "stream": False, "format": "json", "messages": [{"role": "system", "content": regeln}, {"role": "user", "content": frage}],
               "options": {"num_ctx": core.ANSWER_NUM_CTX, "num_predict": 400, "temperature": 0}}
    anfrage = urllib.request.Request(f"{core.OLLAMA_URL}/api/chat", data=json.dumps(koerper).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=90) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


def vorschlagen(wunsch: str) -> dict:
    """Free games that fit a wish in plain words, chosen by the local model from the kept list."""
    wunsch = str(wunsch or "").strip()[:300]
    if len(wunsch) < 3:
        raise SpieleFehler(t("Schreib kurz, was du spielen willst", "write briefly what you want to play"))
    da = {s.get("frei") for s in _index().values()}
    return {"treffer": [_dos_eintrag(s, da) for s in spiele_dos.aehnliche(wunsch, _dos_liste(), _modell)]}


def _frei_genau(slug: str) -> dict:
    if not re.fullmatch(r"[\w.-]{1,120}", str(slug)):
        raise SpieleFehler(t("Dieses Spiel gibt es nicht", "there is no such game"), 404)
    try:
        e = json.loads(_holen(f"{FREI}/api/entry/{urllib.parse.quote(slug)}.json", 1_000_000))
    except (OSError, ValueError) as exc:
        raise SpieleFehler(t("Die Sammlung freier Spiele antwortet gerade nicht", "the library of free games does not answer"), 502) from exc
    if e.get("slug") != slug or not _frei_datei(e):
        raise SpieleFehler(t("Dieses Spiel gibt es nicht", "there is no such game"), 404)
    return e


def frei_bild(slug: str) -> tuple[bytes, str]:
    """A picture of the free library, fetched by the server: the browser talks to nobody else."""
    if slug.startswith(DOS):
        daten = spiele_dos.beschreibung(_dos_spiel(slug))[1]
    else:
        e = _frei_genau(slug)
        if not (name := _frei_eintrag(e)["bild"]):
            raise SpieleFehler(t("Kein Bild", "no picture"), 404)
        try:
            daten = _holen(_frei_adresse(e, name), MAX_BILD)
        except OSError as exc:
            raise SpieleFehler(t("Kein Bild", "no picture"), 404) from exc
    art = next((a for kopf, a in _BILDART.items() if daten.startswith(kopf)), None)
    if not art:
        raise SpieleFehler(t("Kein Bild", "no picture"), 404)
    return daten, art


def frei_holen(slug: str, aufspielen: bool = False) -> dict:
    """A free game into the library and, if wanted, straight on to the handheld."""
    spiel = _dos_holen(slug) if str(slug).startswith(DOS) else _hub_holen(slug)
    return {**spiel, **aufspielen_oder_merken([spiel["id"]])} if aufspielen else spiel


# --- Waiting for the handheld --------------------------------------------------------
# It is switched off most of the time. What should go on to it waits here and follows by itself.
def aufspielen_oder_merken(kennungen: list) -> dict:
    index = _index()
    for k in kennungen or []:
        _spiel(index, k)
    if not kennungen:
        raise SpieleFehler(t("Kein Spiel gewählt", "no game chosen"))
    with _lock:
        _merken(wartet=list(dict.fromkeys([*(_einstellung().get("wartet") or []), *kennungen]))[:500])
    return {"unterwegs": nachliefern()}


def nachliefern() -> bool:
    """Sends what waits if the device is there now. What did not arrive keeps waiting."""
    wartet, index = _einstellung().get("wartet") or [], _index()
    offen = [k for k in wartet if k in index]
    if not offen or _auftrag.get("laeuft"):
        return False
    try:
        senden(offen)
        return True
    except SpieleFehler:
        return False


def _erreichbar() -> bool:
    try:
        socket.create_connection((_ip(), 445), timeout=6).close()
        return True
    except (SpieleFehler, OSError):
        return False


def listen_pruefen() -> None:
    """Each time the handheld is switched on: are our titles and pictures still in its lists? When its
    menu ends after a game was played, it writes the list as it had read it at the start (2026-12-29)."""
    dort = {(g["system"], g["datei"]) for g in geraet()["spiele"]}
    spiele = [{**s, "kennung": k} for k, s in _index().items() if (s["system"], s["datei"]) in dort]
    if spiele and not _auftrag.get("laeuft"):
        _im_hintergrund(t("Bilder und Namen auf dem Mnemo-Boy werden geprüft", "checking pictures and names on Mnemo-Boy"), sorted({s["system"] for s in spiele}),
                        lambda system: _spielliste(system, [s for s in spiele if s["system"] == system]))


def _angekommen(kennung: str) -> None:
    with _lock:
        if kennung in (alle := _einstellung().get("wartet") or []):
            _merken(wartet=[k for k in alle if k != kennung])


def schleife() -> None:
    """Started once by job_api.py."""
    war_da = False
    while True:
        time.sleep(90)
        try:
            da = bool(_index()) and _erreichbar()
            if da and not nachliefern() and not war_da:
                listen_pruefen()
            war_da = da
        except Exception as exc:  # noqa: BLE001 -- the next round tries again
            print(f"[spiele] {type(exc).__name__}", flush=True)


def _dos_holen(slug: str) -> dict:
    s = _dos_spiel(slug)
    try:
        d = spiele_dos.holen(s, _modell)
    except (OSError, zipfile.BadZipFile, spiele_dos.DosFehler) as exc:
        raise SpieleFehler(t("Das Spiel ließ sich nicht laden", "the game could not be loaded"), 502) from exc
    felder = {"titel": s["titel"], "von": s["von"], "lizenz": spiele_dos.lizenz(s), "seite": f"{spiele_dos.SEITE}/game/{urllib.parse.quote(s['seite'])}.html", "text": d["text"],
              "frei": slug, "tasten": d["tasten"], "jahr": s["jahr"]}
    with tempfile.NamedTemporaryFile(dir=bibliothek(), prefix=".neu-", delete=False) as f:
        weg = Path(f.name)
        f.write(d["inhalt"])
    try:
        return _ablegen(weg, d["datei"], "dos", felder, d["bild"])
    finally:
        weg.unlink(missing_ok=True)


def _hub_holen(slug: str) -> dict:
    e = _frei_genau(slug)
    try:
        inhalt = _holen(_frei_adresse(e, _frei_datei(e)), MAX_SPIEL)
    except OSError as exc:
        raise SpieleFehler(t("Das Spiel ließ sich nicht laden", "the game could not be loaded"), 502) from exc
    try:
        cover = frei_bild(slug)[0]
    except SpieleFehler:
        cover = b""
    angaben = _frei_eintrag(e)
    felder = {"titel": angaben["titel"], "von": angaben["von"], "lizenz": angaben["lizenz"], "seite": angaben["seite"], "text": angaben["text"], "frei": slug}
    with tempfile.NamedTemporaryFile(dir=bibliothek(), prefix=".neu-", delete=False) as f:
        weg = Path(f.name)
        f.write(inhalt)
    try:
        return _ablegen(weg, _frei_datei(e), angaben["system"], felder, cover)
    finally:
        weg.unlink(missing_ok=True)


# --- The handheld ----------------------------------------------------------------
def _einstellung() -> dict:
    try:
        return json.loads(EINSTELLUNG.read_text())
    except (OSError, ValueError):
        return {}


def _merken(**werte) -> None:
    EINSTELLUNG.write_text(json.dumps({**_einstellung(), **werte}, indent=2, ensure_ascii=False) + "\n")


def _adresse() -> str:
    return str(_einstellung().get("geraet") or "recalbox.local")


def _namen() -> list[str]:
    """Names to ask for. A Recalbox in a GPi Case calls itself RECALBOXGPI."""
    return [_adresse()] if _einstellung().get("geraet") else ["recalbox.local", "recalboxgpi.local"]


def adresse_setzen(name: str) -> dict:
    name = str(name or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,80}", name):
        raise SpieleFehler(t("Diese Adresse sieht nicht richtig aus", "this address does not look right"))
    _merken(geraet=name, zuletzt="")
    return {"geraet": name}


def _ip() -> str:
    """Address of the device, in the home network only. A .local name is answered by the device itself
    and gets lost now and then in the Wi-Fi; then the address it had last is tried."""
    ip = ""
    for name in _namen() * 2:
        try:
            ip = socket.getaddrinfo(name, 445, socket.AF_INET)[0][4][0]
            break
        except OSError:
            continue
    zuletzt = str(_einstellung().get("zuletzt") or "")
    if not ip and zuletzt:
        try:
            socket.create_connection((zuletzt, 445), timeout=6).close()
            ip = zuletzt
        except OSError:
            pass
    if not ip:
        raise SpieleFehler(t("Der Mnemo-Boy ist nicht da. Ist er an und im WLAN?", "Mnemo-Boy is not there. Is it on and in the Wi-Fi?"), 409)
    if not ipaddress.ip_address(ip).is_private:
        raise SpieleFehler(t("Diese Adresse liegt nicht im Heimnetz", "this address is not in the home network"))
    if ip != zuletzt:
        _merken(zuletzt=ip)
    return ip


def _smb(befehle: list[str], zeit: int = 60) -> str:
    """Commands on the open share of the device. Every name in them passed _NAME before.
    A single step may take a quarter of the time: smbclient sends a large file in many parts at once,
    and over the slow Wi-Fi of a Pi Zero 15 s were not enough for 10 MB (2026-12-29)."""
    try:
        r = subprocess.run(["smbclient", "-N", f"//{_ip()}/share", "-t", str(max(15, zeit // 4)), "-c", "; ".join(befehle)], capture_output=True, text=True, timeout=zeit)
    except FileNotFoundError as exc:
        raise SpieleFehler(t("Auf dem Server fehlt das Programm smbclient", "the program smbclient is missing on the server"), 503) from exc
    except subprocess.TimeoutExpired as exc:
        raise SpieleFehler(t("Der Mnemo-Boy antwortet nicht mehr", "Mnemo-Boy stopped answering"), 504) from exc
    if r.returncode or "NT_STATUS_" in r.stdout + r.stderr:
        fehler = re.search(r"NT_STATUS_\w+", r.stdout + r.stderr)
        raise SpieleFehler(t("Der Mnemo-Boy ist nicht erreichbar", "Mnemo-Boy cannot be reached") + (f" ({fehler[0]})" if fehler else ""), 409)
    return r.stdout


def _zeilen(ausgabe: str) -> list[tuple[str, str, int]]:
    """(folder, file, size) of a recursive listing by smbclient."""
    aus, ordner = [], ""
    for zeile in ausgabe.splitlines():
        if zeile.startswith("\\"):
            ordner = zeile.strip().removeprefix("\\roms").strip("\\")
        elif (m := re.match(r"^  (.+?)\s{2,}([A-Z]*)\s+([0-9]+)  \w{3} \w{3}", zeile)) and "D" not in m[2]:
            aus.append((ordner, m[1], int(m[3])))
    return aus


def geraet() -> dict:
    """The games on the device and its free space."""
    ausgabe = _smb(["cd roms", "recurse ON", "ls"], 90)
    frei = re.search(r"of size ([0-9]+)\. ([0-9]+) blocks available", ausgabe)
    spiele = [{"system": s, "datei": d, "groesse": g, "titel": _titel(d)} for s, d, g in _zeilen(ausgabe)
              if s in SYSTEME and d.rsplit(".", 1)[-1].lower() in {*SYSTEME[s][1].split(), "zip"}]
    bekannt = {(s["system"], s["datei"]) for s in _index().values()}
    for s in spiele:
        s["hier"] = (s["system"], s["datei"]) in bekannt
    return {"spiele": spiele, "frei": int(frei[1]) * int(frei[2]) if frei else 0}


def _mit_geduld(befehle: list[str], zeit: int) -> None:
    """The Wi-Fi of the handheld drops now and then; writing again starts the file from the beginning."""
    for versuch in range(3):
        try:
            _smb(befehle, zeit)
            return
        except SpieleFehler:
            if versuch == 2:
                raise
            time.sleep(4)


def _im_hintergrund(text: str, schritte: list, tun) -> dict:
    """One transfer at a time; the page asks for the state."""
    with _lock:
        if _auftrag.get("laeuft"):
            raise SpieleFehler(t("Es läuft schon eine Übertragung", "a transfer is already running"), 409)
        _auftrag.clear()
        _auftrag.update(laeuft=True, text=text, fertig=0, gesamt=len(schritte), fehler="")

    def lauf():
        try:
            for s in schritte:
                tun(s)
                _auftrag["fertig"] += 1
        except Exception as exc:  # noqa: BLE001 -- the page has to learn why it stopped
            _auftrag["fehler"] = str(exc) if isinstance(exc, SpieleFehler) else t("Unerwarteter Fehler", "unexpected error")
        finally:
            _auftrag["laeuft"] = False
    threading.Thread(target=lauf, name="spiele", daemon=True).start()
    return dict(_auftrag)


def senden(kennungen: list) -> dict:
    """Games of the library onto the device."""
    index = _index()
    spiele = [{**_spiel(index, k), "kennung": k} for k in kennungen or []][:500]
    if not spiele:
        raise SpieleFehler(t("Kein Spiel gewählt", "no game chosen"))
    dort = {(g["system"], g["datei"]): g["groesse"] for g in geraet()["spiele"]}      # also answers at once if nobody is there

    def eins(s: dict):
        _beilagen(s)
        alt = dort.get((s["system"], s["datei"]))
        if alt == s["groesse"]:
            return _angekommen(s["kennung"])
        # First under another name: a broken transfer must not look like a game.
        _mit_geduld([f'cd "roms/{s["system"]}"', f'put "{bibliothek() / s["system"] / s["datei"]}" "{s["datei"]}.teil"',
              *([f'del "{s["datei"]}"'] if alt is not None else []), f'rename "{s["datei"]}.teil" "{s["datei"]}"'], 600)
        _angekommen(s["kennung"])
    listen = [lambda s=s: _spielliste(s, [g for g in spiele if g["system"] == s]) for s in sorted({g["system"] for g in spiele})]
    return _im_hintergrund(t("Spiele werden auf den Mnemo-Boy kopiert", "copying games to Mnemo-Boy"), [*(lambda s=s: eins(s) for s in spiele), *listen], lambda tun: tun())


def _beilagen(s: dict) -> None:
    """What stands beside a DOS game on the device: buttons as keys, and that the emulator leaves them alone."""
    if s["system"] != "dos":
        return
    texte = {".p2k.cfg": spiele_dos.tastendatei(s["titel"], s.get("tasten") or spiele_dos.STANDARD), ".core.cfg": spiele_dos.KERN, ".retroarch.cfg": spiele_dos.RETROARCH}
    with tempfile.TemporaryDirectory(prefix="mnemo-boy-") as ordner:
        for endung, text in texte.items():
            (Path(ordner) / endung[1:]).write_text(text)
        _mit_geduld(['cd "roms/dos"', *(f'put "{Path(ordner) / e[1:]}" "{s["datei"]}{e}"' for e in texte)], 120)


def _spielliste(system: str, spiele: list[dict]) -> None:
    """Title, picture and description into gamelist.xml of the device, so its menu shows more than file names.
    Entries of other games stay as they are."""
    with tempfile.TemporaryDirectory(prefix="mnemo-boy-") as ordner:
        datei, bilder = Path(ordner) / "gamelist.xml", []
        try:
            _smb([f'cd "roms/{system}"', f'get gamelist.xml "{datei}"'])
            wurzel = ET.parse(datei).getroot()
        except (SpieleFehler, ET.ParseError, OSError):
            wurzel = ET.Element("gameList")                    # none there yet
        neu = False
        for s in spiele:
            kennung = s["kennung"]
            eintrag = next((g for g in wurzel.findall("game") if (g.findtext("path") or "").removeprefix("./") == s["datei"]), None)
            if eintrag is None:
                eintrag = ET.SubElement(wurzel, "game")
            felder = {"path": s["datei"], "name": s["titel"], "desc": s.get("text") or "", "developer": s.get("von") or "", "releasedate": f"{s['jahr']}0101T000000" if s.get("jahr") else ""}
            quelle = bibliothek() / BILDER / f"{kennung}.{s.get('bild')}"
            if s.get("bild") in ("png", "jpg") and quelle.is_file():
                felder["image"] = f"media/mnemo/{kennung}.{s['bild']}"
                if (eintrag.findtext("image") or "").removeprefix("./") != felder["image"]:
                    bilder.append(f'put "{quelle}" "{kennung}.{s["bild"]}"')
            for name, wert in felder.items():
                if wert and (eintrag.findtext(name) or "").strip().removeprefix("./") != wert.strip():
                    knoten, neu = eintrag.find(name), True
                    (knoten if knoten is not None else ET.SubElement(eintrag, name)).text = wert
        if not neu:
            return
        ET.indent(wurzel)
        ET.ElementTree(wurzel).write(datei, encoding="utf-8", xml_declaration=True)
        if bilder:
            for ordnername in ("media", "media/mnemo"):
                try:
                    _smb([f'cd "roms/{system}"', f'mkdir "{ordnername}"'])
                except SpieleFehler:
                    pass                                       # it exists already
            _mit_geduld([f'cd "roms/{system}/media/mnemo"', *bilder], 300)
        _mit_geduld([f'cd "roms/{system}"', f'put "{datei}" gamelist.xml'], 120)


def _auf_geraet(system: str, name: str) -> tuple[str, str]:
    if system not in SYSTEME or not _NAME.fullmatch(str(name)) or name in (".", ".."):
        raise SpieleFehler(t("Dieses Spiel gibt es nicht", "there is no such game"), 404)
    return system, name


def zurueckholen(system: str, name: str) -> dict:
    """A game from the device into the library."""
    system, name = _auf_geraet(system, name)
    with tempfile.TemporaryDirectory(dir=bibliothek(), prefix=".neu-") as ordner:
        ziel = Path(ordner) / "spiel"
        _smb([f'cd "roms/{system}"', f'get "{name}" "{ziel}"'], 600)
        return _ablegen(ziel, name, system)


def auf_geraet_loeschen(system: str, name: str) -> dict:
    system, name = _auf_geraet(system, name)
    _smb([f'cd "roms/{system}"', f'del "{name}"'])
    return {"ok": True}


def staende_sichern() -> dict:
    """The saved games of the device onto the server, one folder per day."""
    ziel = bibliothek() / STAENDE / time.strftime("%Y-%m-%d")
    ziel.mkdir(parents=True, exist_ok=True)
    _smb(["cd saves", f'lcd "{ziel}"', "recurse ON", "prompt OFF", "mget *"], 600)
    return {"anzahl": sum(p.is_file() for p in ziel.rglob("*")), "tag": ziel.name}


# --- The design on the handheld ------------------------------------------------------
def _conf_aendern(text: str, werte: dict) -> tuple[str, dict]:
    """recalbox.conf with new values, and the old ones; None if a line was missing or commented out."""
    zeilen, vorher = text.split("\n"), {}
    for name, wert in werte.items():
        vorher[name], neu = None, None if wert is None else f"{name}={wert}"
        for i, z in enumerate(zeilen):
            if z.startswith(name + "="):
                vorher[name] = z.split("=", 1)[1]
                zeilen[i] = neu if neu is not None else ";" + z
                break
        else:
            if neu is not None:
                zeilen[-1:] = [neu, ""] if not zeilen[-1] else [zeilen[-1], neu, ""]
    return "\n".join(zeilen), vorher


def _conf_auf_geraet(werte: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="mnemo-boy-") as ordner:
        conf = Path(ordner) / "recalbox.conf"
        _smb(["cd system", f'get recalbox.conf "{conf}"'])
        alt = conf.read_bytes().decode("utf-8", "surrogateescape")      # every other byte stays as it is
        sicherung = bibliothek() / STAENDE / "recalbox.conf"            # the first one, from before the design
        if not sicherung.exists():
            sicherung.parent.mkdir(exist_ok=True)
            shutil.copyfile(conf, sicherung)
        neu, vorher = _conf_aendern(alt, werte)
        conf.write_bytes(neu.encode("utf-8", "surrogateescape"))
        _smb(["cd system", f'put "{conf}" recalbox.conf'])
    return vorher


def design(zurueck: bool = False) -> dict:
    """Theme, music and start film onto the device; ``zurueck`` chooses the former ones again.
    The files stay there, so nothing on the device is ever deleted."""
    vorher = _einstellung().get("vorher")
    if zurueck:
        if vorher is None:
            raise SpieleFehler(t("Das Design ist nicht aufgespielt", "the design is not installed"), 409)
        _conf_auf_geraet(vorher)
        _merken(vorher=None)
        EINSTELLUNG.write_text(json.dumps({k: v for k, v in _einstellung().items() if v is not None}, indent=2, ensure_ascii=False) + "\n")
        return {"ok": True}
    _ip()

    deutsch = t(["--deutsch"], [])                                     # the language of the page, asked here and not in the thread

    def bauen():
        r = subprocess.run(["python3", "-B", str(DESIGN), "--alles", *deutsch, str(DESIGN_FERTIG)], capture_output=True, text=True, timeout=900)
        if r.returncode:
            raise SpieleFehler(t("Das Design ließ sich nicht bauen", "the design could not be built") + ": " + (r.stderr.strip().splitlines() or ["?"])[-1][:160], 500)

    def kopieren(ordner: str):
        _mit_geduld(["recurse ON", "prompt OFF", f'lcd "{DESIGN_FERTIG}"', f"mput {ordner}"], 900)

    def einstellen():
        alt = _conf_auf_geraet(DESIGN_WERTE)
        if _einstellung().get("vorher") is None:                        # a second run must not remember our own values
            _merken(vorher=alt)
    schritte = [bauen, lambda: kopieren("themes"), lambda: kopieren("bootvideos"), lambda: kopieren("music"), einstellen]
    return _im_hintergrund(t("Das Design wird aufgespielt (etwa zwei Minuten)", "installing the design (about two minutes)"), schritte, lambda s: s())
