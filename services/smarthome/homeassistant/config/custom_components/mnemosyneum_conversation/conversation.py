"""The actual conversation agent entity -- calls the Ask API and
reads back its answer through Assist's own TTS. See __init__.py's
module docstring for the overall bridge architecture.

ADR-0115 (local voice control instead of Alexa): house questions ("Wie warm ist
es im Badezimmer?", "Schalte das Licht ein") first go to Home Assistant's
built-in Assist agent, everything else to the
Mnemosyneum knowledge base -- decided in weiche.py. So ONE
Assist pipeline "Mnemosyneum" suffices for home and knowledge.
Music goes to Music Assistant (musik.py, ADR-0223), colours of the light to licht.py (ADR-0228).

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
from .licht import licht_antwort
from .musik import musik_antwort
from .musikbitte import schnittbitte
from .ton import schneiden
from .weiche import erinnerungsbitte, fuer_assist, geraetesache, ist_hausfrage, ist_wetterfrage, vorlesebitte
from .wetter import wetter_antwort

# Home Assistant's built-in agent (devices, rooms, states)
EINGEBAUTER_AGENT = "conversation.home_assistant"

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MnemosyneumConversationAgent(entry)])


class MnemosyneumConversationAgent(ConversationEntity):
    _attr_name = "Mnemosyneum"
    # ADR-0157: every language -- the knowledge answers come from the language
    # model (answers in the language of the question), house commands go to
    # Home Assistant's built-in agent, which has intents for many languages.
    # Language packs (scripts/sprachen/sprachpakete.py) add one pipeline per language.
    _attr_supported_languages: list[str] | Literal["*"] = "*"
    _attr_supports_streaming = True

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}"

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return self._attr_supported_languages

    async def _stream_deltas(self, question: str, language: str | None = None, device_id: str | None = None):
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
        geliefert = False   # did any answer text arrive? (see "done" below)
        try:
            async with session.post(
                ASK_API_STREAM_URL,
                # kurz: gemeinsame Kurzantwort-Einstellung aller Sprachwege (ADR-0115)
                # language: the pipeline's language (ADR-0157 language packs) -> answer in it
                # geraet: whether THIS device may hear private knowledge (page "Datenschutz", ADR-0221)
                json={"question": question, "spoken": True, "kurz": True, "language": language, "geraet": device_id},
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
                        geliefert = True
                        yield {"content": event["text"]}
                    elif event["type"] == "done":
                        # No match: the API sends only "done" with a fixed answer and no
                        # chunks -- without this, Assist got an empty answer
                        # ("Unable to get response", found 2026-12-06).
                        if not geliefert and event.get("answer"):
                            yield {"content": event["answer"]}
                        return
        except Exception as exc:  # noqa: BLE001 -- any failure must speak an error, not crash Assist
            _LOGGER.warning("Mnemosyneum Ask API nicht erreichbar: %s", exc)
            yield {"content": "Mnemosyneum ist gerade nicht erreichbar."}

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log
    ) -> conversation.ConversationResult:
        # Weather question? Answer it ourselves from the HA weather entity -- the
        # built-in agent can't forecast, the LLM would guess
        # (ADR-0115, wetter.py).
        # "Sprich: Das Licht ist aus" must not end up as a weather or house question; the
        # Ask API speaks the text as it is or reads out the document (ADR-0215).
        # The same for "Erinnere mich um acht an die Lampe" (ADR-0218).
        ohne_haus = vorlesebitte(user_input.text) is not None or erinnerungsbitte(user_input.text)

        # "Schneide Kaffee aus der aktuellen Folge ...": cut a sound out of a podcast (ADR-0225).
        if not ohne_haus and schnittbitte(user_input.text):
            chat_log.async_add_assistant_content_without_tools(conversation.AssistantContent(
                agent_id=user_input.agent_id, content=await schneiden(self.hass, user_input.text)))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        # Music before the house: "Mach die Musik aus" starts like a house command (ADR-0223).
        antwort = None if ohne_haus else await musik_antwort(self.hass, user_input.text, user_input.device_id)
        if antwort is not None:
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        # Colour and warmth of the light, which the built-in German sentences know only in part
        # (ADR-0228). After the music, so that "Spiel Blaues Licht" stays a song.
        if not ohne_haus and not geraetesache(user_input.text):
            antwort = await licht_antwort(self.hass, user_input.text, user_input.device_id, user_input.context)
            if antwort is not None:
                chat_log.async_add_assistant_content_without_tools(
                    conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
                return conversation.async_get_result_from_chat_log(user_input, chat_log)

        if not ohne_haus and ist_wetterfrage(user_input.text):
            antwort = await wetter_antwort(self.hass)
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        # Timers, the shopping list, "Abbrechen": the built-in agent first, so a timer rings on
        # the voice device itself. A phone has no timers there -- then the answer is an error
        # and the Ask API takes over with a timer on the server (ADR-0218).
        satz = None if ohne_haus else geraetesache(user_input.text)
        if satz:
            ergebnis = await conversation.async_converse(
                self.hass, satz, None, user_input.context,
                language=user_input.language, agent_id=EINGEBAUTER_AGENT, device_id=user_input.device_id)
            if ergebnis.response.response_type != intent.IntentResponseType.ERROR:
                chat_log.async_add_assistant_content_without_tools(conversation.AssistantContent(
                    agent_id=user_input.agent_id, content=ergebnis.response.speech.get("plain", {}).get("speech", "")))
                return conversation.async_get_result_from_chat_log(user_input, chat_log)

        # House question? Then the built-in agent answers -- even with "not
        # found", instead of the knowledge base reading out old values from
        # documents (ADR-0114/0115).
        bereiche = [bereich.name.lower() for bereich in ar.async_get(self.hass).async_list_areas()]
        if not ohne_haus and ist_hausfrage(user_input.text, bereiche):
            ergebnis = await conversation.async_converse(
                self.hass, fuer_assist(user_input.text), None, user_input.context,
                language=user_input.language, agent_id=EINGEBAUTER_AGENT, device_id=user_input.device_id)
            antwort = ergebnis.response.speech.get("plain", {}).get("speech", "")
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=antwort))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)

        async for _content in chat_log.async_add_delta_content_stream(
            user_input.agent_id, self._stream_deltas(user_input.text, user_input.language, user_input.device_id)
        ):
            pass  # each delta is already applied to chat_log as it arrives

        return conversation.async_get_result_from_chat_log(user_input, chat_log)
