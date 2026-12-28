# =============================================================================
# hoerkorrektur.py -- repair what speech recognition misheard (ADR-0220)
# -----------------------------------------------------------------------------
# "Teil mal acht Minuten für die Nudeln" was "Timer acht Minuten …". Before a spoken
# question is answered, the local language model gets the sentence together with what
# people say here (commands, rooms, earlier corrections) and may repair it.
#
# A wrong repair is worse than none, so the model only proposes and fixed rules decide
# (erlaubt): it has to sound alike, numbers and negations must stay, nothing may be
# added. Otherwise the sentence stays as it was heard. The device shows the repaired one.
#
# "Nein, ich meinte …" repeats the question the right way (gemeint) and is remembered,
# so the same mistake is repaired by itself next time.
#
# Used by: job_api.py, for recordings of the Mnemo-Terminal only -- typed text is never
#          touched. Storage: config/mnemo/gespraeche/korrekturen.json (0600, private).
# =============================================================================
from __future__ import annotations

import difflib
import json
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATEI = REPO / "config" / "mnemo" / "gespraeche" / "korrekturen.json"
AREAS = REPO / "services" / "smarthome" / "homeassistant" / "config" / ".storage" / "core.area_registry"

ZEITGRENZE_S = 4               # later than this, the uncorrected sentence is the better answer
MIN_KLANG = 0.70               # how alike proposal and original must sound (0..1)
MIN_KLANG_WORT = 0.50          # ... and every replaced word on its own
MIN_KLANG_RAUM = 0.65
MAX_WORTE = 40                 # longer recordings are dictation, no command: leave them
GELERNT_MAX = 40

# What the terminal is asked; the model repairs towards these.
BEISPIELE = """Timer acht Minuten für die Nudeln. / Stelle einen Timer auf zehn Minuten. / Stopp den Timer. / Wie lange läuft der Timer noch?
Weck mich morgen um sieben. / Erinnere mich um 18 Uhr an die Wäsche. / Welche Erinnerungen habe ich? / Lösche die Erinnerung an den Ofen.
Merk dir, dass die Post kommt. / Was habe ich dich gestern gefragt? / Vergiss das. / Lies mir das Rezept vor. / Sprich: Guten Morgen.
Schalte das Licht im Wohnzimmer aus. / Mach die Lampe an. / Wie warm ist es im Bad? / Setz Milch auf die Einkaufsliste. / Gib mir ein Rezept für Pfannkuchen."""


# Mistakes seen on recordings here. The model gets them as examples of what "sounds alike" means.
TYPISCH = [["Teil mal acht Minuten.", "Timer acht Minuten."], ["Stopp alle Teile.", "Stopp alle Timer."], ["Weg mich um sieben.", "Weck mich um sieben."],
           ["Merkt ihr, dass die Post kommt.", "Merk dir, dass die Post kommt."], ["Stille einen Timer.", "Stelle einen Timer."],
           ["Löschle die Erinnerung.", "Lösche die Erinnerung."], ["Welche Lieder hat Mozart geschrieben?", "Welche Lieder hat Mozart geschrieben?"]]


# --- Sound --------------------------------------------------------------------
def _klang(text: str) -> str:
    """The sentence roughly as it sounds in German: "Weg" and "Weck", "Stille" and "Stelle",
    "Teil mal" and "Timer" come close, "Licht" and "Heizung" do not."""
    s = re.sub(r"[^a-zäöüß]", "", text.lower())
    s = s.replace("timer", "taimer")                     # the one English word spoken all the time
    for muster, ersatz in ((r"sch", "8"), (r"ch", "x"), (r"ck|qu|g|q", "k"), (r"ph|v|w", "f"), (r"th|dt|d|tt", "t"), (r"b|pp", "p"), (r"ß|z|ss|c", "s"),
                           (r"ei|ai|ey|ay", "a"), (r"äu|eu", "o"), (r"ie|y|ü|e|i|ö|ä", "e"), (r"h", ""), (r"(.)\1+", r"\1")):
        s = re.sub(muster, ersatz, s)
    return s


def aehnlich(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _klang(a), _klang(b), autojunk=False).ratio()


_ZAHLWORT = re.compile(r"\b(?:\d+(?:[.,:]\d+)*|halb|viertel|dreiviertel|\w*(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|zwanzig|ßig|zig|hundert|tausend))\b", re.I)
_VERNEINT = re.compile(r"\b(?:nicht|kein\w*|nie|ohne|an|aus|ein|auf|zu|heller|dunkler|wärmer|kälter)\b", re.I)


def erlaubt(gehoert: str, vorschlag: str) -> bool:
    """May the proposal replace what was heard? Numbers and the words that turn a sentence
    around ("an"/"aus", "nicht") have to be the same ones."""
    if not vorschlag or "\n" in vorschlag or abs(len(vorschlag.split()) - len(gehoert.split())) > 2:
        return False
    if sorted(z.lower() for z in _ZAHLWORT.findall(gehoert)) != sorted(z.lower() for z in _ZAHLWORT.findall(vorschlag)):
        return False
    wende = [sorted(w.lower() for w in _VERNEINT.findall(s) if w.lower() in ("nicht", "nie", "ohne", "aus", "an", "heller", "dunkler", "wärmer", "kälter") or w.lower().startswith("kein"))
             for s in (gehoert, vorschlag)]
    if wende[0] != wende[1] or aehnlich(gehoert, vorschlag) < MIN_KLANG:
        return False
    # Word by word: "Kirche" -> "Wohnzimmer" is a small change of a long sentence, but the wrong lamp.
    a, b = (re.findall(r"\w+", s.lower()) for s in (gehoert, vorschlag))
    for art, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if art == "replace" and aehnlich(" ".join(a[i:j]), " ".join(b[k:m])) < MIN_KLANG_WORT:
            return False
        if art in ("insert", "delete") and any(len(w) > 3 for w in a[i:j] + b[k:m]):
            return False
    return True


# --- What was learned ------------------------------------------------------------
def _gelernt() -> list[list[str]]:
    try:
        return [p for p in json.loads(DATEI.read_text(encoding="utf-8")) if len(p) == 2]
    except (OSError, ValueError, TypeError):
        return []


_GEMEINT = re.compile(r"^\W*(?:(?:nein|nee|falsch|quatsch)\W+(?:ich\s+)?(?:meinte?|sagte|habe?\s+gesagt)|ich\s+(?:meinte|sagte)|ich\s+habe?\s+(?!dich|dir)\w*\s*gesagt)\b\W*(?:doch|nur)?\W*(.{4,})$", re.I | re.S)


def _einsetzen(vorige: str, richtig: str) -> str:
    """ "Nein, ich meinte Zebrastreifen" corrects one word: put it into the question before, in
    the place of what sounds most like it. A whole sentence is taken as it is."""
    worte, neu = vorige.split(), richtig.rstrip(".?!").split()
    n = len(neu)
    if n > 3 or len(worte) < n + 2:
        return richtig
    klang, i = max((aehnlich(" ".join(worte[i:i + n]), " ".join(neu)), i) for i in range(len(worte) - n + 1))
    if klang < 0.6:
        return richtig
    ende = re.search(r"\W*$", worte[i + n - 1]).group()
    return " ".join(worte[:i] + [" ".join(neu) + ende] + worte[i + n:])


def gemeint(satz: str, vorige: str | None) -> str | None:
    """ "Nein, ich meinte Timer acht Minuten" -> "Timer acht Minuten", or None. If it sounds
    like the question before, the pair is remembered."""
    m = _GEMEINT.match(satz.strip())
    if not m:
        return None
    richtig = m.group(1).strip()
    if vorige:
        richtig = _einsetzen(vorige, richtig)
    if vorige and vorige.lower() != richtig.lower() and aehnlich(vorige, richtig) >= 0.5:
        paare = [p for p in _gelernt() if p[0].lower() != vorige.lower()] + [[vorige[:200], richtig[:200]]]
        try:
            DATEI.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            neu = DATEI.with_suffix(".tmp")
            with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump(paare[-GELERNT_MAX:], f, ensure_ascii=False)
            os.replace(neu, DATEI)
        except OSError as exc:
            sys.stderr.write(f"[hoerkorrektur] {type(exc).__name__}\n")
    return richtig[:1].upper() + richtig[1:]


def vergessen() -> None:
    DATEI.unlink(missing_ok=True)


# --- Repair ---------------------------------------------------------------------
def _raeume() -> list[str]:
    try:
        return [a["name"] for a in json.loads(AREAS.read_text(encoding="utf-8"))["data"]["areas"]]
    except (OSError, ValueError, KeyError):
        return []


_BEFEHL = re.compile(r"^\W*(?:bitte\s+)?(?:schalte?|mache?|stelle?|dimme|setze|öffne|schließe|wie\s+(?:warm|kalt|feucht|hell))\b", re.I)


def _raum_richten(satz: str) -> str:
    """"in der Kirche" -> "in der Küche", but only in a sentence to the house, and only if the
    room does not exist and exactly one sounds like it."""
    raeume = _raeume()
    m = re.search(r"\b(?:im|in der|in dem|in den|vom|von der|ins)\s+(\w{3,})", satz, re.I) if _BEFEHL.match(satz) else None
    if not m or any(m.group(1).lower() in r.lower() for r in raeume):
        return satz
    nah = sorted(((aehnlich(m.group(1), r), r) for r in raeume), reverse=True)
    if not nah or nah[0][0] < MIN_KLANG_RAUM or len(nah) > 1 and nah[1][0] > nah[0][0] - 0.1:
        return satz
    return satz[:m.start(1)] + nah[0][1] + satz[m.end(1):]


_TIMER_ANFANG = re.compile(r"^\W*(\w+(?:\s+mal)?)\W+(?=(?:\d+|\w+)\s*(?:sekunden?|minuten?|stunden?)\b)", re.I)


def _timer_richten(satz: str) -> str:
    """ "Teil mal acht Minuten …" -> "Timer acht Minuten …": a sentence that starts with
    something like "Timer" and a duration means nothing else."""
    m = _TIMER_ANFANG.match(satz)
    if m and _klang(m.group(1)).startswith("t") and aehnlich(m.group(1), "Timer") >= 0.5:
        return "Timer " + satz[m.end():]
    return satz


# What follows is the owner's own content: only the beginning may be repaired.
_WOERTLICH = re.compile(r"^\W*(?:sprich|sage?|wiederhole?)\b", re.I)
_MERKE = re.compile(r"^\W*merk(?:e|t|en)?\s+(?:dir|ihr|mir)\b\W*(?:dass|das)?\W*", re.I)


def _vorschlag(gehoert: str, vorige: str | None) -> str:
    """Ask the local chat model; never the external one: this is what was said at home."""
    import requests
    if str(REPO / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO / "scripts"))
    from rag import core
    gelernt = "\n".join(f"„{a}“ war „{b}“" for a, b in TYPISCH + _gelernt()[-15:])
    regeln = (
        "Du korrigierst Sätze, die eine deutsche Spracherkennung mitgeschrieben hat. Der Satz geht an einen Assistenten für Zuhause, "
        "der auch Wissensfragen beantwortet. Ersetze nur Wörter, die offensichtlich falsch gehört wurden, durch fast gleich klingende, die einen sinnvollen Satz ergeben. "
        "Beantworte nichts, füge nichts hinzu, lasse nichts weg, ändere keine Zahlen und keinen Satzbau. Ist der Satz schon sinnvoll, gib ihn unverändert zurück. "
        "Antworte nur mit dem Satz.\n\nSo etwas wird oft gesagt:\n" + BEISPIELE
        + "\n\nRäume: " + ", ".join(_raeume())
        + f"\n\nBeispiele für falsch Gehörtes:\n{gelernt}" + (f"\n\nDie Frage davor war: {vorige}" if vorige else ""))
    r = requests.post(f"{core.OLLAMA_URL}/api/chat", timeout=ZEITGRENZE_S, json={
        "model": core.ANSWER_MODEL, "think": False, "stream": False,
        "messages": [{"role": "system", "content": regeln}, {"role": "user", "content": gehoert}],
        "options": {"num_ctx": core.ANSWER_NUM_CTX, "num_predict": 90, "temperature": 0}})
    r.raise_for_status()
    return (r.json()["message"]["content"] or "").strip().strip("„“\"")


def _bekannt(satz: str) -> str | None:
    """Exactly the same mistake again?"""
    def glatt(t: str) -> str:
        return re.sub(r"\W", "", t.lower())
    return next((richtig for falsch, richtig in reversed(_gelernt()) if glatt(falsch) == glatt(satz)), None)


def korrigieren(gehoert: str, vorige: str | None = None) -> str:
    """The sentence as it was probably said. Any failure gives back what was heard."""
    satz = _timer_richten(_raum_richten(re.sub(r"\s+", " ", gehoert or "").strip()))
    # "Erinnere nicht um neun …" is never said, "mich" is. The rules below would protect the "nicht".
    satz = re.sub(r"^(\W*(?:erinner[en]?|weck[e]?))\s+(?:nicht|dich|sich)\b", r"\1 mich", satz, flags=re.I)
    if not 2 <= len(satz.split()) <= MAX_WORTE:
        return satz
    bekannt = _bekannt(satz)
    if bekannt or _WOERTLICH.match(satz):
        return bekannt or satz
    m = _MERKE.match(satz)
    if m:
        return "Merk dir, dass " + satz[m.end():] if satz[m.end():] else satz
    try:
        neu = _vorschlag(satz, vorige)
    except Exception as exc:  # noqa: BLE001 -- too slow or not there: then without
        sys.stderr.write(f"[hoerkorrektur] {type(exc).__name__}\n")
        return satz
    fertig = neu if erlaubt(satz, neu) else satz
    return _bekannt(fertig) or fertig                     # the pair may name the repaired sentence


if __name__ == "__main__":                               # try it: hoerkorrektur.py "Teil mal acht Minuten"
    t0 = time.time()
    print(korrigieren(" ".join(sys.argv[1:])), f"({time.time() - t0:.1f} s)")
