"""Carries out wishes for colour, warmth and brightness of the light (ADR-0228); lichtbitte.py reads them.

Which lamps: the ones named, else those in the room named, else those in the room of the voice
device that was asked. Without any of that it asks for the room and remembers the wish for a moment.
In a room where something is lit only that changes, otherwise its lamps are switched on.
The answer says honestly what a lamp cannot do and which one does not answer.
"""
from __future__ import annotations

import time

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .lichtbitte import lichtbitte, raum_im_satz

MERKEN_S = 30                      # how long a question for the room waits for its answer
SCHRITT_K = 700                    # "wärmer": clearly visible, but no jump
SCHRITT_PROZENT, DUNKELSTE = 25, 5 # "heller", "dunkler"; "dunkler" never switches the light off
_FARBIG = {"hs", "xy", "rgb", "rgbw", "rgbww"}
# Govee lamps can have power and Wi-Fi and still refuse Home Assistant: each one needs "LAN Control" in its own app.
_GOVEE = "govee_light_local"
_offen: dict[str, tuple[float, dict]] = {}


def _lampen(hass: HomeAssistant) -> list[dict]:
    """Every real lamp: no groups (their members are there already), no rings of voice devices."""
    eintraege, geraete, raeume = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    satelliten = {e.device_id for e in eintraege.entities.values() if e.domain == "assist_satellite"}
    alle = []
    for zustand in hass.states.async_all("light"):
        e = eintraege.async_get(zustand.entity_id)
        if (e and e.device_id in satelliten) or zustand.attributes.get("entity_id") or zustand.attributes.get("is_hue_group"):
            continue
        geraet = geraete.async_get(e.device_id) if e and e.device_id else None
        raum = raeume.async_get_area((e and e.area_id) or (geraet and geraet.area_id) or "")
        alle.append({"id": zustand.entity_id, "name": zustand.name, "raum": raum.name if raum else "", "an": zustand.state == STATE_ON,
                     "da": zustand.state != STATE_UNAVAILABLE, "govee": bool(e) and e.platform == _GOVEE, "kann": set(zustand.attributes.get("supported_color_modes") or []),
                     "min": zustand.attributes.get("min_color_temp_kelvin") or 2200, "max": zustand.attributes.get("max_color_temp_kelvin") or 6500,
                     "kelvin": zustand.attributes.get("color_temp_kelvin"), "hell": round((zustand.attributes.get("brightness") or 0) / 2.55)})
    return alle


def _raum_des_geraets(hass: HomeAssistant, device_id: str | None) -> str:
    geraet = dr.async_get(hass).async_get(device_id) if device_id else None
    raum = ar.async_get(hass).async_get_area(geraet.area_id) if geraet and geraet.area_id else None
    return raum.name if raum else ""


def _und(namen: list[str]) -> str:
    return " und ".join([", ".join(namen[:-1]), namen[-1]] if len(namen) > 1 else namen)


def auftrag(wunsch: dict, lampen: list[dict], raum: str) -> tuple[list[tuple[str, dict]], str]:
    """(calls of light.turn_on, answer). Without Home Assistant, so it can be tested."""
    if wunsch["lampe"]:
        gemeint = [x for x in lampen if x["name"].lower().startswith(wunsch["lampe"].lower())]
        wo = wunsch["lampe"]
    elif wunsch["alle"] and not wunsch["raum"]:
        gemeint, wo = lampen, "überall"
    else:
        gemeint, wo = [x for x in lampen if x["raum"] == raum], raum
    if not gemeint:
        return [], f"Ich kenne keine Lampe für {raum or wunsch['lampe']}."
    da = [x for x in gemeint if x["da"]]
    if not da:
        namen = _und([x["name"] for x in gemeint])
        grund = "Entweder ist der Strom aus, oder in der Govee-App fehlt die LAN-Steuerung." if any(x["govee"] for x in gemeint) else "Ist der Strom an?"
        return [], f"{namen} {'antwortet' if len(gemeint) == 1 else 'antworten'} gerade nicht. {grund}"
    # Any colour lamp can show a white; a white lamp cannot show a colour. Every lamp that can do either can be dimmed.
    nur_hell = not any(k in wunsch for k in ("farbe", "kelvin", "waermer"))
    noetig = _FARBIG if "farbe" in wunsch else _FARBIG | {"color_temp"} | ({"brightness", "white"} if nur_hell else set())
    koennen = [x for x in da if x["kann"] & noetig]
    if not koennen:
        grund = "nur an und aus" if nur_hell else "nur Weißtöne" if "farbe" in wunsch and any("color_temp" in x["kann"] for x in da) else "nur heller und dunkler"
        return [], f"{_und([x['name'] for x in da])} {'kann' if len(da) == 1 else 'können'} {grund}."
    ziele = [x for x in koennen if x["an"]] or koennen
    if wunsch.get("heller") == -1 and not any(x["an"] for x in ziele):
        return [], f"{wo[:1].upper() + wo[1:]}: Da ist gerade kein Licht an."
    aufrufe = []
    for x in ziele:
        prozent = wunsch["prozent"]
        if "heller" in wunsch:
            prozent = max(DUNKELSTE, min(100, x["hell"] + wunsch["heller"] * SCHRITT_PROZENT)) if x["an"] else 50
        daten = {"brightness_pct": prozent} if prozent is not None else {}      # 0 switches off
        if nur_hell:
            pass
        elif "farbe" in wunsch:
            daten["rgb_color"] = list(wunsch["farbe"])
        else:
            kelvin = wunsch.get("kelvin") or (x["kelvin"] or 3500) - wunsch["waermer"] * SCHRITT_K
            daten["color_temp_kelvin"] = max(x["min"], min(x["max"], kelvin))
        aufrufe.append((x["id"], daten))
    prozent = f", {wunsch['prozent']} Prozent" if wunsch["prozent"] and not nur_hell else f", jetzt {aufrufe[0][1]['brightness_pct']} Prozent" if "heller" in wunsch else ""
    antwort = f"Okay, {wo}: {wunsch['wort']}{prozent}."
    fort = [x["name"] for x in gemeint if not x["da"]]
    if fort:
        antwort += f" {_und(fort)} {'antwortet' if len(fort) == 1 else 'antworten'} gerade nicht."
    return aufrufe, antwort


async def licht_antwort(hass: HomeAssistant, text: str, device_id: str | None, context: Context) -> str | None:
    """The answer if the sentence is about the colour of light, else None."""
    lampen = _lampen(hass)
    # Other names of a room ("Bad") are kept in Home Assistant at the area.
    namen = {n: r.name for r in ar.async_get(hass).async_list_areas() for n in (r.name, *r.aliases)}
    raeume = list(namen)
    wunsch, wer = lichtbitte(text, raeume, [x["name"] for x in lampen]), device_id or ""
    seit, offen = _offen.pop(wer, (0, None))
    if wunsch is None:
        # "Im Schlafzimmer." after "In welchem Raum?"
        raum = raum_im_satz(text, raeume) if offen and time.monotonic() - seit < MERKEN_S and len(text.split()) <= 4 else ""
        if not raum:
            return None
        wunsch = {**offen, "raum": raum}
    wunsch["raum"] = namen.get(wunsch["raum"], wunsch["raum"])
    raum = wunsch["raum"] or _raum_des_geraets(hass, device_id)
    if not raum and not wunsch["lampe"] and not wunsch["alle"]:
        # One lit room is meant without saying it.
        hell = {x["raum"] for x in lampen if x["an"] and x["raum"] and x["kann"] & (_FARBIG | {"color_temp", "brightness"})}
        if len(hell) != 1:
            _offen[wer] = (time.monotonic(), wunsch)
            return "In welchem Raum?"
        raum = hell.pop()
    aufrufe, antwort = auftrag(wunsch, lampen, raum)
    for lampe, daten in aufrufe:
        await hass.services.async_call("light", "turn_on", {"entity_id": lampe, **daten}, blocking=False, context=context)
    return antwort
