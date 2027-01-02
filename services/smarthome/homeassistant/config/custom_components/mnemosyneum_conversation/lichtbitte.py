"""What a sentence wants from the light (ADR-0228): "Schalte das Licht auf warmweiß", "Mach die
Werkstatt blau", "Etwas wärmer im Schlafzimmer", "Stelle das Licht im Bad auf 50 Prozent", "heller".

Home Assistant's own German sentences know "Stelle ... auf warmweiß", but neither "schalte" nor
"mach", no turquoise or pink, and without a room only a "sorry". So these wishes are read here.
"Stelle das Licht ... auf 50 Prozent" it takes for the position of a shutter, "heller" for the
volume, and then nothing happens (2027-01-02).
Pure text, no Home Assistant: tested by scripts/rag/test_lichtbitte.py. licht.py carries them out.
Switching on and off stays with the built-in agent.
"""
from __future__ import annotations

import re

# Whites in Kelvin; the first pattern that fits wins.
WEISS = (
    (re.compile(r"\bkerzen(?:licht|schein)\b", re.I), 2000, "wie Kerzenlicht"),
    (re.compile(r"\bwarm(?:es|em)?[ -]?wei(?:ß|ss|s)\w*|\bwarmes licht\b|\bgemütlich\w*", re.I), 2700, "warmweiß"),
    (re.compile(r"\bneutral(?:es)?[ -]?wei(?:ß|ss|s)\w*", re.I), 4000, "neutralweiß"),
    (re.compile(r"\bkalt(?:es)?[ -]?wei(?:ß|ss|s)\w*|\bkaltes licht\b", re.I), 5500, "kaltweiß"),
    (re.compile(r"\btageslicht\w*", re.I), 6500, "wie Tageslicht"),
)
# Only the bare word is a wish: "die rote Lampe" names a lamp.
FARBEN = {
    "hellblau": (110, 180, 255), "dunkelblau": (0, 0, 160), "hellgrün": (130, 255, 130), "dunkelgrün": (0, 120, 0), "türkis": (0, 220, 200), "tuerkis": (0, 220, 200),
    "cyan": (0, 255, 255), "rot": (255, 0, 0), "grün": (0, 255, 0), "gruen": (0, 255, 0), "blau": (0, 0, 255), "gelb": (255, 210, 0), "orange": (255, 120, 0),
    "lila": (150, 0, 255), "violett": (150, 0, 255), "rosa": (255, 105, 180), "pink": (255, 20, 147), "magenta": (255, 0, 255), "gold": (255, 170, 40),
}
_FARBE = re.compile(r"\b(" + "|".join(FARBEN) + r")\b", re.I)
_REINWEISS = re.compile(r"\bwei(?:ß|ss)\b", re.I)
_KELVIN = re.compile(r"\b([1-9][0-9]{3}|10000)\s?(?:k|kelvin)\b", re.I)
_PROZENT = re.compile(r"\b(100|[1-9]?[0-9])\s?(?:%|prozent)", re.I)
_GANZ_HELL = re.compile(r"\b(?:ganz|volle?r?|maximale?r?|höchste[rn]?) ?(?:hell|helligkeit|licht)\b|\bmaximal\b|\bmaximum\b", re.I)
_GANZ_DUNKEL = re.compile(r"\b(?:ganz dunkel|minimale?r? helligkeit|niedrigste[rn]? helligkeit)\b|\bminimal\b|\bminimum\b", re.I)
_HELLER = re.compile(r"\b(heller|dunkler|dimm(?:e|en|st)?|abdunkeln|aufhellen)\b", re.I)
# These get brighter and darker, too, but are no lamps.
_ANZEIGE = re.compile(r"fernseher|\btv\b|bildschirm|display|monitor|\bring\b", re.I)
_WAERMER = re.compile(r"\b(wärmer|waermer|kälter|kaelter|kühler)(?:es|em)?\b", re.I)

_ANREDE = re.compile(r"^\W*(?:(?:hey|hallo|nemo|mnemo|nabu|okay|bitte|kannst du|könntest du|kannst du mir)\W+)+", re.I)
_LICHT = re.compile(r"(?:licht(?:er|ern)?|lampen?|leuchten?|beleuchtung|birnen?|farbe|farbton|farbtemperatur)\b", re.I)
_VERB = re.compile(r"\b(?:schalte?|mache?|stelle?|setze?|dimme?|ändere?|färbe?|dreh|drehe|wechsle|lass|soll|leuchten?)\b", re.I)
# A question about light or colours belongs to the knowledge base.
_FRAGE = re.compile(r"^\W*(?:was|wer|wie|wo|wann|warum|wieso|weshalb|welche\w*|ist|sind|hat|haben|gibt|kann man|erkläre?|erzähle?)\b|\?\s*$", re.I)
_ERKLAEREN = re.compile(r"\b(?:erklär|erzähl|warum|wieso|bedeutet)", re.I)
_UEBERALL = re.compile(r"\büberall\b|\balle(?:n|s)?\s+(?:licht|lampe|leuchte|räume|zimmer)|\b(?:ganzen?|gesamten?) (?:haus|wohnung)\b", re.I)


def lichtbitte(text: str, raeume: list[str], lampen: list[str] = ()) -> dict | None:
    """{"kelvin" | "farbe" | "waermer" | "heller", "wort", "prozent", "raum", "lampe", "alle"} or None.
    Without one of the first four it is about the brightness alone ("prozent").

    ``raum`` and ``lampe`` are spelled as in the given lists, "" if none was named."""
    satz = _ANREDE.sub("", text.strip())
    # "Kannst du das Licht blau machen?" is an order in spite of the question mark.
    if _ERKLAEREN.search(satz) or (_FRAGE.search(satz) and not re.search(r"\b(?:kannst|könntest) du\b", text[:40], re.I)):
        return None
    raum, lampe = raum_im_satz(satz, raeume), _lampe_im_satz(satz, lampen)
    # Something must say that light is meant: "Mach mir eine blaue Grenadine" and "Rot" are not enough.
    if not (_LICHT.search(satz) or lampe or (raum and _VERB.search(satz))):
        return None
    wunsch = {"raum": raum, "lampe": lampe, "alle": bool(_UEBERALL.search(satz)), "prozent": int(m[1]) if (m := _PROZENT.search(satz)) else None}
    if m := _KELVIN.search(satz):
        return {**wunsch, "kelvin": int(m[1]), "wort": f"{m[1]} Kelvin"}
    for muster, kelvin, wort in WEISS:
        if muster.search(satz):
            return {**wunsch, "kelvin": kelvin, "wort": wort}
    if m := _WAERMER.search(satz):
        warm = m[1].lower().startswith("w")
        # "Mach es wärmer im Bad" is about the heating; only with a word for light it is about the light.
        return {**wunsch, "waermer": 1 if warm else -1, "wort": "wärmer" if warm else "kälter"} if _LICHT.search(satz) or lampe else None
    if m := _FARBE.search(satz):
        return {**wunsch, "farbe": FARBEN[m[1].lower()], "wort": m[1].lower().replace("ue", "ü")}
    if _REINWEISS.search(satz):
        return {**wunsch, "kelvin": 4000, "wort": "weiß"}
    if _ANZEIGE.search(satz):
        return None
    if m := _HELLER.search(satz):
        if wunsch["prozent"] is None:                  # "dimme auf 30 Prozent" is a number, not a step
            hoch = m[1].lower() in ("heller", "aufhellen")
            return {**wunsch, "heller": 1 if hoch else -1, "wort": "heller" if hoch else "dunkler"}
    elif wunsch["prozent"] is None and (_GANZ_HELL.search(satz) or _GANZ_DUNKEL.search(satz)):
        wunsch["prozent"] = 100 if _GANZ_HELL.search(satz) else 5
    # A bare percentage in a room could be the shutter, the heating or the volume.
    if wunsch["prozent"] is not None and (_LICHT.search(satz) or lampe):
        return {**wunsch, "wort": f"{wunsch['prozent']} Prozent"}
    return None


def raum_im_satz(satz: str, raeume: list[str]) -> str:
    """The room that is named, also inside a word ("Wohnzimmerlicht"); the longest name wins.
    A short one ("Bad") only counts on its own or as in "Badlicht", not in "Badminton"."""
    klein = satz.lower()
    return max((r for r in raeume if r and (r.lower() in klein if len(r) > 3 else re.search(rf"\b{re.escape(r.lower())}(?:\b|licht|lampe|leuchte|beleuchtung)", klein))), key=len, default="")


def _lampe_im_satz(satz: str, lampen: list[str]) -> str:
    """A lamp by its name; "Stehlampe" also means "Stehlampe1" and "Stehlampe 2"."""
    klein = satz.lower()
    ganz = max((x for x in lampen if len(x) > 3 and re.search(rf"\b{re.escape(x.lower())}\b", klein)), key=len, default="")
    if ganz:
        return ganz
    staemme = {re.sub(r"\s*[0-9]+$", "", x) for x in lampen}
    # A bare "Licht" or "Lampe" is no name.
    return max((x for x in staemme if len(x) > 3 and not re.fullmatch(_LICHT, x) and re.search(rf"\b{re.escape(x.lower())}n?\b", klein)), key=len, default="")
