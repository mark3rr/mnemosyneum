"""Mnemosyneum Conversation Agent (ADR-0043, Sprint 012).

Registers Mnemosyneum as a Home Assistant Assist conversation agent --
a spoken or typed question via Assist (voice satellite, the Assist
panel, or the mobile app) is forwarded to Mnemosyneum's Ask API
(scripts/rag/api_server.py, ADR-0042) and the grounded answer is read
back through Assist's own text-to-speech. No retrieval/LLM logic lives
here at all: this component is a thin bridge, exactly like the planned
Alexa bridge (ADR-0039) -- "die Intelligenz befindet sich
ausschliesslich im Mnemosyneum," Home Assistant is only an input/output
device.

`network_mode: host` (compose/smarthome/homeassistant.yml) means this
container shares the host's network namespace directly, so the Ask API
(bound on the host, scripts/systemd/mnemo-ask-api.service) is reachable
at plain `http://localhost:5060` -- no extra_hosts/host.docker.internal
mapping needed, unlike Open WebUI's bridge-networked container.

Since Sprint 013 (ADR-0046), this component also registers a
synchronous HTTP view (`http_view.py`, `/api/mnemosyneum/ask`) for the
Alexa bridge -- Home Assistant's own `webhook` automation trigger is
fire-and-forget and cannot return a computed answer in the same
response, so a real view registered in HA's own webserver (with HA's
standard Long-Lived Access Token auth) is used instead.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .http_view import async_register_view

PLATFORMS = ["conversation"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_view(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
