"""A synchronous HTTP endpoint for the Alexa bridge (ADR-0046, Sprint 013).

Home Assistant's `automation: trigger: webhook` is fire-and-forget --
it acknowledges the HTTP request immediately and runs the automation
asynchronously, with no way to return a computed value in the same
response (verified directly against this HA version's own
`webhook/trigger.py`: it calls `async_run_hass_job` and never awaits a
result). An Alexa Skill's Lambda needs the answer back in the same
request/response cycle, so a real synchronous endpoint is needed
instead -- a `HomeAssistantView`, registered inside Home Assistant's
own webserver and authenticated with HA's standard Long-Lived Access
Token mechanism (the same auth every external HA REST API caller
already uses), not a new port or service on Mnemosyneum itself. This
keeps ADR-0039's principle intact: Home Assistant remains the sole
trust boundary between the internet and Mnemosyneum's own network --
this view calls the Ask API at `localhost:5060` (never touches the
physical LAN), and the internet-facing side is whatever already
exposes Home Assistant itself (Nabu Casa Cloud or the user's own
reverse proxy/port-forward -- a real, required deployment decision,
not made here, see docs/architecture/ALEXA-DEPLOYMENT.md).
"""
from __future__ import annotations

import logging
from pathlib import Path

import aiohttp
from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import ASK_API_URL, API_KEY_FILE

_LOGGER = logging.getLogger(__name__)


class MnemosyneumAskView(HomeAssistantView):
    """POST /api/mnemosyneum/ask {"question": "..."} -> {"answer": "...", "sources": [...]}

    Requires a valid Home Assistant Long-Lived Access Token (standard
    HA REST API auth, `Authorization: Bearer <token>`) -- created once
    by the account owner under Profile -> Security -> Long-Lived
    Access Tokens, exactly like any other external HA API integration.
    """

    url = "/api/mnemosyneum/ask"
    name = "api:mnemosyneum:ask"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("invalid JSON body", status_code=400)

        question = body.get("question", "")
        if not question:
            return self.json_message("missing 'question'", status_code=400)

        try:
            api_key = Path(API_KEY_FILE).read_text().strip()
        except OSError as exc:
            _LOGGER.error("Mnemosyneum API key not readable: %s", exc)
            return self.json_message("Mnemosyneum API key not readable", status_code=500)

        session = async_get_clientsession(hass)
        try:
            async with session.post(
                ASK_API_URL,
                json={"question": question, "spoken": bool(body.get("spoken", True))},
                headers={"X-Mnemo-Api-Key": api_key},
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                data = await resp.json()
                return web.json_response(data, status=resp.status)
        except Exception as exc:  # noqa: BLE001 -- any failure must return a clean HTTP error, not crash
            _LOGGER.warning("Mnemosyneum Ask API unreachable: %s", exc)
            return self.json_message(f"Mnemosyneum Ask API unreachable: {exc}", status_code=502)


async def async_register_view(hass: HomeAssistant) -> None:
    hass.http.register_view(MnemosyneumAskView())
