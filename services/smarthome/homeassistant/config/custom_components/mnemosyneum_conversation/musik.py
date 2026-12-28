"""Plays and controls music through Music Assistant (ADR-0223).

Why a module of its own: Home Assistant's built-in agent only finds what is spelled exactly
as in the library and does not know which speaker belongs to the asking voice device.
Called by conversation.py, before weather and house: "Mach die Musik aus" starts like a
house command. The sentence is taken apart in musikbitte.py.

Sources are whatever Music Assistant knows: the own library (Navidrome) and, when set up
there, Spotify. The speaker is chosen in this order: the place named in the sentence, the
asking device, what is playing now, any voice device.
"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .musikbitte import musikbitte

_LOGGER = logging.getLogger(__name__)

MA = "music_assistant"
# Home Assistant integrations whose device is a television, for "auf dem Fernseher".
_FERNSEHER = {"webostv", "samsungtv", "androidtv", "androidtv_remote", "cast", "philips_js", "braviatv"}
_FERNSEHNAMEN = ("Fernseher", "TV")
# Named often, but not reachable for Music Assistant: an honest answer instead of a song search.
_OHNE_LAUTSPRECHER = ("Handy", "iPhone", "iPad", "Echo", "Alexa")
_STUFE = 0.1                    # "lauter" and "leiser": ten percent
# Below this similarity the search found something else, not a differently spelled name.
_MIN_AEHNLICH = 0.4
_TREFFERLISTEN = {"artist": "artists", "track": "tracks", "album": "albums", "playlist": "playlists",
                  "radio": "radio", "podcast": "podcasts", "audiobook": "audiobooks"}
# "Spiel Musik": the liked songs of a streaming service, else a mix of the own library.
_LIEBLINGE = ("liked songs", "lieblingssongs", "infinite mix (favorites)", "infinite mix (library)")


# --- Speakers -------------------------------------------------------------------------
def _lautsprecher(hass: HomeAssistant) -> list[dict]:
    """Every available Music Assistant player with the real device behind it. Music Assistant
    creates a device of its own without a room; the same name (or the entity it was made
    from) leads to the original with its room."""
    geraete, eintraege = dr.async_get(hass), er.async_get(hass)
    raeume = {b.id: b for b in ar.async_get(hass).async_list_areas()}
    aus = []
    for eintrag in eintraege.entities.values():
        zustand = hass.states.get(eintrag.entity_id)
        if eintrag.platform != MA or eintrag.domain != "media_player" or not zustand or zustand.state == "unavailable":
            continue
        eigen = geraete.async_get(eintrag.device_id)
        name = eigen.name if eigen else zustand.name
        vorlage = eintraege.async_get(eintrag.unique_id)
        echte = [g for g in geraete.devices if eigen is None or g.id != eigen.id
                 if g.name == name or (vorlage and g.id == vorlage.device_id)]
        plattformen = {e.platform for g in echte for e in er.async_entries_for_device(eintraege, g.id)}
        raum = next((raeume[g.area_id] for g in [eigen, *echte] if g and g.area_id in raeume), None)
        namen = {name, *(g.name_by_user for g in [eigen, *echte] if g and g.name_by_user)}
        if plattformen & _FERNSEHER:
            namen.update(_FERNSEHNAMEN)
        aus.append({"id": eintrag.entity_id, "zustand": zustand, "geraete": {g.id for g in echte}, "namen": namen,
                    "raum": raum, "sprachgeraet": any(e.domain == "assist_satellite" for g in echte
                                                      for e in er.async_entries_for_device(eintraege, g.id))})
    return aus


def _orte(hass: HomeAssistant, lautsprecher: list[dict]) -> list[str]:
    """Every place that may be named, also rooms without a speaker."""
    raeume = [n for b in ar.async_get(hass).async_list_areas() for n in (b.name, *b.aliases)]
    return [*raeume, *(n for s in lautsprecher for n in s["namen"]), *_FERNSEHNAMEN, *_OHNE_LAUTSPRECHER]


def _laeuft(s: dict) -> bool:
    return s["zustand"].state in ("playing", "buffering")


def _am_ort(s: dict, ort: str) -> bool:
    raum = [s["raum"].name, *s["raum"].aliases] if s["raum"] else []
    return ort.lower() in (n.lower() for n in (*raum, *s["namen"]))


def _waehlen(lautsprecher: list[dict], ort: str, device_id: str | None) -> dict | None:
    if ort:
        lautsprecher = [s for s in lautsprecher if _am_ort(s, ort)]
    # Best first: the asking device, one that is playing, a voice device, one in a room.
    return min(lautsprecher, default=None, key=lambda s: (device_id not in s["geraete"], not _laeuft(s),
                                                          not s["sprachgeraet"], s["raum"] is None, s["id"]))


# --- Finding the right piece -------------------------------------------------------------
def _glatt(text: str) -> str:
    """For comparing names: without case, punctuation, article and additions in brackets."""
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]| - (?:remaster|live|single).*$", "", text.lower())
    text = re.sub(r"[^\w\s]", "", text) or text
    return re.sub(r"^(?:die|der|das|den|the)\s+", "", re.sub(r"\s+", " ", text).strip())


def _aehnlich(a: str, b: str) -> float:
    a, b = _glatt(a), _glatt(b)
    # "den Ärzten" against "Die Ärzte": German endings must not count as a difference.
    return 1.0 if a == b or a.rstrip("ns") == b.rstrip("ns") else SequenceMatcher(None, a, b).ratio()


def _bester(antwort: dict, wunsch: dict) -> tuple[str, dict] | None:
    """(kind, item) that fits the wish best; the order of the kinds decides between equals."""
    arten = {"frei": ("artist", "track", "playlist", "album", "radio"), "album": ("album", "audiobook", "playlist"),
             "radio": ("radio", "playlist")}.get(wunsch["typ"], (wunsch["typ"],))
    # "Weihnachtsmusik", "Partyhits": a style, so a playlist and not a song of that name.
    if wunsch["typ"] == "frei" and re.search(r"(?:musik|lieder|songs|hits)$", wunsch["name"], re.I):
        arten = ("playlist", "album", "artist", "track")
        for art in arten:
            if antwort.get(_TREFFERLISTEN[art]):
                return art, antwort[_TREFFERLISTEN[art]][0]
    beste, punkte = None, 0.0
    for rang, art in enumerate(arten):
        for platz, stueck in enumerate(antwort.get(_TREFFERLISTEN[art]) or []):
            wert = _aehnlich(wunsch["name"], stueck["name"])
            if wunsch["von"]:
                wert = (wert + max((_aehnlich(wunsch["von"], k["name"]) for k in stueck.get("artists") or []), default=0)) / 2
            if wert >= _MIN_AEHNLICH and wert - 0.02 * rang - 0.01 * platz > punkte:
                beste, punkte = (art, stueck), wert - 0.02 * rang - 0.01 * platz
    return beste


async def _suchen(hass: HomeAssistant, wunsch: dict) -> tuple[str, dict] | None:
    quelle = next((e.entry_id for e in hass.config_entries.async_entries(MA)), None)
    if wunsch["typ"] == "beliebig":
        antwort = await hass.services.async_call(MA, "get_library", {
            "config_entry_id": quelle, "media_type": "playlist", "limit": 200}, blocking=True, return_response=True)
        listen = antwort.get("items") or []
        treffer = next((p for name in _LIEBLINGE for p in listen if p["name"].lower().startswith(name)), None)
        return ("playlist", treffer) if treffer else None
    suche = {"config_entry_id": quelle, "limit": 10, "name": f"{wunsch['von']} {wunsch['name']}".strip()}
    treffer = _bester(await hass.services.async_call(MA, "search", suche, blocking=True, return_response=True), wunsch)
    if treffer or wunsch["typ"] == "frei":
        return treffer
    # "Lieder von der Eiskönigin" names no artist: once more without the restriction.
    return await _suchen(hass, {"typ": "frei", "name": wunsch["name"], "von": ""})


def _ansage(art: str, stueck: dict) -> str:
    """What is said before it starts, so a misunderstanding is noticed at once."""
    name = re.sub(r"\s*[(\[].*?[)\]]", "", stueck["name"]).strip() or stueck["name"]
    kuenstler = next((k["name"] for k in stueck.get("artists") or []), "")
    return {"artist": f"Ich spiele Musik von {name}.", "playlist": f"Ich spiele die Playlist {name}.",
            "radio": f"Ich spiele {name}."}.get(art, f"Ich spiele {name}" + (f" von {kuenstler}." if kuenstler else "."))


# --- Doing it ------------------------------------------------------------------------------
async def _spielen(hass: HomeAssistant, bitte: dict, ziel: dict, device_id: str | None) -> str:
    treffer = await _suchen(hass, bitte)
    if not treffer:
        return (f"Zu {bitte['name']} habe ich keine Musik gefunden." if bitte["name"]
                else "Ich habe noch keine Musik gefunden. Sag mir, was ich spielen soll.")
    art, stueck = treffer
    await hass.services.async_call(MA, "play_media", {
        "entity_id": ziel["id"], "media_id": stueck["uri"], "media_type": art, "enqueue": "replace"}, blocking=True)
    satz = "Ich spiele Musik." if bitte["typ"] == "beliebig" else _ansage(art, stueck)
    # Not on the asking device and nobody said where: name the speaker, or people look for the sound.
    if bitte["ort"] or device_id in ziel["geraete"]:
        return satz
    wo = f"im Raum {ziel['raum'].name}" if ziel["raum"] else f"auf {ziel['zustand'].name}"
    return f"{satz[:-1]}, {wo}."


async def _steuern(hass: HomeAssistant, bitte: dict, ziel: dict, _device_id: str | None) -> str:
    """Stop, volume and so on. The answers are short: the effect is audible."""
    eigenschaften = ziel["zustand"].attributes
    if bitte["art"] == "titel":
        titel, von = eigenschaften.get("media_title"), eigenschaften.get("media_artist")
        return f"Das ist {titel}" + (f" von {von}." if von else ".") if titel else "Den Titel kenne ich nicht."
    dienst, daten, antwort = {
        "stopp": ("media_stop", {}, "Musik aus."), "pause": ("media_pause", {}, "Pause."),
        "weiter": ("media_play", {}, "Weiter geht es."), "naechstes": ("media_next_track", {}, "Nächstes Lied."),
        "voriges": ("media_previous_track", {}, "Noch einmal zurück."),
    }.get(bitte["art"], ("volume_set", {}, ""))
    if dienst == "volume_set":
        jetzt = eigenschaften.get("volume_level") or 0.0
        neu = bitte["wert"] / 100 if bitte["art"] == "lautstaerke" else jetzt + (_STUFE if bitte["art"] == "lauter" else -_STUFE)
        neu = min(max(round(neu, 2), 0.0), 1.0)
        daten, antwort = {"volume_level": neu}, f"Lautstärke {round(neu * 100)} Prozent."
    await hass.services.async_call("media_player", dienst, {"entity_id": ziel["id"], **daten}, blocking=True)
    return antwort


async def musik_antwort(hass: HomeAssistant, text: str, device_id: str | None) -> str | None:
    """Carry out a music request and return the spoken answer; None if the sentence is none
    (or Music Assistant is not installed), then the other rules decide."""
    if not hass.services.has_service(MA, "play_media"):
        return None
    lautsprecher = _lautsprecher(hass)
    bitte = musikbitte(text, _orte(hass, lautsprecher))
    if not bitte:
        return None
    if bitte["art"] == "spielen":
        ziel = _waehlen(lautsprecher, bitte["ort"], device_id)
        if not ziel:
            return (f"{bitte['ort']}: Dort habe ich keinen Lautsprecher für Musik." if bitte["ort"]
                    else "Gerade ist kein Lautsprecher für Musik erreichbar.")
    else:
        # Something paused still has its title; "weiter" needs exactly that one.
        spielt = [s for s in lautsprecher if _laeuft(s) or (bitte["art"] == "weiter" and s["zustand"].attributes.get("media_title"))]
        ziel = _waehlen(spielt, bitte.get("ort", ""), device_id)
        if not ziel:
            # "Lauter" and "weiter" may mean something else, the rest only makes sense for music:
            # the language model answered "Was läuft gerade?" with a list of server programs.
            offen = bitte["art"] in ("lauter", "leiser", "lautstaerke", "weiter") and not bitte["ausdruecklich"]
            return None if offen else "Es läuft gerade keine Musik."
    try:
        return await (_spielen if bitte["art"] == "spielen" else _steuern)(hass, bitte, ziel, device_id)
    except HomeAssistantError as fehler:
        _LOGGER.warning("Music Assistant: %s", fehler)
        return "Das hat Music Assistant gerade nicht geschafft."
