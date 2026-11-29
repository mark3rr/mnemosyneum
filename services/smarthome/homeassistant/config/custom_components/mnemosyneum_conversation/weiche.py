"""Weiche: Hausfrage an Home Assistant, Wissensfrage an Mnemosyneum (ADR-0115).

Warum eine eigene Weiche: Der eingebaute Assist-Agent ist selbst keine
brauchbare Entscheidungshilfe -- er beantwortet Wissensfragen falsch ("Wer
ist Albert Einstein?" -> "Keins") und meldet für Haus- und Wissensfragen
denselben Fehler (getestet 14.11.2026, ADR-0114). Auch "lokale Befehle
bevorzugen" der Assist-Pipeline hilft deshalb nicht. Die Entscheidung fällt
hier, an eindeutigen Merkmalen:

  - ein Befehlswort am Anfang (schalte, mach, stelle …),
  - ein Raumname aus Home Assistant (live aus der Bereichsliste),
  - ein Gerätewort (Licht, Temperatur, warm, Steckdose …).

Dieselben Regeln nutzt übergangsweise die Alexa-Brücke
(alexa/bruecke/alexa_bruecke.py); fällt sie weg (Abschied von Amazon),
bleibt dieses Modul die einzige Umsetzung.
"""
from __future__ import annotations

import re

# Befehlswörter am Satzanfang: eindeutig ein Befehl ans Haus
BEFEHLSWOERTER = ("schalte", "mach", "mache", "stelle", "dimme", "setze", "aktiviere", "deaktiviere")

# Wortanfänge, an denen eine Hausfrage erkannt wird ("lichter" passt zu "licht")
HAUSWOERTER = (
    "licht", "lampe", "leuchte", "temperatur", "warm", "kalt", "grad", "heiz", "thermostat",
    "feucht", "luftfeucht", "steckdose", "schalter", "rollladen", "rollo", "jalousie", "fenster",
    "tür", "garage", "sensor", "ventilator", "lüft", "klima", "strom", "verbrauch", "fernseher",
)

# Wetter ist ein Sonderfall: der eingebaute Assist-Intent kennt nur die eine
# starre Frage "Wie ist das Wetter?" (nur Momentanwert) und deutet "Wetter
# heute/morgen" fälschlich als Raumnamen. Vorhersagen kann er gar nicht.
# Deshalb beantwortet die Integration Wetter SELBST aus der HA-Wetter-Entität
# (wetter.py) -- robust für jede Formulierung, nie geraten (ADR-0115,
# 22.11.2026). "sonnig" statt Stamm "sonn", damit "Sonntag" nicht greift.
WETTERWOERTER = (
    "wetter", "regen", "regn", "schnee", "schneit", "sonne", "sonnig", "bewölkt",
    "bewoelkt", "wolk", "nebel", "neblig", "vorhersage", "frost", "frier", "hagel",
    "sturm", "stürm", "glätte", "glatt", "regenschirm", "schirm",
)

# Höflichkeits-Füllwörter vorn ("frage nach der Temperatur …"): Assist versteht
# den Satz ohne sie; mit ihnen hielt er den Rest für einen Raumnamen.
_FUELLWOERTER = re.compile(r"^(?:(?:frage|frag|sag mir|ich möchte wissen|bitte)\s+)+", re.IGNORECASE)


def ist_wetterfrage(text: str) -> bool:
    """Geht es ums Wetter? Dann antwortet die Integration selbst (wetter.py),
    nicht der eingebaute Agent (der kann keine Vorhersage) und nicht die
    Wissensbasis (die würde raten)."""
    woerter = re.findall(r"\w+", fuer_assist(text).lower())
    return any(wort.startswith(WETTERWOERTER) for wort in woerter)


def ist_hausfrage(text: str, bereiche: list[str]) -> bool:
    """Geht es ums Zuhause? Befehlswort, Raumname oder Gerätewort im Satz."""
    satz = fuer_assist(text).lower()
    woerter = re.findall(r"\w+", satz)
    if woerter and woerter[0] in BEFEHLSWOERTER:
        return True
    if any(bereich in satz for bereich in bereiche):
        return True
    return any(wort.startswith(HAUSWOERTER) for wort in woerter)


def fuer_assist(text: str) -> str:
    """Satz für den eingebauten Assist-Agenten aufbereiten: Füllwörter vorn weg."""
    return _FUELLWOERTER.sub("", text.strip()) or text
