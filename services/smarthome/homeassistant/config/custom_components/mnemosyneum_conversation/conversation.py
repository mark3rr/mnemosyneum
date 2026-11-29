"""The actual conversation agent entity -- calls the Ask API and
reads back its answer through Assist's own TTS. See __init__.py's
module docstring for the overall bridge architecture.

ADR-0115 (lokale Sprachsteuerung statt Alexa): Hausfragen ("Wie warm ist
es im Badezimmer?", "Schalte das Licht ein") gehen zuerst an den
eingebauten Assist-Agenten von Home Assistant, alles andere an die
Mnemosyneum-Wissensbasis -- Entscheidung in weiche.py. So reicht EINE
Assist-Pipeline "Mnemosyneum" für Zuhause und Wissen.

Sprint 013 (ADR-0045, Prioritaet 2): streams the answer into Home
Assistant's own chat log via async_add_delta_content_stream(), the
same delta-streaming API HA's built-in conversation agents use -- text
displayed in the Assist panel appears progressively instead of only
once the full answer is ready. Spoken (TTS) output still necessarily
waits for the complete text (Piper/Assist TTS synthesizes a whole
utterance, not a live token stream), so the user-visible benefit is
specific to the Assist panel's text display, not to voice playback.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

import aiohttp

from homeassistant.components import conversation
from homeassistant.components.conversation import ConversationEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import API_KEY_FILE, ASK_API_STREAM_URL, DOMAIN
from .weiche import fuer_assist, ist_hausfrage, ist_wetterfrage
from .wetter import wetter_antwort

# Der eingebaute Agent von Home Assistant (Geräte, Räume, Zustände)
EINGEBAUTER_AGENT = "conversation.home_assistant"

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MnemosyneumConversationAgent(entry)])


class MnemosyneumConversationAgent(ConversationEntity):
    _attr_name = "Mnemosyneum"
    _attr_supported_languages: list[str] | Literal["*"] = ["de", "de-DE"]
    _attr_supports_streaming = True

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}"

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return self._attr_supported_languages

    async def _stream_deltas(self, question: str):
        """Async generator of delta dicts for
        chat_log.async_add_delta_content_stream() -- consumes the Ask
        API's Server-Sent Events (core.answer_stream()'s event shape,
        SSE-wrapped by api_server.py) and re-yields each text chunk as
        a content delta. A single {"role": "assistant"} delta must
        come first (HA's own convention: it starts a new message), all
        following deltas only carry incremental "content"."""
        yield {"role": "assistant"}

        try:
            # Dateizugriff im Hintergrund-Thread: direkt in der Ereignisschleife
            # blockiert er Home Assistant kurz (Warnung "Detected blocking call")
            api_key = (await self.hass.async_add_executor_job(Path(API_KEY_FILE).read_text)).strip()
        except OSError as exc:
            yield {"content": f"Mnemosyneum-API-Schluessel nicht lesbar: {exc}"}
            return

        session = async_get_clientsession(self.hass)
        try:
            async with session.post(
                ASK_API_STREAM_URL,
                # kurz: gemeinsame Kurzantwort-Einstellung aller Sprachwege (ADR-0115)
                json={"question": question, "spoken": True, "kurz": True},
                headers={"X-Mnemo-Api-Key": api_key},
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                if resp.status != 200:
                    yield {"content": f"Mnemosyneum-API antwortete mit Status {resp.status}."}
                    return
                async for raw_line in resp.content:
                    line = raw_line.decode("utf-8").strip()
                    if not line.startswith("data: "):
                        continue
                    event = json.loads(line[len("data: "):])
                    if event["type"] == "chunk":
                        yield {"content": event["text"]}
                    elif event["type"] == "done":
                        return
        except Exception as exc:  # noqa: BLE001 -- any failure must speak an error, not crash Assist
            _LOGGER.warning("Mnemosyneum Ask API nicht erreichbar: %s", exc)
            yield {"content": "Mnemosyneum ist gerade nicht erreichbar."}

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log
    ) -> conversation.ConversationResult:
        # Wetterfrage? Selbst aus der HA-Wetter-Entität beantworten -- der
        # eingebaute Agent kann keine Vorhersage, das LLM würde raten
        # (ADR-0115, wetter.py).
        if ist_wetterfrage(user_input.text):
            antwort = await wetter_antwort(self.hass)
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        # Hausfrage? Dann antwortet der eingebaute Agent -- auch mit "nicht
        # gefunden", statt dass die Wissensbasis alte Werte aus Dokumenten
        # vorliest (ADR-0114/0115).
        bereiche = [bereich.name.lower() for bereich in ar.async_get(self.hass).async_list_areas()]
        if ist_hausfrage(user_input.text, bereiche):
            ergebnis = await conversation.async_converse(
                self.hass, fuer_assist(user_input.text), None, user_input.context,
                language=user_input.language, agent_id=EINGEBAUTER_AGENT, device_id=user_input.device_id)
            antwort = ergebnis.response.speech.get("plain", {}).get("speech", "")
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        async for _content in chat_log.async_add_delta_content_stream(
            user_input.agent_id, self._stream_deltas(user_input.text)
        ):
            pass  # each delta is already applied to chat_log as it arrives

        return conversation.async_get_result_from_chat_log(user_input, chat_log)
