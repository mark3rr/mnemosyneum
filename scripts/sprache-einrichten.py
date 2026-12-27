#!/usr/bin/env python3
"""Set up local voice control in Home Assistant (ADR-0115).

Sets up in Home Assistant what makes the voice services from
compose/smarthome/sprache.yml usable -- completely local, without cloud:

  1. integration "Wyoming" for speech recognition (wyoming-whisper, port 10300)
  2. integration "Wyoming" for speech output       (wyoming-piper,   port 10200)
  3. integration "Mnemosyneum" (conversation agent with switch: house questions to
     Home Assistant, knowledge questions to the knowledge base)
  4. Assist pipeline "Mnemosyneum" (Whisper -> agent -> Piper, voice
     de_DE-thorsten-medium) and sets it as default -- so the
     Home Assistant app on iPhone/Apple Watch and voice satellites use it right away.

Idempotent: existing things stay, only missing ones are created; the pipeline is
brought to the target state.

Usage:
  python3 scripts/sprache-einrichten.py --token-datei <datei>
    file with a long-lived access token from Home Assistant (Profil ->
    Sicherheit -> "Langlebige Zugangs-Token"); store it readable by root only.
  More options: --ha-url (default http://127.0.0.1:8123), --probelauf

Requirements: Home Assistant is running, the voice services are running
(docker compose -p smarthome -f compose/smarthome/sprache.yml up -d),
Python package "websockets" (included in the installer).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import urllib.request
from pathlib import Path

import websockets

# --- Target state ----------------------------------------------------------------------------
# Port -> (display name, keyword in the integration's title). Home Assistant
# names the entries after the service ("faster-whisper", "piper"); the
# REST interface doesn't return the port, hence matching by title.
WYOMING_DIENSTE = {10300: ("Spracherkennung (Whisper)", "whisper"),
                   10200: ("Sprachausgabe (Piper)", "piper")}
PIPELINE = {
    "name": "Mnemosyneum", "language": "de",
    "conversation_engine": "conversation.mnemosyneum", "conversation_language": "de",
    "stt_engine": "stt.faster_whisper", "stt_language": "de",
    "tts_engine": "tts.piper", "tts_language": "de_DE", "tts_voice": "de_DE-thorsten-medium",
    "wake_word_entity": None, "wake_word_id": None,
    # Deliberately off: the switch in the agent decides itself (weiche.py) -- the
    # built-in agent would otherwise "answer" knowledge questions too.
    "prefer_local_intents": False,
}


def _antwortstimme() -> None:
    """Use the voice chosen on the page "Eigene Stimme" (config/mnemo/stimme.json,
    ADR-0212), otherwise the central one ("stimme" in config/mnemo/ki-modelle.json).

    "omnivoice-<name>" -> Home Assistant's OmniVoice entity. Its voices are
    listed under the language "de-DE" (not "de_DE" like Piper; HA returns no
    voices for "de_DE" there). Requires the omnivoice Compose profile and a
    Wyoming integration on port 10201 (wiki "Sprache über Home Assistant").
    """
    ordner = Path(__file__).resolve().parents[1] / "config" / "mnemo"

    def lesen(datei: str, feld: str) -> str:
        try:
            return str(json.loads((ordner / datei).read_text()).get(feld) or "")
        except (OSError, ValueError, AttributeError):
            return ""

    gewaehlt = lesen("stimme.json", "voice")
    stimme = f"omnivoice-{gewaehlt}" if gewaehlt else lesen("ki-modelle.json", "stimme")
    if stimme.startswith("omnivoice-"):
        PIPELINE.update(tts_engine="tts.omnivoice", tts_language="de-DE", tts_voice=stimme[len("omnivoice-"):])
        WYOMING_DIENSTE[10201] = ("Sprachausgabe (OmniVoice)", "omnivoice")


_antwortstimme()


class HomeAssistant:
    """Small helper for Home Assistant's REST and websocket interface."""

    def __init__(self, url: str, token: str, probelauf: bool):
        self.url, self.token, self.probelauf = url.rstrip("/"), token, probelauf

    def rest(self, methode: str, pfad: str, daten: dict | None = None):
        anfrage = urllib.request.Request(
            self.url + pfad, method=methode, data=json.dumps(daten).encode() if daten is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.load(antwort)

    def eintraege(self, domain: str) -> list[dict]:
        return [e for e in self.rest("GET", "/api/config/config_entries/entry") if e["domain"] == domain]

    def integration_anlegen(self, domain: str, eingaben: dict, titel: str) -> None:
        """Start an integration's config flow and finish it with the inputs."""
        if self.probelauf:
            print(f"  [probelauf] würde anlegen: {titel}")
            return
        ablauf = self.rest("POST", "/api/config/config_entries/flow", {"handler": domain})
        ergebnis = self.rest("POST", f"/api/config/config_entries/flow/{ablauf['flow_id']}", eingaben)
        if ergebnis.get("type") != "create_entry":
            raise SystemExit(f"  FEHLER {titel}: {ergebnis.get('reason') or ergebnis.get('errors')}")
        print(f"  ✓ angelegt: {titel}")


# --- Steps -----------------------------------------------------------------------------------
def integrationen(ha: HomeAssistant) -> None:
    vorhandene_titel = [e["title"].lower() for e in ha.eintraege("wyoming")]
    for port, (titel, stichwort) in WYOMING_DIENSTE.items():
        if any(stichwort in vorhanden for vorhanden in vorhandene_titel):
            print(f"  · vorhanden: {titel}")
        else:
            ha.integration_anlegen("wyoming", {"host": "127.0.0.1", "port": port}, titel)
    if ha.eintraege("mnemosyneum_conversation"):
        print("  · vorhanden: Agent Mnemosyneum")
    else:
        ha.integration_anlegen("mnemosyneum_conversation", {}, "Agent Mnemosyneum")


async def pipeline(ha: HomeAssistant) -> None:
    ws_url = ha.url.replace("http", "ws", 1) + "/api/websocket"
    async with websockets.connect(ws_url, max_size=2 ** 24) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": ha.token}))
        if json.loads(await ws.recv()).get("type") != "auth_ok":
            raise SystemExit("  FEHLER: Token wird von Home Assistant nicht angenommen")
        nummer = 0

        async def befehl(daten: dict) -> dict:
            nonlocal nummer
            nummer += 1
            await ws.send(json.dumps({"id": nummer, **daten}))
            while True:                       # skip events of other subscriptions
                antwort = json.loads(await ws.recv())
                if antwort.get("id") == nummer:
                    if not antwort.get("success"):
                        raise SystemExit(f"  FEHLER {daten['type']}: {antwort.get('error')}")
                    return antwort["result"]

        vorhandene = (await befehl({"type": "assist_pipeline/pipeline/list"}))["pipelines"]
        eigene = next((p for p in vorhandene if p["name"] == PIPELINE["name"]), None)
        if ha.probelauf:
            print(f"  [probelauf] würde Pipeline '{PIPELINE['name']}' {'aktualisieren' if eigene else 'anlegen'} und als Standard setzen")
            return
        if eigene:
            ergebnis = await befehl({"type": "assist_pipeline/pipeline/update", "pipeline_id": eigene["id"], **PIPELINE})
        else:
            ergebnis = await befehl({"type": "assist_pipeline/pipeline/create", **PIPELINE})
        await befehl({"type": "assist_pipeline/pipeline/set_preferred", "pipeline_id": ergebnis["id"]})
        print(f"  ✓ Pipeline '{PIPELINE['name']}' {'aktualisiert' if eigene else 'angelegt'} und als Standard gesetzt")


def main() -> int:
    ap = argparse.ArgumentParser(description="Lokale Sprachsteuerung in Home Assistant einrichten (ADR-0115)")
    ap.add_argument("--token-datei", required=True, type=Path, help="Datei mit langlebigem HA-Zugangs-Token")
    ap.add_argument("--ha-url", default="http://127.0.0.1:8123")
    ap.add_argument("--probelauf", action="store_true", help="nur anzeigen, nichts ändern")
    a = ap.parse_args()
    ha = HomeAssistant(a.ha_url, a.token_datei.read_text().strip(), a.probelauf)
    print("Lokale Sprachsteuerung (ADR-0115):")
    integrationen(ha)
    asyncio.run(pipeline(ha))
    print("Fertig. Test: Home-Assistant-App -> Assist -> „Wie warm ist es im Wohnzimmer?“")
    return 0


if __name__ == "__main__":
    sys.exit(main())
