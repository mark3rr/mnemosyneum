"""Recognises music requests: "Spiel Queen", "nächstes Lied", "Was läuft gerade?" (ADR-0223).

Pure text matching without Home Assistant imports, so the terminal's server side
(scripts/rag/vorlesen.py) uses the same rules to hand such a sentence to Home Assistant.
What to do with the result is in musik.py. Tests: scripts/rag/test_musikbitte.py.

Result of musikbitte(): None, or a dict with "art":
  spielen     + typ (track, artist, album, playlist, radio, podcast, frei, beliebig), name, von, ort
  stopp, pause, weiter, naechstes, voriges, lauter, leiser, lautstaerke (+ wert), titel
"ton" (with spielen) is the wish as a whole if it could also mean a sound of the library, such as
"den Ruf eines Raben"; empty for a song, an album and the like (ton.py, ADR-0225).
"ausdruecklich" is False for words such as "Stopp" that only mean music while some is playing.
"""
from __future__ import annotations

import re

_ANREDE = re.compile(r"^(?:(?:hey|hallo|nemo|mnemo|bitte|kannst du|könntest du)[\s,]+)+", re.I)

# --- Controlling what is playing -------------------------------------------------
_STUECK = r"(?:lied|song|titel|stück|track|folge)"
_MUSIK = rf"(?:musik|wiedergabe|radio|spotify|{_STUECK})"
_DIE_MUSIK = rf"(?:(?:die|das|den) )?{_MUSIK}"
_STEUERUNG = [(art, re.compile(rf"^(?:{muster})$", re.I)) for art, muster in (
    ("naechstes", rf"(?:spiele? )?(?:das |den |die )?nächste[rs]? {_STUECK}|(?:das {_STUECK} )?überspringen?|überspringe? (?:das|dieses) {_STUECK}"),
    ("voriges", rf"(?:spiele? )?(?:das |den |die )?(?:letzte|vorige|vorherige)[rs]? {_STUECK}(?: noch ?mal)?"),
    ("stopp", rf"stopp?e?|(?:stopp?e?|beende|schalte?|mache?|stelle?) {_DIE_MUSIK}(?: (?:aus|ab))?|{_DIE_MUSIK} (?:aus|ab|aus(?:machen|schalten)|stoppen|stopp|beenden)|hör auf(?: zu spielen)?"),
    ("pause", rf"pause|pausieren?|(?:pausiere|unterbrich) {_DIE_MUSIK}|{_DIE_MUSIK} (?:anhalten|pausieren|pause)|halte? {_DIE_MUSIK} an"),
    ("weiter", rf"weiter|spiele? weiter|weiterspielen|{_DIE_MUSIK} (?:weiter|fortsetzen|weiterspielen)|setze? {_DIE_MUSIK} fort|(?:spiele?|mache?) {_DIE_MUSIK} weiter"),
    ("lauter", rf"(?:(?:mache?|stelle?|spiele?|dreh) )?(?:(?:{_DIE_MUSIK}|es|sie) )?(?:(?:etwas|ein bisschen|viel|noch) )?(?:lauter|auf)"),
    ("leiser", rf"(?:(?:mache?|stelle?|spiele?|dreh) )?(?:(?:{_DIE_MUSIK}|es|sie) )?(?:(?:etwas|ein bisschen|viel|noch) )?leiser"),
    ("titel", rf"(?:was|welche[rs]? {_MUSIK}|wer) (?:läuft|spielt|singt)(?: (?:da|hier|gerade|denn|jetzt|das))*|wie heißt (?:das|dieses|der|dieser) {_STUECK}|(?:was|welches) (?:ist das für (?:ein|eine)|ist das) {_MUSIK}"),
)]
_LAUTSTAERKE = re.compile(rf"^(?:(?:stelle?|mache?|setze?) )?(?:die )?(?:lautstärke|musik)(?: auf)? (\d{{1,3}})(?: ?%| prozent)?$", re.I)

# --- Asking for music --------------------------------------------------------------
_SPIEL = re.compile(r"^spiele?(?: (?:mir|uns|bitte|mal|doch|jetzt|gerne))*(?: (?P<was>.+))?$", re.I)
_HOEREN = re.compile(r"^(?:ich|wir) (?:möchten?|wollen|will|würden? gerne?)(?: (?:gerne?|jetzt|mal|bitte))* (?P<was>.+?) (?:an)?hören$", re.I)
_AN = re.compile(rf"^(?:(?:mache?|schalte?|starte?|stelle?) )?(?:(?:bitte|mal) )*(?P<was>(?:(?:die|das|den|etwas|ein bisschen|meine) )?(?:musik|radio|playlist|spotify|hörspiel|hörbuch|album)\b.*?)(?: (?:an|ein|bitte|abspielen))*$", re.I)
# "Spiel mit mir", "ein Quiz spielen", "einen Witz hören" are something else.
_KEINE_MUSIK = re.compile(r"^(?:mit|für|gegen|zum|ein spiel|eine rolle)\b|\b(?:quiz|schach|rätsel|witz|video|film)\b"
                          r"|^(?:eine|die) (?:geschichte|nachrichten)$|^nachrichten$|\betwas über\b", re.I)
_SPOTIFY = re.compile(r"\s*\b(?:auf|von|über|bei|mit|aus) spotify\b|^spotify$", re.I)
_BELIEBIG = re.compile(r"^(?:(?:die|etwas|ein bisschen|irgendeine?|irgendwelche|mal|ein|gute|schöne|meine) )*(?:musik|lieder|songs|lied|was|etwas|irgendwas|irgendetwas)?$", re.I)
_ART_WORT = r"(?:das |die |den |der |ein |eine |einen |meine |mein )?"
_TYPEN = [(typ, re.compile(rf"^{_ART_WORT}(?:{muster}) (?P<name>.+)$", re.I)) for typ, muster in (
    ("artist", r"(?:etwas |ein bisschen |mal |irgend)?(?:musik|lieder|songs|hits|was|etwas|alles|lied|song|die besten (?:lieder|songs|hits)) (?:von|vom)(?: (?:der band|der gruppe|dem sänger|der sängerin))?"),
    ("track", r"lied|song|titel|stück"),
    ("album", r"album|hörspiel|hörbuch|cd"),
    ("playlist", r"playlist|playliste|wiedergabeliste"),
    ("podcast", r"podcast"),
    ("radio", r"radiosender|radio|sender"),
)]
_IM = r"(?:im|in der|in dem|in|auf dem|auf der|auf|am|beim|über den|über das|über die)"


def _ort_abtrennen(was: str, orte) -> tuple[str, str]:
    """("Queen in der Küche", rooms) -> ("Queen", "Küche"). Only known places count, or
    "Haus am See" would lose its lake."""
    for ort in sorted(orte, key=len, reverse=True):
        o = re.escape(ort)
        m = re.match(rf"^(?:(?P<vorn>.*?)\s+)?{_IM} {o}$", was, re.I) or re.match(rf"^{_IM} {o}\s+(?P<vorn>.+)$", was, re.I)
        if m:
            return (m.group("vorn") or "").strip(), ort
    return was, ""


def _wunsch(was: str) -> dict:
    """What to play: kind, name and, where given, the artist."""
    if _BELIEBIG.match(was):
        return {"typ": "beliebig", "name": "", "von": "", "ton": ""}
    typ, name, von, ton = "frei", was, "", was
    for kandidat, muster in _TYPEN:
        m = muster.match(was)
        if m:
            typ, name, ton = kandidat, m.group("name"), ""
            break
    m = re.match(r"^(?P<name>.+) (?:von|vom) (?P<von>.+)$", name, re.I) if typ in ("frei", "track", "album") else None
    if m:
        name, von = m.group("name"), m.group("von")
        typ = "track" if typ == "frei" else typ
    return {"typ": typ, "name": name.strip(' "„“'), "von": von.strip(' "„“'), "ton": ton}


# --- Cutting a sound out of a podcast (ADR-0225) ---------------------------------------
_SCHNEIDEN = re.compile(r"^(?:schneide?|clippe?|clip|sammle|sammel|sammele)\b.*\b(?:podcasts?|folgen?|gesprochen|tonbibliothek|wort|wörter|satz|"
                        r"aus (?:der|dem|den|mehreren|verschiedenen|vielen))\b|^(?:schneide?|clippe?|clip)\b.*\b(?:aus|von)\b", re.I)


def schnittbitte(text: str) -> bool:
    """"Schneide Kaffee, gesprochen von Felix, aus der aktuellen Folge ..."? The server takes the
    sentence apart; here only the order has to be recognised."""
    return bool(_SCHNEIDEN.match(re.sub(r"\s+", " ", _ANREDE.sub("", text.strip()))))


def musikbitte(text: str, orte=()) -> dict | None:
    """The request in the sentence, or None. orte: names of rooms and speakers."""
    # Speech recognition adds commas and full stops ("Spiel, Queen."); "AC/DC" and "???" stay.
    satz = re.sub(r"[.!,;:]+(?=\s|$)", " ", text.strip())
    satz = re.sub(r"\s+", " ", _ANREDE.sub("", satz)).strip()
    satz = re.sub(r"(?<=\w)\?$", "", re.sub(r" bitte$", "", satz, flags=re.I))
    m = _LAUTSTAERKE.match(satz)
    if m:
        return {"art": "lautstaerke", "wert": min(int(m.group(1)), 100), "ausdruecklich": "musik" in satz.lower()}
    ohne_ort, ort = _ort_abtrennen(satz, orte)
    ohne_ort = re.sub(r" (?:bitte|doch|(?<!noch )mal)(?= )", "", ohne_ort, flags=re.I)
    for art, muster in _STEUERUNG:
        if muster.match(ohne_ort):
            return {"art": art, "ort": ort, "ausdruecklich": bool(re.search(rf"\b{_MUSIK}\b", ohne_ort, re.I))}
    m = _SPIEL.match(satz) or _HOEREN.match(satz)
    if not m:                              # "Mach im Wohnzimmer Musik an": the place is in the middle
        mitte = re.match(rf"^(\w+) ({_IM} .+?) ((?:\w+ )?(?:musik|radio|playlist)\b.*)$", satz, re.I)
        if mitte and _ort_abtrennen(mitte.group(2), orte)[1]:
            ort, satz = _ort_abtrennen(mitte.group(2), orte)[1], f"{mitte.group(1)} {mitte.group(3)}"
        m = _AN.match(satz)
    if not m or not m.group("was") or _KEINE_MUSIK.search(m.group("was")):
        return None
    was = re.sub(r" (?:ab|vor|abspielen)$", "", m.group("was"), flags=re.I)
    was, genannt = _ort_abtrennen(_SPOTIFY.sub("", was).strip(), orte)
    ort = genannt or ort
    return {"art": "spielen", "ort": ort, "ausdruecklich": True, **_wunsch(_SPOTIFY.sub("", was).strip())}
