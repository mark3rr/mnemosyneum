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

import asyncio
import logging
import random
import re
from collections import Counter
from difflib import SequenceMatcher

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .musikbitte import musikbitte
from .ton import ton_finden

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
# From here on a hit in the own library is certainly what was meant.
_SICHER = 0.95
# From here on a hit needs no further search in playlists.
_GUT = 0.8
# What to search for, in steps. Playlists come alone and as late as possible: Music Assistant
# always asks Spotify for them with its shared, slowed-down key (4 s instead of 0.3 s).
_SUCHSTUFEN = {"frei": (("artist", "track", "album"), ("playlist",)), "stil": (("playlist",), ("album", "artist", "track")),
               "album": (("album", "audiobook"),), "radio": (("radio",), ("playlist",))}
_TREFFERLISTEN = {"artist": "artists", "track": "tracks", "album": "albums", "playlist": "playlists",
                  "radio": "radio", "podcast": "podcasts", "audiobook": "audiobooks"}
# Fewer songs than this by an artist in the own library: fill up from the streaming service.
_MIN_LIEDER = 5
# Seconds. Spotify's shared search key is often overloaded and Music Assistant then retries for
# minutes (65 s of silence, 2026-12-28): better say so than let somebody wait in the room.
_SUCHE_MAX = 12
# Music Assistant waits 8 s for a slow source and then answers without it, unmarked.
_SUCHE_LAHM = 7
# "Musik aus" waits in Music Assistant while a playlist is loading; the answer need not.
_STEUERN_MAX = 3
_START_MAX = 8
# "Spiel Musik": this many liked songs of the streaming service, else a mix of the own library.
_LIEBLINGSLIEDER = 50
_LIEBLINGE = ("infinite mix (favorites)", "infinite mix (library)")


# How often music was called off per speaker, so a slow start notices that nobody wants it any more.
_abgesagt: Counter[str] = Counter()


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
        aus.append({"id": eintrag.entity_id, "vorlage": vorlage.entity_id if vorlage else None, "zustand": zustand, "geraete": {g.id for g in echte}, "namen": namen,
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


def _ist_stil(wunsch: dict) -> bool:
    """"Weihnachtsmusik", "Partyhits": a style, so a playlist and not a song of that name."""
    return wunsch["typ"] == "frei" and bool(re.search(r"(?:musik|lieder|songs|hits)$", wunsch["name"], re.I))


def _eher_lied(antwort: dict, name: str) -> bool:
    """Is a bare name rather a song than an artist? There are "artists" called like a hit ("99
    Luftballons" played a piano version). The songs found decide: more with this title than
    by this artist."""
    lieder = antwort.get("tracks") or []
    titel = sum(_glatt(lied["name"]) == _glatt(name) for lied in lieder)
    return titel > sum(_glatt(k["name"]) == _glatt(name) for lied in lieder for k in lied.get("artists") or [])


def _titel_aehnlich(gesucht: str, titel: str) -> float:
    """Like _aehnlich, but the beginning of a title counts as well: "Atemlos" is enough for
    "Atemlos durch die Nacht"."""
    wert = _aehnlich(gesucht, titel)
    return max(wert, 0.9) if _glatt(titel).startswith(_glatt(gesucht) + " ") else wert


def _bester(antwort: dict, wunsch: dict, mindestens: float = _MIN_AEHNLICH) -> tuple[str, dict] | None:
    """(kind, item) that fits the wish best; the order of the kinds decides between equals."""
    arten = {"frei": ("artist", "track", "playlist", "album", "radio"), "album": ("album", "audiobook", "playlist"),
             "radio": ("radio", "playlist")}.get(wunsch["typ"], (wunsch["typ"],))
    if _ist_stil(wunsch):
        arten = ("playlist", "album", "artist", "track")
        for art in arten:
            if antwort.get(_TREFFERLISTEN[art]):
                return art, antwort[_TREFFERLISTEN[art]][0]
    if wunsch["typ"] == "frei":
        if _eher_lied(antwort, wunsch["name"]):
            arten = ("track", *(art for art in arten if art not in ("track", "artist")))
        elif genau := next((k for k in antwort.get("artists") or [] if _aehnlich(wunsch["name"], k["name"]) >= _SICHER), None):
            return "artist", genau
    # Many people sing "Thriller". The one who turns up most often among the hits is the known one.
    haeufig = Counter(_glatt(k["name"]) for lied in antwort.get("tracks") or [] for k in lied.get("artists") or [])
    beste, punkte = None, 0.0
    for rang, art in enumerate(arten):
        for platz, stueck in enumerate(antwort.get(_TREFFERLISTEN[art]) or []):
            wert = (_titel_aehnlich if art == "track" else _aehnlich)(wunsch["name"], stueck["name"])
            if wunsch["von"]:
                wert = (wert + max((_aehnlich(wunsch["von"], k["name"]) for k in stueck.get("artists") or []), default=0)) / 2
            rechnung = wert - 0.02 * rang - 0.01 * platz
            if art == "track" and not wunsch["von"]:
                rechnung += 0.1 * min(max((haeufig[_glatt(k["name"])] for k in stueck.get("artists") or []), default=1) - 1, 3)
            if wert >= mindestens and rechnung > punkte:
                beste, punkte = (art, stueck), rechnung
    return beste


async def _lieblingslieder(hass: HomeAssistant) -> list[str]:
    """Some liked songs of the streaming service, as Music Assistant keeps them in its library.
    Playing the service's own playlist fetches it page by page and took over a minute."""
    eintrag = next(iter(hass.config_entries.async_loaded_entries(MA)), None)
    if not eintrag:
        return []
    sende = eintrag.runtime_data.mass.send_command
    for quelle in await sende("providers"):
        if quelle.get("type") == "music" and quelle.get("is_streaming_provider"):
            lieder = await sende("music/tracks/library_items", provider=quelle["instance_id"],
                                 limit=_LIEBLINGSLIEDER, order_by="random")
            if lieder:
                return [lied["uri"] for lied in lieder]
    return []


async def _suchen(hass: HomeAssistant, wunsch: dict) -> tuple[str, dict] | None:
    quelle = next((e.entry_id for e in hass.config_entries.async_entries(MA)), None)
    if wunsch["typ"] == "beliebig":
        if lieder := await _lieblingslieder(hass):
            return "track", {"name": "", "uri": lieder}
        antwort = await hass.services.async_call(MA, "get_library", {
            "config_entry_id": quelle, "media_type": "playlist", "limit": 200}, blocking=True, return_response=True)
        listen = antwort.get("items") or []
        treffer = next((p for name in _LIEBLINGE for p in listen if p["name"].lower().startswith(name)), None)
        return ("playlist", treffer) if treffer else None
    suche = {"config_entry_id": quelle, "limit": 10, "name": f"{wunsch['von']} {wunsch['name']}".strip()}

    async def frage(**mehr) -> dict:
        return await hass.services.async_call(MA, "search", {**suche, **mehr}, blocking=True, return_response=True)

    # The own library first: it answers at once. A song without its artist is not certain
    # enough, there "99 Luftballons" was a cover version.
    if not _ist_stil(wunsch):
        # By title alone: the library finds nothing for "Samy Deluxe Weck mich auf".
        eigene = _bester(await frage(library_only=True, name=wunsch["name"], limit=50), wunsch, _SICHER)
        if eigene and (eigene[0] != "track" or wunsch["von"]):
            return eigene
    beginn = hass.loop.time()
    stufen = _SUCHSTUFEN.get("stil" if _ist_stil(wunsch) else wunsch["typ"], ((wunsch["typ"],),))
    antwort: dict = {}
    for arten in stufen:
        antwort |= {liste: treffer for liste, treffer in (await frage(media_type=list(arten))).items() if treffer}
        treffer = _bester(antwort, wunsch, _MIN_AEHNLICH if arten is stufen[-1] else _GUT)
        if treffer:
            return treffer
    if hass.loop.time() - beginn > _SUCHE_LAHM:
        raise TimeoutError               # a source is missing in the answer: "not found" would be wrong
    if wunsch["typ"] == "frei":
        return None
    # "Lieder von der Eiskönigin" names no artist: once more without the restriction.
    return await _suchen(hass, {"typ": "frei", "name": wunsch["name"], "von": ""})


def _ansage(art: str, stueck: dict) -> str:
    """What is said before it starts, so a misunderstanding is noticed at once."""
    name = re.sub(r"\s*[(\[].*?[)\]]", "", stueck["name"]).strip() or stueck["name"]
    kuenstler = next((k["name"] for k in stueck.get("artists") or []), "")
    return {"artist": f"Ich spiele Musik von {name}.", "playlist": f"Ich spiele die Playlist {name}.",
            "radio": f"Ich spiele {name}."}.get(art, f"Ich spiele {name}" + (f" von {kuenstler}." if kuenstler else "."))


async def _kuenstlerlieder(hass: HomeAssistant, kuenstler: str) -> list[str]:
    """Songs by the artist: the own library first, filled up from the streaming service.

    Not simply the artist itself: Music Assistant then played a single song when the library had
    only one (Queen), or asked Spotify with its slowed-down key and blocked the speaker for a
    minute, even for "Musik aus" (Samy Deluxe, both 2026-12-28)."""
    quelle = next((e.entry_id for e in hass.config_entries.async_entries(MA)), None)

    # 25: Spotify hands out ten hits per request, fifty took 1.5 s and up to 8 s when busy.
    async def lieder(**mehr) -> dict[str, str]:
        antwort = await hass.services.async_call(MA, "search", {
            "config_entry_id": quelle, "name": kuenstler, "media_type": ["track"], "limit": 25, **mehr},
            blocking=True, return_response=True)
        passend = [lied for lied in antwort.get("tracks") or []
                   if any(_glatt(k["name"]) == _glatt(kuenstler) for k in lied.get("artists") or [])]
        random.shuffle(passend)
        return {_glatt(lied["name"]): lied["uri"] for lied in passend}

    eigene = await lieder(library_only=True, limit=200)
    if len(eigene) >= _MIN_LIEDER:
        return list(eigene.values())
    return list(((eigene | await lieder()) | eigene).values())    # a song that is in both: the own one


# --- Doing it ------------------------------------------------------------------------------
async def _spaeter_start(hass: HomeAssistant, start: asyncio.Task, ziel: dict) -> None:
    """Wait for a slow start and stop it again if it was called off meanwhile: a song
    began at full volume a minute after "Mach die Musik aus" (2026-12-28)."""
    vorher = _abgesagt[ziel["id"]]
    await start
    if _abgesagt[ziel["id"]] != vorher:
        await hass.services.async_call("media_player", "media_stop", {"entity_id": ziel["id"]}, blocking=True)


async def _still(aufgabe) -> None:
    """Run an extra whose failure must not disturb the music that is already playing."""
    try:
        await aufgabe
    except HomeAssistantError as fehler:
        _LOGGER.warning("Music Assistant: %s", fehler)


async def _spielen(hass: HomeAssistant, bitte: dict, ziel: dict, device_id: str | None) -> str:
    # A sound of the own library first: "den Ruf eines Raben" is no song (ADR-0225).
    if bitte.get("ton") and (klang := await ton_finden(hass, bitte["ton"])):
        await hass.services.async_call(MA, "play_announcement", {
            "entity_id": ziel["id"], "url": klang["adresse"], "use_pre_announce": False}, blocking=False)
        return ""                          # the sound is the answer
    lieder: list[str] = []
    try:
        async with asyncio.timeout(_SUCHE_MAX):
            treffer = await _suchen(hass, bitte)
            if treffer and treffer[0] == "artist":
                lieder = await _kuenstlerlieder(hass, treffer[1]["name"])
    except TimeoutError:
        return "Die Musiksuche ist gerade zu langsam. Versuch es gleich noch einmal."
    if not treffer:
        return (f"Zu {bitte['name']} habe ich keine Musik gefunden." if bitte["name"]
                else "Ich habe noch keine Musik gefunden. Sag mir, was ich spielen soll.")
    art, stueck = treffer
    start = hass.async_create_task(hass.services.async_call(MA, "play_media", {
        "entity_id": ziel["id"], "media_id": lieder or stueck["uri"], "media_type": "track" if lieder else art,
        "enqueue": "replace"}, blocking=True))
    fertig, _ = await asyncio.wait({start}, timeout=_START_MAX)
    if not fertig:                         # a long playlist keeps loading; it starts when it is ready
        hass.async_create_task(_still(_spaeter_start(hass, start, ziel)))
        return (_ansage(art, stueck)[:-1] if stueck["name"] else "Ich spiele Musik") + ", das dauert noch einen Moment."
    start.result()                         # raises when Music Assistant could not play it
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
    auftrag = hass.async_create_task(hass.services.async_call(
        "media_player", dienst, {"entity_id": ziel["id"], **daten}, blocking=True))
    fertig, _ = await asyncio.wait({auftrag}, timeout=_STEUERN_MAX)
    if fertig:
        auftrag.result()                   # raises when it failed
    else:
        hass.async_create_task(_still(auftrag))
        if bitte["art"] == "stopp" and ziel["vorlage"]:      # silence now, past the busy Music Assistant
            await hass.services.async_call("media_player", "media_stop", {"entity_id": ziel["vorlage"]}, blocking=True)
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
        if bitte["art"] in ("stopp", "pause"):
            # Also while nothing plays yet: then it is meant for a start that is still on its way.
            _abgesagt.update(s["id"] for s in ([ziel] if ziel else lautsprecher))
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
