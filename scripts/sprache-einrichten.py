#!/usr/bin/env python3
"""Lokale Sprachsteuerung in Home Assistant einrichten (ADR-0115).

Richtet in Home Assistant ein, was die Sprachdienste aus
compose/smarthome/sprache.yml nutzbar macht -- komplett lokal, ohne Cloud:

  1. Integration "Wyoming" für die Spracherkennung (wyoming-whisper, Port 10300)
  2. Integration "Wyoming" für die Sprachausgabe   (wyoming-piper,   Port 10200)
  3. Integration "Mnemosyneum" (Gesprächsagent mit Weiche: Hausfragen an
     Home Assistant, Wissensfragen an die Wissensbasis)
  4. Assist-Pipeline "Mnemosyneum" (Whisper -> Agent -> Piper, Stimme
     de_DE-thorsten-medium) und setzt sie als Standard -- damit nutzen die
     Home-Assistant-App auf iPhone/Apple Watch und Sprach-Satelliten sie sofort.

Idempotent: Vorhandenes bleibt, nur Fehlendes wird angelegt; die Pipeline wird
auf den Sollstand gebracht.

Aufruf:
  python3 scripts/sprache-einrichten.py --token-datei <datei>
    Datei mit einem langlebigen Zugangs-Token von Home Assistant (Profil ->
    Sicherheit -> "Langlebige Zugangs-Token"); nur für root lesbar ablegen.
  Weitere Optionen: --ha-url (Standard http://127.0.0.1:8123), --probelauf

Voraussetzungen: Home Assistant läuft, die Sprachdienste laufen
(docker compose -p smarthome -f compose/smarthome/sprache.yml up -d),
Python-Paket "websockets" (im Installer enthalten).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import urllib.request
from pathlib import Path

import websockets

# --- Sollstand -------------------------------------------------------------------------------
# Port -> (Anzeigename, Stichwort im Titel der Integration). Home Assistant
# benennt die Einträge nach dem Dienst ("faster-whisper", "piper"); die
# REST-Schnittstelle liefert den Port nicht mit, daher der Abgleich am Titel.
WYOMING_DIENSTE = {10300: ("Spracherkennung (Whisper)", "whisper"),
                   10200: ("Sprachausgabe (Piper)", "piper")}
PIPELINE = {
    "name": "Mnemosyneum", "language": "de",
    "conversation_engine": "conversation.mnemosyneum", "conversation_language": "de",
    "stt_engine": "stt.faster_whisper", "stt_language": "de",
    "tts_engine": "tts.piper", "tts_language": "de_DE", "tts_voice": "de_DE-thorsten-medium",
    "wake_word_entity": None, "wake_word_id": None,
    # Bewusst aus: die Weiche im Agenten entscheidet selbst (weiche.py) -- der
    # eingebaute Agent würde sonst auch Wissensfragen "beantworten".
    "prefer_local_intents": False,
}


class HomeAssistant:
    """Kleine Hilfe für die REST- und Websocket-Schnittstelle von Home Assistant."""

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
        """Konfigurationsablauf einer Integration starten und mit den Eingaben abschließen."""
        if self.probelauf:
            print(f"  [probelauf] würde anlegen: {titel}")
            return
        ablauf = self.rest("POST", "/api/config/config_entries/flow", {"handler": domain})
        ergebnis = self.rest("POST", f"/api/config/config_entries/flow/{ablauf['flow_id']}", eingaben)
        if ergebnis.get("type") != "create_entry":
            raise SystemExit(f"  FEHLER {titel}: {ergebnis.get('reason') or ergebnis.get('errors')}")
        print(f"  ✓ angelegt: {titel}")


# --- Schritte --------------------------------------------------------------------------------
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
            while True:                       # Ereignisse anderer Abos überspringen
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
