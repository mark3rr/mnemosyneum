"""Weather answer from the Home Assistant weather entity (ADR-0115).

Why a module of its own: the built-in Assist agent only knows the rigid
question "Wie ist das Wetter?" and only returns the current value; forecasts
("Wie wird das Wetter morgen?", "Regnet es morgen?") it can't do, and
it interprets "Wetter heute" as a room name. The language model in turn would
freely invent weather. So the integration answers weather questions here
itself -- deterministically from real HA data, never guessed.

Called by: conversation.py, when weiche.ist_wetterfrage() matches.
Data source: the first `weather.*` entity in Home Assistant (for us
`weather.forecast_home`), current state + service `weather.get_forecasts`
(daily forecast). No entity found -> honest error message.
"""
from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# --- Translating HA weather states into German ------------------------------
# HA delivers English keys (condition); here the speakable equivalents.
ZUSTAND_DE = {
    "clear-night": "klar",
    "cloudy": "bewölkt",
    "fog": "neblig",
    "hail": "Hagel",
    "lightning": "Gewitter",
    "lightning-rainy": "Gewitter mit Regen",
    "partlycloudy": "teilweise bewölkt",
    "pouring": "starker Regen",
    "rainy": "regnerisch",
    "snowy": "Schnee",
    "snowy-rainy": "Schneeregen",
    "sunny": "sonnig",
    "windy": "windig",
    "windy-variant": "windig",
    "exceptional": "außergewöhnlich",
}


def _zustand(code: str | None) -> str:
    """HA-Zustandscode -> deutsches Wort (unbekanntes gibt den Code zurück)."""
    if not code:
        return "unbekannt"
    return ZUSTAND_DE.get(code, code)


def _grad(wert) -> str:
    """Temperatur sprechbar runden: 2.9 -> '3 Grad', -1.9 -> 'minus 2 Grad'."""
    if wert is None:
        return "unbekannt"
    gerundet = round(float(wert))
    if gerundet < 0:
        return f"minus {abs(gerundet)} Grad"
    return f"{gerundet} Grad"


def _wetter_entitaet(hass: HomeAssistant) -> str | None:
    """Erste verfügbare Wetter-Entität (generisch, nicht fest verdrahtet)."""
    bevorzugt = hass.states.get("weather.forecast_home")
    if bevorzugt is not None:
        return "weather.forecast_home"
    for zustand in hass.states.async_all("weather"):
        return zustand.entity_id
    return None


async def wetter_antwort(hass: HomeAssistant) -> str:
    """Baut eine kurze, gesprochene Wetterauskunft: aktuell + heute + morgen."""
    entitaet = _wetter_entitaet(hass)
    if entitaet is None:
        return "Ich habe keine Wetterdaten. In Home Assistant ist keine Wetter-Entität eingerichtet."

    zustand = hass.states.get(entitaet)
    jetzt_code = zustand.state if zustand else None
    jetzt_temp = zustand.attributes.get("temperature") if zustand else None

    # Fetch the daily forecast via the HA service (returns response data).
    tage: list[dict] = []
    try:
        antwort = await hass.services.async_call(
            "weather", "get_forecasts",
            {"type": "daily", "entity_id": entitaet},
            blocking=True, return_response=True,
        )
        tage = (antwort or {}).get(entitaet, {}).get("forecast", []) or []
    except Exception as exc:  # noqa: BLE001 -- without a forecast at least state the current value
        _LOGGER.warning("Wetter-Vorhersage nicht abrufbar: %s", exc)

    # --- Assemble the sentence ----------------------------------------------
    teile = [f"Aktuell {_grad(jetzt_temp)}, {_zustand(jetzt_code)}."]

    if tage:
        heute = tage[0]
        teile.append(
            f"Heute bis {_grad(heute.get('temperature'))}, "
            f"nachts {_grad(heute.get('templow'))}."
        )
    if len(tage) > 1:
        morgen = tage[1]
        teile.append(
            f"Morgen {_zustand(morgen.get('condition'))}, "
            f"{_grad(morgen.get('temperature'))} bis {_grad(morgen.get('templow'))}."
        )

    # Precipitation hint from today+tomorrow (answers "brauche ich einen Schirm?").
    regen = [t.get("precipitation") or 0 for t in tage[:2]]
    if tage:
        if max(regen, default=0) > 0:
            teile.append("Niederschlag ist möglich, ein Regenschirm kann sinnvoll sein.")
        else:
            teile.append("Niederschlag ist nicht zu erwarten.")

    return " ".join(teile)
