"""Collect words from podcasts, spoken by different voices or by a certain person (ADR-0225).

"Take the word 'Spion' from several podcasts": search episodes that are about it, listen to
them, cut every place where the word is said, tell the voices apart and find out from the
announcement who is speaking. The clean ones go straight into the sound library (or wait as
proposals, if "direkt" is off).

"Schneide 'Kaffee', gesprochen von Olli Muster, aus der aktuellen Folge Gemischtes Hack":
befehl() understands such a sentence, finds podcast and episode and cuts the best place.

Used by job_api.py (/v1/ton/sammlungen...), page /tonbibliothek.html. Every episode runs through
ton_manager's sandbox and is deleted right after listening.

Who speaks: the names come from what is said in the episode ("Ich bin ...", "sagt Historiker
..."), read by the local model and checked against the text, and are marked as a guess. Without
such a sentence there is no name, only the role. A voice print only
separates the voices WITHIN one episode; it is never compared with known people and not kept.

State: /var/lib/mnemo-ton/sammlungen/<id>/ (sammlung.json, <n>.mp3), deleted after two weeks.
"""
from __future__ import annotations

import html
import json
import re
import secrets
import shutil
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from pathlib import Path

import ton_manager as tm
import wissen_manager
import wissen_worker
from sprache import t

# --- Configuration -----------------------------------------------------------
SAMMLUNGEN = Path("/var/lib/mnemo-ton-sammlungen")
HALTBAR = 14 * 86400
MAX_FOLGEN = 30                    # per collection
MAX_DAUER = 2 * 3600               # seconds of one episode offered by the search
JE_STIMME = 2                      # proposals per voice and episode: variety, not repetition
MIN_SICHER = 0.6                   # certainty of the recognised word
DIREKT_SICHER = 0.85               # from here on without listening first; 24 of 24 were right at this level
GLEICHE_STIMME = 0.45              # similarity of two voice prints, measured with real podcasts
RAND = 0.08                        # seconds of silence kept around a word, if there is any
VORSCHLAEGE = 40                   # episodes offered by the search
_ID = re.compile(r"^[0-9a-f]{16}$")

_lock = threading.RLock()
_laufend: set[str] = set()


# --- Finding episodes ----------------------------------------------------------------------
def _json(url: str):
    anfrage = urllib.request.Request(url, headers={"User-Agent": "Mnemosyneum/1.0"})
    with urllib.request.urlopen(anfrage, timeout=20) as r:
        return json.loads(r.read(8_000_000))


def _klar(text) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()


def _apple(wort: str) -> list[dict]:
    daten = _json("https://itunes.apple.com/search?media=podcast&entity=podcastEpisode&country=DE&limit=100&term=" + urllib.parse.quote(wort))
    return [{"titel": _klar(e.get("trackName")), "podcast": _klar(e.get("collectionName")), "adresse": e.get("episodeUrl"),
             "dauer": (e.get("trackTimeMillis") or 0) // 1000, "datum": str(e.get("releaseDate") or "")[:10],
             "beschreibung": _klar(e.get("description"))[:1500]} for e in daten.get("results", [])]


def _fyyd(wort: str) -> list[dict]:
    daten = _json("https://api.fyyd.de/0.2/search/episode?count=50&term=" + urllib.parse.quote(wort)).get("data", [])
    return [{"titel": _klar(e.get("title")), "podcast": "", "adresse": e.get("enclosure"), "dauer": e.get("duration") or 0,
             "datum": str(e.get("pubdate") or "")[:10], "beschreibung": _klar(e.get("description"))[:1500], "podcast_nr": e.get("podcast_id")} for e in daten]


def _deutsch(text: str) -> bool:
    woerter = re.findall(r"\w+", text.lower())
    return sum(w in {"der", "die", "das", "und", "ist", "ein", "eine", "nicht", "mit", "für", "von", "wie", "im", "über", "auf"} for w in woerter) >= max(2, len(woerter) // 25)


def suchen(wort: str) -> dict:
    """Episodes that probably say the word, from as many different podcasts as possible.
    Only the word itself goes to the two podcast directories."""
    wort = _wort_pruefen(wort)
    gefunden: list[dict] = []
    with ThreadPoolExecutor(2) as pool:
        for auftrag in [pool.submit(_apple, wort), pool.submit(_fyyd, wort)]:
            try:
                gefunden += auftrag.result()
            except Exception:  # noqa: BLE001 -- one directory is enough
                continue
    if not gefunden:
        raise tm.TonFehler(t("Die Podcast-Verzeichnisse antworten gerade nicht", "the podcast directories do not answer right now"), 503)
    stamm = tm._stamm(wort.split()[0])
    gut, je_podcast, gesehen = [], {}, set()
    for f in sorted(gefunden, key=lambda f: (stamm not in f["titel"].lower(), stamm not in f["beschreibung"].lower())):
        if not f["adresse"] or f["adresse"].split("?")[0] in gesehen or not 60 <= (f["dauer"] or 600) <= MAX_DAUER or not _deutsch(f["titel"] + " " + f["beschreibung"]):
            continue
        name = f["podcast"] or str(f.get("podcast_nr"))
        if je_podcast.get(name, 0) >= 2:
            continue
        je_podcast[name] = je_podcast.get(name, 0) + 1
        gesehen.add(f["adresse"].split("?")[0])
        gut.append({k: v for k, v in f.items() if k != "podcast_nr"})
    # First one of every podcast, then the second ones.
    gut.sort(key=lambda f, zahl={}: zahl.setdefault(f["podcast"], []).append(1) or len(zahl[f["podcast"]]) if f["podcast"] else 2)
    return {"wort": wort, "folgen": gut[:VORSCHLAEGE]}


def _wort_pruefen(wort) -> str:
    wort = " ".join(re.findall(r"[\w'-]+", str(wort or "")))[:60]
    if len(wort) < 2:
        raise tm.TonFehler(t("Bitte ein Wort eingeben", "please enter a word"))
    return wort


# --- Collections ------------------------------------------------------------------------------
def _ordner(kennung: str) -> Path:
    if not _ID.match(kennung or "") or not (SAMMLUNGEN / kennung / "sammlung.json").is_file():
        raise tm.TonFehler(t("Diese Sammlung gibt es nicht mehr", "this collection is gone"), 404)
    return SAMMLUNGEN / kennung


def _laden(kennung: str) -> dict:
    return json.loads((_ordner(kennung) / "sammlung.json").read_text())


def _speichern(s: dict) -> None:
    datei = SAMMLUNGEN / s["id"] / "sammlung.json"
    tmp = datei.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False))
    tmp.replace(datei)


def _aendern(kennung: str, tun) -> dict:
    """Read, change, write as one step: the page and the listening thread both write."""
    with _lock:
        s = _laden(kennung)
        tun(s)
        _speichern(s)
        return s


def starten(wort: str, folgen: list, beugung: bool = True, direkt: bool = True, umfang: str = "wort", sprecher: str = "", nur_beste: bool = False) -> dict:
    """beugung: "Spione" and "Spions" count as well. direkt: straight into the library.
    umfang: "wort" or the whole "satz" around it. sprecher: only this person.
    nur_beste: one clip instead of all."""
    wort = _wort_pruefen(wort)
    liste = []
    for f in (folgen if isinstance(folgen, list) else [])[:MAX_FOLGEN]:
        url = str((f or {}).get("adresse") or "")
        if urllib.parse.urlsplit(url).scheme in ("http", "https"):
            liste.append({"adresse": url, "stand": "offen", "anzahl": 0, "titel": _klar(f.get("titel"))[:300], "podcast": _klar(f.get("podcast"))[:200],
                          "datum": str(f.get("datum") or "")[:10], "beschreibung": _klar(f.get("beschreibung"))[:1500]})
    if not liste:
        raise tm.TonFehler(t("Bitte mindestens eine Folge wählen", "please choose at least one episode"))
    kennung = secrets.token_hex(8)
    (SAMMLUNGEN / kennung).mkdir(mode=0o700, parents=True)
    _speichern({"id": kennung, "wort": wort, "beugung": bool(beugung), "direkt": bool(direkt), "umfang": "satz" if umfang == "satz" else "wort",
                "sprecher": _klar(sprecher)[:80], "nur_beste": bool(nur_beste), "stand": "laeuft", "erstellt": time.time(), "folgen": liste, "treffer": [], "naechster": 1})
    _anstossen(kennung)
    return {"id": kennung}


def sammlung(kennung: str) -> dict:
    s = _laden(kennung)
    for f in s["folgen"]:
        f.pop("beschreibung", None)
    return s


def sammlungen() -> list[dict]:
    aus = []
    for datei in SAMMLUNGEN.glob("*/sammlung.json"):
        s = json.loads(datei.read_text())
        aus.append({"id": s["id"], "wort": s["wort"], "stand": s["stand"], "erstellt": s["erstellt"], "treffer": len(s["treffer"]), "gespeichert": s.get("gespeichert", 0),
                    "fertig": sum(f["stand"] not in ("offen", "laeuft") for f in s["folgen"]), "folgen": len(s["folgen"])})
    return sorted(aus, key=lambda s: -s["erstellt"])


def anhalten(kennung: str) -> dict:
    _aendern(kennung, lambda s: s.update(stand="gestoppt"))
    return {"ok": True}


def weiter(kennung: str) -> dict:
    _aendern(kennung, lambda s: s.update(stand="laeuft"))
    _anstossen(kennung)
    return {"ok": True}


def verwerfen(kennung: str) -> dict:
    shutil.rmtree(_ordner(kennung), ignore_errors=True)
    return {"ok": True}


def treffer_datei(kennung: str, nummer: int) -> Path:
    pfad = _ordner(kennung) / f"{int(nummer)}.mp3"
    if not pfad.is_file():
        raise tm.TonFehler(t("Diesen Ton gibt es nicht", "there is no such sound"), 404)
    return pfad


def uebernehmen(kennung: str, nummern: list, sprecher: dict | None = None) -> dict:
    """Put the chosen proposals into the library. sprecher: corrected names {number: name}."""
    s, ordner, neu = _laden(kennung), _ordner(kennung), 0
    for tr in s["treffer"]:
        if tr["nr"] not in nummern or tr.get("uebernommen"):
            continue
        f = s["folgen"][tr["folge"]]
        name = str((sprecher or {}).get(str(tr["nr"]), tr.get("sprecher") or "")).strip()[:120]
        titel = s["wort"] if s["umfang"] == "wort" else f"Satz mit {s['wort']}"
        felder = tm._felder({"titel": f"{titel} – {name or f['podcast'] or f['titel']}", "art": "sprache", "beschreibung": f"„{tr['satz']}“",
                             "merkmale": [s["wort"], "Wort", *([name] if name else []), *([f["podcast"]] if f["podcast"] else [])]})
        tm.ablegen(ordner / f"{tr['nr']}.mp3", felder, {
            "titel": f["titel"], "von": f["podcast"], "sprecher": name, "adresse": f["adresse"], "lizenz": "", "datum": f["datum"],
            "geladen": time.strftime("%Y-%m-%d"), "stelle": [tr["von"], tr["bis"]]}, tr["gesagt"], tr["bis"] - tr["von"])
        neu += 1
    fertig = set(nummern)
    _aendern(kennung, lambda s: [tr.update(uebernommen=True) for tr in s["treffer"] if tr["nr"] in fertig])
    return {"uebernommen": neu}


# --- Listening, one episode after the other --------------------------------------------------------
def _anstossen(kennung: str) -> None:
    with _lock:
        if kennung in _laufend:
            return
        _laufend.add(kennung)
    threading.Thread(target=_durchgehen, args=(kennung,), name="ton-sammeln", daemon=True).start()


def fortsetzen() -> None:
    """After a restart of the Job API: clean up and go on where it stopped."""
    for datei in SAMMLUNGEN.glob("*/sammlung.json"):
        s = json.loads(datei.read_text())
        if time.time() - datei.stat().st_mtime > HALTBAR:
            shutil.rmtree(datei.parent, ignore_errors=True)
        elif s["stand"] == "laeuft":
            _aendern(s["id"], lambda s: [f.update(stand="offen") for f in s["folgen"] if f["stand"] == "laeuft"])
            _anstossen(s["id"])


def _durchgehen(kennung: str) -> None:
    try:
        while True:
            s = _laden(kennung)
            nummer = next((i for i, f in enumerate(s["folgen"]) if f["stand"] == "offen"), None)
            if s["stand"] != "laeuft" or nummer is None:
                break
            _aendern(kennung, lambda s: s["folgen"][nummer].update(stand="laeuft"))
            try:
                stand = _folge(kennung, s, nummer)
            except Exception:  # noqa: BLE001 -- one broken episode must not end the collection
                stand = "fehler"
            _aendern(kennung, lambda s: s["folgen"][nummer].update(stand=stand))
        s = _laden(kennung)
        if s["stand"] == "laeuft":
            gespeichert = _direkt_speichern(kennung, s) if s["direkt"] else 0
            _aendern(kennung, lambda s: s.update(stand="fertig", gespeichert=gespeichert))
            _bescheid(_laden(kennung), gespeichert)
    except tm.TonFehler:
        pass                                                      # thrown away meanwhile
    finally:
        with _lock:
            _laufend.discard(kennung)


def _direkt_speichern(kennung: str, s: dict) -> int:
    gut = [tr for tr in s["treffer"] if tr["sicher"] >= DIREKT_SICHER and not tr.get("uebernommen") and (not s["sprecher"] or tr["passt"])]
    if s["nur_beste"]:
        gut = sorted(gut, key=lambda tr: -tr["guete"])[:1]
    return uebernehmen(kennung, [tr["nr"] for tr in gut])["uebernommen"] if gut else 0


def _bescheid(s: dict, gespeichert: int) -> None:
    """What came of it, on the ways chosen on the page "Mitteilungen". Runs without a request,
    so in German; the word is the owner's own and the page behind it shows the rest."""
    wer = f" von {s['sprecher']}" if s["sprecher"] else ""
    if gespeichert:
        text = f"„{s['wort']}“{wer} ist in der Tonbibliothek" + (f": {gespeichert} Töne." if gespeichert > 1 else ".")
    elif s["treffer"] and s["sprecher"] and s.get("stimme_da"):
        andere = sorted({tr["sprecher"] for tr in s["treffer"] if tr["sprecher"]})
        text = f"„{s['wort']}“ sagt dort nicht {s['sprecher']}" + (f", sondern {' und '.join(andere)}" if andere else "") + ". Die Stellen findest du auf der Seite."
    elif s["treffer"] and s["sprecher"]:
        text = f"„{s['wort']}“ kommt vor, aber ich bin nicht sicher, wo {s['sprecher']} spricht. Hör bitte kurz rein."
    elif s["treffer"]:
        text = f"„{s['wort']}“: {len(s['treffer'])} Vorschläge zum Anhören."
    elif all(f["stand"] == "fehler" for f in s["folgen"]):
        text = f"„{s['wort']}“: Die Folge ließ sich nicht laden."
    else:
        text = f"„{s['wort']}“{wer} habe ich dort nicht gehört."
    import mitteilungen
    mitteilungen.senden("jobs", "Tonbibliothek", text, url="/tonbibliothek.html", tag="ton-sammeln")


def _folge(kennung: str, s: dict, nummer: int) -> str:
    """Listen to one episode; returns its final state."""
    folge = s["folgen"][nummer]
    arbeit = tm.laden(folge["adresse"], folge["titel"], folge["podcast"], nur_hoeren=True)["id"]
    ordner = tm.ARBEIT / arbeit
    try:
        while tm._laeuft(ordner):
            time.sleep(1)
        if tm._lesen(ordner / "stand.json", {}).get("phase") != "bereit":
            return "fehler"
        tm.text_erkennen(ordner, warten=True)
        zeilen = tm._lesen(ordner / "text.json", [])
        if not zeilen:
            return "fehler"
        stellen = wort_finden(zeilen, s["wort"], s["beugung"])
        if not stellen:
            return "nichts"
        stimmen = _stimmen(ordner, zeilen, stellen, _namensteile(s["sprecher"]))
        gemeint = _stimme_von(s["sprecher"], zeilen, stimmen) if s["sprecher"] else None
        if gemeint:
            _aendern(kennung, lambda s: s.update(stimme_da=True))
        if gemeint and any(stimmen[a["zeile"]] == gemeint for a in stellen):
            stellen = [a for a in stellen if stimmen[a["zeile"]] == gemeint]
        auswahl = _auswaehlen(stellen, stimmen)
        namen = _sprecher(folge, zeilen, stimmen, {stimmen[a["zeile"]] for a in auswahl} - {None, gemeint})
        if gemeint:
            namen[gemeint] = {"name": s["sprecher"], "rolle": ""}
        kurve = tm._lesen(ordner / "form.json", None)
        for a in auswahl:
            von, bis = _raender(a, kurve) if s["umfang"] == "wort" else _raender(_satz(a, zeilen), kurve)
            schnitt = tm.ausschneiden(ordner, von, bis)
            wer = namen.get(stimmen[a["zeile"]], {})

            def dazu(s, von=von, bis=bis, a=a, wer=wer, schnitt=schnitt):
                nr = s["naechster"]
                shutil.copyfile(schnitt, SAMMLUNGEN / kennung / f"{nr}.mp3")
                s["naechster"] += 1
                s["treffer"].append({"nr": nr, "folge": nummer, "von": von, "bis": bis, "gesagt": a["gesagt"], "satz": zeilen[a["zeile"]]["text"][:400],
                                     "stimme": stimmen[a["zeile"]], "sprecher": wer.get("name", ""), "rolle": wer.get("rolle", ""), "sicher": a["sicher"],
                                     "guete": round(_guete(a), 3), "passt": bool(gemeint) and stimmen[a["zeile"]] == gemeint})
                s["folgen"][nummer]["anzahl"] += 1
            _aendern(kennung, dazu)
        return "fertig"
    finally:
        tm.schliessen(arbeit)                                     # the episode itself does not stay


# --- The word in the text -----------------------------------------------------------------------------
def _nackt(wort: str) -> str:
    return re.sub(r"[^\w]", "", wort).lower()


def wort_finden(zeilen: list, wort: str, beugung: bool = True) -> list[dict]:
    """Every place where the word (or several words in a row) is said, with the distance to its
    neighbours: a word with silence around it can be cut out cleanly."""
    gesucht = [_nackt(w) for w in wort.split()]
    alle = [(i, w) for i, z in enumerate(zeilen) for w in z.get("w", [])]

    def gleich(gehoert: str, ziel: str, letztes: bool) -> bool:
        # Inflection only adds an ending; "Spionage" is another word.
        return gehoert == ziel or (beugung and letztes and re.fullmatch(re.escape(ziel) + r"(?:e|en|er|ern|es|n|s)", gehoert) is not None)
    aus = []
    for start in range(len(alle) - len(gesucht) + 1):
        stueck = alle[start:start + len(gesucht)]
        if all(gleich(_nackt(w[2]), g, n == len(gesucht) - 1) for n, ((_, w), g) in enumerate(zip(stueck, gesucht))):
            sicher = min(w[3] for _, w in stueck)
            von, bis = stueck[0][1][0], stueck[-1][1][1]
            davor = alle[start - 1][1][1] if start else 0.0
            danach = alle[start + len(gesucht)][1][0] if start + len(gesucht) < len(alle) else bis + 1
            if sicher >= MIN_SICHER and bis - von > 0.12:
                aus.append({"zeile": stueck[0][0], "von": von, "bis": bis, "vorher": max(0.0, von - davor), "nachher": max(0.0, danach - bis),
                            "sicher": round(sicher, 2), "gesagt": " ".join(w[2] for _, w in stueck)})
    return aus


def _satz(a: dict, zeilen: list) -> dict:
    """The whole sentence instead of the word."""
    i, z = a["zeile"], zeilen[a["zeile"]]
    return {**a, "von": z["von"], "bis": z["bis"], "vorher": max(0.0, z["von"] - zeilen[i - 1]["bis"]) if i else z["von"],
            "nachher": max(0.0, zeilen[i + 1]["von"] - z["bis"]) if i + 1 < len(zeilen) else 0.3}


def _guete(a: dict) -> float:
    """Sure of the word, and silence around it."""
    return a["sicher"] + min(a["vorher"], 0.2) + min(a["nachher"], 0.2)


def _auswaehlen(stellen: list, stimmen: list) -> list[dict]:
    """The cleanest places of every voice."""
    je_stimme: dict = {}
    for a in sorted(stellen, key=lambda a: -_guete(a)):
        je_stimme.setdefault(stimmen[a["zeile"]], []).append(a)
    return sorted((a for liste in je_stimme.values() for a in liste[:JE_STIMME]), key=lambda a: a["von"])


def _raender(a: dict, kurve: dict | None) -> tuple[float, float]:
    """Cut where it is quietest between the word and its neighbours."""
    von, bis = a["von"] - min(RAND, a["vorher"] / 2), a["bis"] + min(RAND, a["nachher"] / 2)
    if kurve and kurve["je_sekunde"] >= 50:
        def leise(ab, ende):
            i, j = round(ab * 50), round(ende * 50) + 1
            stueck = kurve["spitzen"][max(i, 0):j]
            return (max(i, 0) + stueck.index(min(stueck))) / 50 if stueck else None
        von = leise(max(0, a["von"] - min(0.12, a["vorher"] + 0.02)), a["von"] + 0.02) or von
        bis = leise(a["bis"] - 0.02, a["bis"] + min(0.14, a["nachher"] + 0.02)) or bis
    return round(max(0.0, von), 3), round(max(bis, von + 0.15), 3)


# --- Voices and names -------------------------------------------------------------------------------------
def _namensteile(name: str) -> list[str]:
    return [_nackt(teil) for teil in name.split() if len(_nackt(teil)) >= 3]


def _nennt(zeile: dict, teile: list[str]) -> bool:
    return any(w in teile for w in map(_nackt, zeile["text"].split()))


def _stimme_von(name: str, zeilen: list, stimmen: list) -> str | None:
    """Which voice belongs to this person? Introduced by name -- or, in a conversation, the one
    who is addressed: hosts who know each other never introduce themselves, but the others
    keep saying "Olli", and Olli does not."""
    haeufig = Counter(x for x in stimmen if x)
    haupt = [x for x, n in haeufig.items() if n >= 0.08 * sum(haeufig.values())]
    vorgestellt = [x for x in haeufig if _belegt(name, x, zeilen, stimmen)]
    if len(vorgestellt) == 1:
        return vorgestellt[0]
    teile = _namensteile(name)
    nennt = Counter(stimmen[i] for i, z in enumerate(zeilen) if stimmen[i] in haupt and _nennt(z, teile))
    rate = {x: nennt[x] / haeufig[x] for x in haupt}
    if len(haupt) < 2 or sum(nennt.values()) < 3:
        return None
    # Who answers when the name falls?
    antwortet = Counter()
    for i, z in enumerate(zeilen):
        if stimmen[i] in haupt and _nennt(z, teile):
            naechste = next((stimmen[j] for j in range(i + 1, min(i + 6, len(zeilen))) if stimmen[j] in haupt and stimmen[j] != stimmen[i]), None)
            if naechste:
                antwortet[naechste] += 1
    kandidat = min(haupt, key=lambda x: (rate[x], -antwortet[x]))
    andere = [rate[x] for x in haupt if x != kandidat]
    return kandidat if rate[kandidat] <= max(andere) / 3 and antwortet[kandidat] >= max(antwortet.values(), default=0) * 0.5 else None


def _stimmen(ordner: Path, zeilen: list, stellen: list, teile: list[str] = ()) -> list:
    """A letter per sentence: the same letter is the same voice. None where it is unclear.
    teile: parts of a name; who says it matters for _stimme_von."""
    wichtig = {a["zeile"] for a in stellen}
    if teile:
        nennungen = [i for i, z in enumerate(zeilen) if _nennt(z, teile)][:80]
        wichtig |= {i + d for i in nennungen for d in range(0, 4) if i + d < len(zeilen)}
    # The beginning, where people introduce themselves, the surroundings of the word, and samples in between.
    nah = {i + d for i in wichtig for d in range(-3, 4)}
    probe = [i for i, z in enumerate(zeilen) if z["bis"] - z["von"] >= 1.0 and (i < 40 or i in nah or i % max(6, len(zeilen) // 150) == 0)][:400]
    probe = sorted(set(probe) | wichtig)
    (ordner / "stimmen_auftrag.json").write_text(json.dumps([[zeilen[i]["von"], zeilen[i]["bis"]] for i in probe]))
    tm._sandkasten(ordner, "stimmen", warten=True)
    abdruecke = tm._lesen(ordner / "stimmen.json", None) if tm.MODELL_STIMMEN.is_file() else None
    aus: list = [None] * len(zeilen)
    if not abdruecke:
        return aus
    gruppen: list[list] = []                                      # [sum of the prints, number]
    # Long sentences first, they describe a voice best.
    for ort in sorted(range(len(probe)), key=lambda o: zeilen[probe[o]]["von"] - zeilen[probe[o]]["bis"]):
        v = abdruecke[ort]
        if not v:
            continue
        werte = [sum(a * b for a, b in zip(g[0], v)) / (sum(x * x for x in g[0]) ** 0.5 or 1) for g in gruppen]
        beste = max(range(len(werte)), key=werte.__getitem__, default=None)
        if beste is None or werte[beste] < GLEICHE_STIMME:
            if len(gruppen) >= 12:
                continue
            gruppen.append([list(v), 1])
            beste = len(gruppen) - 1
        else:
            gruppen[beste] = [[a + b for a, b in zip(gruppen[beste][0], v)], gruppen[beste][1] + 1]
        aus[probe[ort]] = chr(65 + beste)
    return aus


_VORSTELLUNG = r"(?:ich bin|mein name ist|ich hei(?:ß|ss)e|hier ist|am mikrofon(?: ist)?)"
# Words that introduce the person who speaks next, or name the one who just spoke.
_ANKUENDIGUNG = re.compile(r"\b(?:beitrag|bericht|feature|reportage|sagte?|meint|meinte|erklärt|erklärte|berichtet|erzählt|erzählte|beobachtet|analysiert|beschreibt|"
                           r"erinnert|findet|warnt|so|laut|kolleg\w+|report\w+|korrespondent\w*|historiker\w*|expert\w+|\w+expert\w+|professor\w*|autor\w*|"
                           r"journalist\w*|forscher\w*|wissenschaftler\w*|gast|gästin|willkommen|hallo|bei mir|bei uns|interview|gespräch|gesprochen)\b", re.I)


def _wechsel(zeilen: list, stimmen: list, stimme: str) -> list[range]:
    """The places where this voice takes over from another one or is followed by one, and where
    it introduces itself: if somebody is named, then there."""
    orte, vorige = [], None
    for i, x in enumerate(stimmen):
        if x == stimme and (vorige not in (None, stimme) or re.search(_VORSTELLUNG, zeilen[i]["text"], re.I)):
            orte.append(range(max(0, i - 3), min(len(zeilen), i + 4)))
        vorige = x or vorige
    return orte[:6]


def _belegt(name: str, stimme: str, zeilen: list, stimmen: list) -> bool:
    """Is this voice really introduced with this name? Either it says so itself, or another voice
    announces it right before or after its words. That somebody is talked about is not enough:
    the narrator of a story about a politician was labelled with the politician's name
    (2026-12-28)."""
    if len(name.split()) < 2 or re.search(r"\b(?:und|oder)\b", name):
        return False
    nachname = re.escape(name.split()[-1])
    for i, z in enumerate(zeilen):
        if not re.search(rf"\b{nachname}\b", z["text"], re.I):
            continue
        # "Ich bin ...": says who is speaking, and nothing about the voice after it.
        if re.search(rf"\b{_VORSTELLUNG}\b\W+(?:\w+\W+){{0,2}}{nachname}\b", z["text"], re.I):
            if stimmen[i] == stimme:
                return True
        elif stimmen[i] and stimmen[i] != stimme and _ANKUENDIGUNG.search(z["text"]) and (stimme in stimmen[i + 1:i + 4] or stimme in stimmen[max(0, i - 1):i]):
            return True
    return False


def _schreibweise(name: str, folge: dict) -> str:
    """Names are written by ear ("André Mustar"); the description knows better ("Andre Mustert")."""
    text = f"{folge['titel']} {folge.get('beschreibung', '')}"
    kandidaten = set(re.findall(r"(?=\b([A-ZÄÖÜ][\w'-]+(?: (?:von|van|de|le|zu))? [A-ZÄÖÜ][\w'-]+)\b)", text))
    beste = max(kandidaten, key=lambda k: _aehnlich(k, name), default="")
    return beste if beste and _aehnlich(beste, name) >= 0.75 else name


def _aehnlich(a: str, b: str) -> float:
    return SequenceMatcher(None, _nackt(a), _nackt(b)).ratio()


def _sprecher(folge: dict, zeilen: list, stimmen: list, gesucht: set) -> dict:
    """{voice: {"name", "rolle"}}. The local model proposes, the code checks: a name only counts
    if the episode introduces exactly this voice with it."""
    import llm_import

    def zeile(i):
        return f"[{stimmen[i] or '?'}] {zeilen[i]['text'][:260]}"
    aus = {}
    for g in sorted(gesucht):
        stellen = _wechsel(zeilen, stimmen, g) or [range(0, min(6, len(zeilen)))]
        antwort = llm_import._ollama_json(
            f"Stellen aus der Podcast-Folge \"{folge['titel']}\" ({folge['podcast']}). Der Buchstabe in eckigen Klammern sagt, welche Stimme den Satz spricht.\n"
            f"Wer ist Stimme {g}? Suche einen Satz, in dem sie sich selbst vorstellt, oder in dem eine andere Stimme sie direkt davor ankündigt oder danach nennt "
            "(\"Ein Beitrag von ...\", \"..., sagt der Historiker ...\", \"unser Kollege ...\"). Wer nur Thema der Folge ist, spricht meistens nicht selbst.\n"
            "name: Vor- und Nachname, sonst leer. rolle: Moderation, Erzählstimme, Reporter, Fachperson oder Gast.\n\n"
            + "\n---\n".join("\n".join(zeile(i) for i in r) for r in stellen),
            {"type": "object", "properties": {"name": {"type": "string"}, "rolle": {"type": "string",
             "enum": ["Moderation", "Erzählstimme", "Reporter", "Fachperson", "Gast"]}}, "required": ["name", "rolle"]}, timeout=40) or {}
        name = _klar(antwort.get("name"))[:80]
        aus[g] = {"name": _schreibweise(name, folge) if _belegt(name, g, zeilen, stimmen) else "", "rolle": antwort.get("rolle", "")}
    # One name for two voices is a mistake for at least one of them.
    namen = [v["name"] for v in aus.values() if v["name"]]
    return {k: {**v, "name": "" if namen.count(v["name"]) > 1 else v["name"]} for k, v in aus.items()}


def feed(url: str) -> dict:
    """Episodes of one podcast, to collect from a favourite one."""
    if not wissen_worker._public(str(url or "")):
        raise tm.TonFehler(t("Diese Adresse ist nicht erreichbar oder liegt im Heimnetz", "this address is not reachable or inside the home network"))
    v = wissen_manager.preview(url)
    if v["type"] == "drm" and v.get("vorschlag"):
        v = wissen_manager.preview(v["vorschlag"]["feed_url"])
    if v["type"] != "feed":
        raise tm.TonFehler(t("Das ist kein Podcast", "this is not a podcast"))
    return {"folgen": [{"titel": f["title"], "podcast": v["title"], "adresse": f["url"], "datum": _datum(f.get("published")), "dauer": 0,
                        "beschreibung": _klar(f.get("summary"))} for f in v["episodes"][:100]]}


# --- "Schneide ... aus der aktuellen Folge ..." ------------------------------------------------------------
def befehl(satz: str) -> dict:
    """Understand a spoken order and start it. Returns {"antwort": what to say}."""
    import llm_import
    b = llm_import._ollama_json(
        "Zerlege einen Auftrag zum Ausschneiden von Ton aus Podcasts. Er kommt aus einer Spracherkennung, bekannte Namen schreibst du richtig.\n"
        "Beispiele:\n"
        "\"schneide Kaffee von felix lobrecht gesprochen aus der neuesten folge gemischtes hack\" -> "
        "{\"wort\": \"Kaffee\", \"umfang\": \"wort\", \"sprecher\": \"Felix Lobrecht\", \"podcast\": \"Gemischtes Hack\", \"folge\": \"\", \"anzahl\": 1}\n"
        "\"schneide den satz mit Inflation aus der lage der nation folge über den haushalt\" -> "
        "{\"wort\": \"Inflation\", \"umfang\": \"satz\", \"sprecher\": \"\", \"podcast\": \"Lage der Nation\", \"folge\": \"Haushalt\", \"anzahl\": 1}\n"
        "\"sammle das wort Spion aus verschiedenen podcasts\" -> "
        "{\"wort\": \"Spion\", \"umfang\": \"wort\", \"sprecher\": \"\", \"podcast\": \"\", \"folge\": \"\", \"anzahl\": 1}\n"
        "Bei der aktuellen, neuesten oder letzten Folge bleibt folge leer. anzahl: wie viele der neuesten Folgen (\"aus den letzten fünf Folgen\" -> 5), sonst 1.\n\nAuftrag: \"" + str(satz)[:500] + "\"",
        {"type": "object", "properties": {"wort": {"type": "string"}, "umfang": {"type": "string", "enum": ["wort", "satz"]}, "sprecher": {"type": "string"},
                                          "podcast": {"type": "string"}, "folge": {"type": "string"}, "anzahl": {"type": "integer"}},
         "required": ["wort", "umfang", "sprecher", "podcast", "folge", "anzahl"]}, timeout=30)
    if not b or not b["wort"].strip():
        raise tm.TonFehler(t("Welches Wort soll ich ausschneiden?", "which word shall I cut out?"))
    wort = _wort_pruefen(b["wort"])
    if not b["podcast"].strip():
        if b["sprecher"].strip():                                 # a person, but where? Guessing would search strangers
            raise tm.TonFehler(t("Aus welchem Podcast soll ich das schneiden?", "from which podcast shall I cut that?"))
        folgen = suchen(wort)["folgen"][:12]
        starten(wort, folgen, sprecher=b["sprecher"], umfang=b["umfang"])
        return {"antwort": t(f"Ich sammle „{wort}“ aus {len(folgen)} Podcasts und melde mich, wenn es fertig ist.",
                             f"I am collecting “{wort}” from {len(folgen)} podcasts and will tell you when it is done.")}
    podcast, folgen = _folgen_finden(b["podcast"], b["folge"], max(1, min(int(b["anzahl"] or 1), MAX_FOLGEN)))
    starten(wort, folgen, sprecher=_schreibweise(b["sprecher"], {"titel": podcast, "beschreibung": folgen[0]["beschreibung"]}) if b["sprecher"].strip() else "",
            umfang=b["umfang"], nur_beste=len(folgen) == 1)
    if len(folgen) > 1:
        return {"antwort": t(f"Ich höre die letzten {len(folgen)} Folgen von {podcast} nach „{wort}“ durch und melde mich.",
                             f"I am listening to the last {len(folgen)} episodes of {podcast} for “{wort}” and will tell you.")}
    return {"antwort": t(f"Ich höre „{folgen[0]['titel']}“ von {podcast} nach „{wort}“ durch und melde mich.",
                         f"I am listening to “{folgen[0]['titel']}” by {podcast} for “{wort}” and will tell you.")}


def _folgen_finden(podcast: str, folge: str, anzahl: int) -> tuple[str, list[dict]]:
    """The podcast by its name in Apple's directory, the episodes from its public feed: the
    newest ones, or the one whose title fits best."""
    try:
        gefunden = _json("https://itunes.apple.com/search?media=podcast&entity=podcast&country=DE&limit=10&term=" + urllib.parse.quote(podcast)).get("results", [])
    except (OSError, ValueError) as e:
        raise tm.TonFehler(t("Das Podcast-Verzeichnis antwortet gerade nicht", "the podcast directory does not answer right now"), 503) from e
    # The directory sorts by relevance; among similar names that decides.
    gefunden = [g for g in gefunden if g.get("feedUrl") and wissen_worker._public(g["feedUrl"])]
    if not gefunden:
        raise tm.TonFehler(t(f"Den Podcast {podcast} finde ich nicht frei zugänglich", f"I cannot find the podcast {podcast} openly available"), 404)
    wahl = max(enumerate(gefunden), key=lambda x: _aehnlich(x[1]["collectionName"], podcast) - 0.05 * x[0])[1]
    feed_inhalt = wissen_manager._try_feed(wahl["feedUrl"])
    if not feed_inhalt:
        raise tm.TonFehler(t(f"{wahl['collectionName']} lässt sich gerade nicht laden", f"{wahl['collectionName']} cannot be loaded right now"), 503)
    folgen = feed_inhalt["episodes"]
    wahl_folgen = folgen[:anzahl]
    if folge.strip():
        worte = [tm._stamm(w) for w in re.findall(r"\w+", folge.lower()) if w not in tm._FUELL]
        wahl_folgen = [max(folgen, key=lambda x: sum(2 * (w in (x["title"] or "").lower()) + (w in (x.get("summary") or "").lower()) for w in worte))]
    wer = wahl.get("artistName") or ""                            # the hosts, helps with spelling the names
    return wahl["collectionName"], [{"titel": f["title"], "podcast": wahl["collectionName"], "adresse": f["url"], "datum": _datum(f.get("published")),
                                     "beschreibung": f"{wer}. {_klar(f.get('summary'))}"} for f in wahl_folgen]


def _datum(text) -> str:
    try:
        return parsedate_to_datetime(str(text)).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return str(text or "")[:10]
