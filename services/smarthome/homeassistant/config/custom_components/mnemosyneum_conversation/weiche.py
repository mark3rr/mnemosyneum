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
# 2026-11-22). "sonnig" instead of the stem "sonn", so "Sonntag" doesn't match.
WETTERWOERTER = (
    "wetter", "regen", "regn", "schnee", "schneit", "sonne", "sonnig", "bewölkt",
    "bewoelkt", "wolk", "nebel", "neblig", "vorhersage", "frost", "frier", "hagel",
    "sturm", "stürm", "glätte", "glatt", "regenschirm", "schirm",
)

# Polite filler words at the front ("frage nach der Temperatur …"): Assist understands
# the sentence without them; with them it took the rest for a room name.
_FUELLWOERTER = re.compile(r"^(?:(?:frage|frag|sag mir|ich möchte wissen|bitte)\s+)+", re.IGNORECASE)


def ist_wetterfrage(text: str) -> bool:
    """Is it about the weather? Then the integration answers itself (wetter.py),
    not the built-in agent (it can't forecast) and not the
    knowledge base (it would guess)."""
    woerter = re.findall(r"\w+", fuer_assist(text).lower())
    return any(wort.startswith(WETTERWOERTER) for wort in woerter)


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
