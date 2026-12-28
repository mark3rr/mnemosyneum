"""Sound library by voice (ADR-0225): "Spiel den Ruf eines Raben" and "Schneide Kaffee aus der
aktuellen Folge Gemischtes Hack".

Both are answered by the Mnemosyneum's Job API on the same machine (host network), which knows
the library and cuts in the background. Called by musik.py (a wish that may mean a sound) and
conversation.py (an order to cut). Which sentences are meant is decided in musikbitte.py.
"""
from __future__ import annotations

import asyncio
import logging

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)
API = "http://127.0.0.1:5070/v1/ton"       # answers these questions without a key, only to this machine


async def ton_finden(hass: HomeAssistant, wunsch: str) -> dict | None:
    """{"id", "titel", "adresse"} of the sound that is meant, or None -- then it is music."""
    try:
        async with async_get_clientsession(hass).get(f"{API}/finden", params={"q": wunsch}, timeout=aiohttp.ClientTimeout(total=4)) as r:
            treffer = (await r.json()).get("treffer") if r.status == 200 else None
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as fehler:
        _LOGGER.warning("Tonbibliothek nicht erreichbar: %s", type(fehler).__name__)
        return None
    return {**treffer, "adresse": f"{API}/{treffer['id']}/ton.mp3"} if treffer else None


async def schneiden(hass: HomeAssistant, satz: str) -> str:
    """Hand the order over; the answer says what happens now or what is missing."""
    try:
        async with async_get_clientsession(hass).post(f"{API}/befehl", json={"text": satz}, timeout=aiohttp.ClientTimeout(total=60)) as r:
            daten = await r.json()
            return daten["antwort"] if r.status == 200 else daten["error"]["message"].rstrip(".!?") + ("?" if daten["error"]["message"].endswith("?") else ".")
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError) as fehler:
        _LOGGER.warning("Tonbibliothek nicht erreichbar: %s", type(fehler).__name__)
        return "Die Tonbibliothek antwortet gerade nicht."
