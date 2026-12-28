"""Switch: house question to Home Assistant, knowledge question to Mnemosyneum (ADR-0115).

Why a separate switch: the built-in Assist agent itself is no
usable decision aid -- it answers knowledge questions wrongly ("Wer
ist Albert Einstein?" -> "Keins") and reports the same error for house and knowledge
questions (tested 2026-11-14, ADR-0114). So the Assist pipeline's "prefer local
commands" doesn't help either. The decision is made
here, based on unambiguous features:

  - a command word at the start (schalte, mach, stelle …),
  - a room name from Home Assistant (live from the area list),
  - a device word (Licht, Temperatur, warm, Steckdose …).

The Alexa bridge uses the same rules for the time being
(alexa/bruecke/alexa_bruecke.py); if it goes away (farewell to Amazon),
this module remains the only implementation.
"""
from __future__ import annotations

import re

# Command words at the start of a sentence: unambiguously a command to the house
BEFEHLSWOERTER = ("schalte", "mach", "mache", "stelle", "dimme", "setze", "aktiviere", "deaktiviere")

# Word beginnings that identify a house question ("lichter" matches "licht")
HAUSWOERTER = (
    "licht", "lampe", "leuchte", "temperatur", "warm", "kalt", "grad", "heiz", "thermostat",
    "feucht", "luftfeucht", "steckdose", "schalter", "rollladen", "rollo", "jalousie", "fenster",
    "tür", "garage", "sensor", "ventilator", "lüft", "klima", "strom", "verbrauch", "fernseher",
)

# Weather is a special case: the built-in Assist intent only knows the one
# rigid question "Wie ist das Wetter?" (current value only) and wrongly interprets
# "Wetter heute/morgen" as room names. It can't do forecasts at all.
# So the integration answers weather ITSELF from the HA weather entity
# (wetter.py) -- robust for any phrasing, never guessed (ADR-0115,
# 2026-11-22). "sonnig" instead of the stem "sonn", so "Sonntag" doesn't match; "sonne"
# only as a whole word, or "Sonnensystem" got the weather report (2026-12-27).
WETTERWOERTER = (
    "wetter", "regen", "regn", "schnee", "schneit", "sonnig", "sonnensch", "bewölkt",
    "bewoelkt", "wolk", "nebel", "neblig", "vorhersage", "frost", "frier", "hagel",
    "sturm", "stürm", "glätte", "glatt", "regenschirm", "schirm",
)

# Polite filler words at the front ("frage nach der Temperatur …"): Assist understands
# the sentence without them; with them it took the rest for a room name.
_FUELLWOERTER = re.compile(r"^(?:(?:frage|frag|sag mir|ich möchte wissen|bitte)\s+)+", re.IGNORECASE)


# --- "Say this" and "read that to me" (ADR-0215) -----------------------------
# Pure text matching, also loaded by scripts/rag/vorlesen.py, which does the reading:
# one place decides on every path what is such a request.
_ANREDE = re.compile(r"^(?:(?:hey|hallo|nemo|mnemo|mnemote|bitte|kannst du|könntest du|kannst du mir|könntest du mir)[\s,]+)+", re.I)
_FOLGENDES = r"(?:folgendes|folgenden (?:satz|text)|den (?:satz|text)|diesen (?:satz|text))"
# "Sprich lauter" or "wiederhole das" is not a text to be spoken.
_KEIN_TEXT = re.compile(r"^(?:lauter|leiser|langsamer|schneller|deutlicher|weiter|mit|über|von|deutsch|englisch|"
                        r"das|das (?:bitte|noch ?mal)|noch ?(?:ein)?mal|bitte)\b[\s\w]{0,12}$|^(?:mit|über|von)\s", re.I)
# "Sag mir, wie …", "sag die Uhrzeit": wants information, not an echo.
_AUSKUNFT = re.compile(r"^(?:mir|uns|ihm|ihr|mal|bescheid|etwas|was|wie|wer|wen|wo|woher|wohin|wann|warum|wieso|ob|"
                       r"welche\w*|der|die|das|den|dem|ein|eine|einen|meine?n?)\b", re.I)


# "Lies das noch mal vor", "wiederhole die Antwort": the last answer once more.
_LETZTE = re.compile(r"^(?:(?:lies|lese?)(?: mir| uns)?(?: bitte)?|wiederhole?(?: bitte)?|sage?(?: bitte)?)\s+"
                     r"(?:das|es|die (?:letzte )?antwort)(?: bitte)?(?: noch ?(?:ein)?mal)?(?: bitte)?(?: vor)?(?: bitte)?[.!?]*$", re.I)


def vorlesebitte(text: str) -> tuple[str, str] | None:
    """("text", words to speak exactly), ("dokument", what to read out) or
    ("letzte", "") for the last answer; None when it is an ordinary question."""
    satz = _ANREDE.sub("", text.strip())
    if _LETZTE.match(satz):
        return "letzte", ""
    m = re.match(rf"(?:sprich|spreche?|wiederhole?)(?: mir)?(?: bitte)?(?: {_FOLGENDES})?(?: nach)?\s*[:,]?\s+(.+)$", satz, re.I | re.S)
    if m:
        inhalt = m.group(1).strip()
        return None if _KEIN_TEXT.match(inhalt.rstrip(".!")) else ("text", inhalt)
    m = re.match(rf"sage?(?: bitte)?(?:\s*:\s*| {_FOLGENDES}\s*[:,]?\s+)(.+)$", satz, re.I | re.S)
    if m:
        return "text", m.group(1).strip()
    m = re.match(r"sage?(?: bitte)?\s+(.+)$", satz, re.I | re.S)
    if m:
        inhalt = m.group(1).strip()
        return None if inhalt.endswith("?") or _AUSKUNFT.match(inhalt) else ("text", inhalt)
    m = re.match(rf"(?:lies|lese?)(?: mir| uns)?(?: bitte)?(?: mal)?(?: {_FOLGENDES})?(?: vor)?\s*:\s*(.+)$", satz, re.I | re.S) \
        or re.match(rf"(?:lies|lese?)(?: mir| uns)?(?: bitte)?(?: mal)? {_FOLGENDES} vor[,.]?\s+(.+)$", satz, re.I | re.S)
    if m:
        return "text", m.group(1).strip()
    m = re.match(r"(?:lies|lese?)(?: mir| uns)?(?: bitte)?(?: mal)?\s+(.+?)(?: bitte)? vor(?: bitte)?[.!?]*$", satz, re.I | re.S) \
        or re.match(r"(?:mir |uns )?(?:bitte )?(.+?) vorlesen[.!?]*$", satz, re.I | re.S)
    return ("dokument", m.group(1).strip()) if m else None


# --- "Remind me" (ADR-0218) ---------------------------------------------------
# Also loaded by scripts/jobs/zeit_erinnerungen.py, which reads the time and keeps the
# reminder. "Das erinnert mich an …" and "Erinnerst du dich …" are something else.
_ERINNERN = re.compile(r"\b(?:erinner(?:e|n|st)?|weck(?:e|en|st)?)\s+(?:du\s+)?mich\b|\bmich\b.{0,200}\b(?:erinnern|wecken)\b", re.I)
_ERINNERUNGEN = re.compile(r"^(?:\W|bitte|kannst du|nemo|mnemo)*(?:(?:welche|was für)\b.*\berinnerungen\b.*\b(?:ich|offen\w*|heute|morgen|noch|an)\b"
                           r"|(?:zeige?|lies|nenne?|sage?)\b.*\berinnerungen\b|habe? ich\b.*\berinnerung(?:en)?\b"
                           r"|(?:meine|offene|alle) erinnerungen\W*$"
                           r"|(?:lösche?|streiche?|entferne?|storniere?|vergiss)\b.*\berinnerung(?:en)?\b)", re.I)


# "Spiel das Lied Weck mich auf" wants music: it was taken for a wake-up call (2026-12-28).
_SPIELEN = re.compile(r"^\W*(?:(?:hey|hallo|nemo|mnemo|bitte|kannst du|könntest du)\W+)*spiele?\b", re.I)


def erinnerungsbitte(text: str) -> bool:
    """Set, list or delete a reminder?"""
    if _SPIELEN.match(text):
        return False
    return bool(_ERINNERN.search(text) or _ERINNERUNGEN.match(text.strip()))


# --- What the voice device itself does best -------------------------------------
# A timer set here rings on the device that was asked; "Abbrechen" ends the conversation.
_GERAETESACHE = re.compile(r"\btimer\b|\b(?:auf|zur|in) (?:die |der |meine |meiner )?einkaufsliste\b"
                           r"|^\W*(?:abbrechen|abbruch|vergiss es|schon gut|egal|nichts)\W*$", re.I)


def geraetesache(text: str) -> str | None:
    """The sentence for the built-in agent if it should try first, without the commas that
    speech recognition adds ("Timer, zwei Minuten."); None otherwise. Questions about how
    something works stay knowledge questions."""
    if not _GERAETESACHE.search(text) or re.match(r"^\W*(?:was|warum|wieso|wozu|welche\w*|wer|wie (?!lange|viel))", text, re.I):
        return None
    return re.sub(r"\s+", " ", re.sub(r"[,.:;!?]+(?!\d)", " ", text)).strip()


def ist_wetterfrage(text: str) -> bool:
    """Is it about the weather? Then the integration answers itself (wetter.py),
    not the built-in agent (it can't forecast) and not the
    knowledge base (it would guess)."""
    woerter = re.findall(r"\w+", fuer_assist(text).lower())
    return any(wort == "sonne" or wort.startswith(WETTERWOERTER) for wort in woerter)


def ist_hausfrage(text: str, bereiche: list[str]) -> bool:
    """Is it about the home? Command word, room name or device word in the sentence."""
    satz = fuer_assist(text).lower()
    woerter = re.findall(r"\w+", satz)
    if woerter and woerter[0] in BEFEHLSWOERTER:
        return True
    if any(bereich in satz for bereich in bereiche):
        return True
    return any(wort.startswith(HAUSWOERTER) for wort in woerter)


def fuer_assist(text: str) -> str:
    """Prepare the sentence for the built-in Assist agent: leading filler words removed."""
    return _FUELLWOERTER.sub("", text.strip()) or text
