#!/usr/bin/env python3
"""Music Assistant mit Navidrome und Home Assistant verbinden (ADR-0116).

Richtet den Dienst aus compose/smarthome/musik.yml ein -- lokal, ohne Cloud:

  1. Ersteinrichtung von Music Assistant: Administrator mit Zufallspasswort,
     Zugang in config/mnemo/zugaenge/music-assistant.json (0600, nie in
     Git/Paket). Solange sie fehlt, könnte jedes Gerät im Heimnetz den
     Administrator anlegen -- deshalb gleich nach dem ersten Start ausführen.
  2. Zusatzdienste abschalten, die Künstler-/Albumnamen an fremde Server
     schicken (Apple, TheAudioDB, fanart.tv, Last.fm, Wikipedia); die freien
     Open-Data-Dienste (MusicBrainz, Cover Art Archive, LRCLIB) bleiben.
  3. Navidrome als Musikquelle (Subsonic-Schnittstelle) mit einem eigenen,
     nicht-administrativen Navidrome-Benutzer.
  4. Integration "Music Assistant" in Home Assistant (Lautsprecher werden
     dort Media Player).

Idempotent: Vorhandenes bleibt, nur Fehlendes wird angelegt.

Aufruf:
  python3 scripts/musik-einrichten.py                          # Schritte 1-2
  python3 scripts/musik-einrichten.py --navidrome-benutzer music-assistant \\
          --navidrome-passwort-datei <datei>                   # + Schritt 3
  python3 scripts/musik-einrichten.py --ha-token-datei <datei> # + Schritt 4
  Weitere Optionen: --ma-url, --navidrome-url, --ha-url, --probelauf

Voraussetzungen: Music Assistant läuft
(docker compose -p smarthome -f compose/smarthome/musik.yml up -d),
Python-Paket "websockets" (im Installer enthalten). Für Schritt 3 den
Navidrome-Benutzer vorher in Navidrome anlegen (Benutzer -> +, kein Admin).
Für Schritt 4 ein langlebiger Home-Assistant-Token (Profil -> Sicherheit).

Fallstrick (getestet 15.11.2026): Home Assistant meldet sich mit einem
langlebigen Music-Assistant-Token an, und der läuft nach EINEM Jahr ab.
Danach zeigt Home Assistant "Neu authentifizieren" -- dann dieses Skript
mit --ha-token-datei erneut ausführen oder die Meldung in HA bestätigen.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import string
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import websockets

REPO = Path(__file__).resolve().parent.parent
ZUGANG = REPO / "config" / "mnemo" / "zugaenge" / "music-assistant.json"

# Zusatzdienste, die Metadaten bei Dritten abfragen (Ziel: weg von Cloud-Diensten).
# smart_fades lädt zudem ein KI-Modell aus dem Netz und scheiterte beim ersten Start.
CLOUD_DIENSTE = ("itunes_artwork", "theaudiodb", "fanarttv", "lastfm_recommendations", "wikipedia", "smart_fades")


# --- HTTP-Helfer -----------------------------------------------------------------------------
def http_json(methode: str, url: str, daten: dict | None = None, token: str | None = None) -> dict:
    kopf = {"Content-Type": "application/json"}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    anfrage = urllib.request.Request(url, method=methode, headers=kopf,
                                     data=json.dumps(daten).encode() if daten is not None else None)
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.load(antwort)
    except urllib.error.HTTPError as fehler:      # MA meldet Fehler als JSON mit Statuscode
        try:
            return json.load(fehler)
        except ValueError:
            raise SystemExit(f"  FEHLER {methode} {url}: HTTP {fehler.code}") from None


def _anzeige(pfad: Path) -> str:
    """Pfad relativ zum Repo zeigen, wenn er darin liegt."""
    return str(pfad.relative_to(REPO)) if pfad.is_relative_to(REPO) else str(pfad)


def zugang_speichern(pfad: Path, daten: dict) -> None:
    """Nur für root lesbar anlegen -- auch nicht kurz mit offenen Rechten."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=1)


def warten_bis_bereit(ma_url: str, sekunden: int = 120) -> None:
    """Direkt nach "docker compose up" braucht Music Assistant ~30 s bis zur
    ersten Antwort (Installer ruft dieses Skript unmittelbar danach auf)."""
    for _ in range(sekunden // 5):
        try:
            if http_json("GET", f"{ma_url}/info").get("status") == "running":
                return
        except (OSError, SystemExit):
            pass
        time.sleep(5)
    raise SystemExit(f"  FEHLER: Music Assistant antwortet nicht unter {ma_url}")


# --- Schritt 1: Ersteinrichtung und Anmeldung ------------------------------------------------
def anmelden(ma_url: str, zugang_pfad: Path, probelauf: bool) -> str | None:
    """Liefert ein frisches Sitzungs-Token; legt beim ersten Mal den Administrator an.
    Bewusst jedes Mal neu anmelden statt ein Token zu speichern: Sitzungs-Tokens
    verfallen nach 30 Tagen ohne Nutzung."""
    warten_bis_bereit(ma_url)
    zugang = json.loads(zugang_pfad.read_text()) if zugang_pfad.exists() else None
    if zugang is None:
        if probelauf:
            print("  [probelauf] würde den Administrator anlegen")
            return None
        passwort = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))
        antwort = http_json("POST", f"{ma_url}/setup",
                            {"username": "admin", "password": passwort, "device_name": "musik-einrichten"})
        if not antwort.get("success"):
            raise SystemExit(f"  FEHLER Ersteinrichtung: {antwort.get('error')} -- "
                             "wurde sie schon in der Weboberfläche erledigt? Dann Zugang von Hand in "
                             f"{_anzeige(zugang_pfad)} eintragen (benutzer, passwort).")
        zugang = {"_hinweis": "Music Assistant (ADR-0116), Administrator. Nicht in Git/Paket.",
                  "url": ma_url, "benutzer": "admin", "passwort": passwort}
        zugang_speichern(zugang_pfad, zugang)
        print(f"  ✓ Administrator 'admin' angelegt, Zugang in {_anzeige(zugang_pfad)}")
    else:
        print(f"  · vorhanden: Administrator '{zugang['benutzer']}'")
    antwort = http_json("POST", f"{ma_url}/auth/login", {
        "provider_id": "builtin", "credentials": {"username": zugang["benutzer"], "password": zugang["passwort"]},
        "device_name": "musik-einrichten"})
    if not antwort.get("success"):
        raise SystemExit(f"  FEHLER Anmeldung: {antwort.get('error')}")
    return antwort["token"]


# --- Websocket-Sitzung ------------------------------------------------------------------------
class MusicAssistant:
    """Befehle an die Websocket-API (dieselbe, die die Weboberfläche nutzt)."""

    def __init__(self, ws):
        self.ws, self.nummer = ws, 0

    async def __call__(self, befehl: str, **argumente):
        self.nummer += 1
        nummer = str(self.nummer)
        await self.ws.send(json.dumps({"command": befehl, "message_id": nummer, "args": argumente}))
        while True:                                  # Ereignisse anderer Abos überspringen
            antwort = json.loads(await self.ws.recv())
            if antwort.get("message_id") == nummer and not antwort.get("partial"):
                if "error_code" in antwort:
                    raise SystemExit(f"  FEHLER {befehl}: {antwort.get('details')}")
                return antwort.get("result")


async def schritte(a, token: str) -> None:
    ws_url = a.ma_url.replace("http", "ws", 1) + "/ws"
    async with websockets.connect(ws_url, max_size=2 ** 24) as ws:
        await ws.recv()                                              # Server-Info
        ma = MusicAssistant(ws)
        await ma("auth", token=token)
        if not http_json("GET", f"{a.ma_url}/info").get("onboard_done"):
            await ma("config/onboard_complete")
            print("  ✓ Ersteinrichtung abgeschlossen")
        await cloud_dienste_aus(ma, a.probelauf)
        if a.navidrome_benutzer:
            await navidrome_anbinden(ma, a)


# --- Schritt 2: Cloud-Zusatzdienste abschalten ----------------------------------------------
async def cloud_dienste_aus(ma: MusicAssistant, probelauf: bool) -> None:
    for anbieter in await ma("config/providers"):
        if anbieter["domain"] in CLOUD_DIENSTE and anbieter["enabled"]:
            if probelauf:
                print(f"  [probelauf] würde abschalten: {anbieter['domain']}")
                continue
            await ma("config/providers/save", provider_domain=anbieter["domain"],
                     instance_id=anbieter["instance_id"], values={"enabled": False})
            print(f"  ✓ abgeschaltet (fragt Dritte): {anbieter['domain']}")


# --- Schritt 3: Navidrome als Musikquelle ----------------------------------------------------
async def navidrome_anbinden(ma: MusicAssistant, a) -> None:
    if any(p["domain"] == "opensubsonic" for p in await ma("config/providers")):
        print("  · vorhanden: Musikquelle Navidrome (Subsonic)")
        return
    if a.probelauf:
        print("  [probelauf] würde Navidrome als Musikquelle anlegen")
        return
    passwort = Path(a.navidrome_passwort_datei).read_text().strip()
    adresse, _, port = a.navidrome_url.rpartition(":")
    schritt = await ma("config/providers/setup", provider_domain="opensubsonic")
    # Felder siehe providers/opensubsonic/setup_flow.py im Image: Adresse und
    # Port getrennt; Token-Anmeldung (Salt) statt Klartext ("legacy" aus)
    schritt = await ma("config/flows/submit", flow_id=schritt["flow_id"], values={
        "baseURL": adresse, "port": int(port), "username": a.navidrome_benutzer,
        "password": passwort, "enable_legacy_auth": False})
    if schritt.get("errors"):
        raise SystemExit(f"  FEHLER Navidrome: {schritt['errors']} -- Benutzer/Passwort in Navidrome prüfen")
    # Navidrome kennt keine Podcasts: die Abfrage endet mit "501 Not Implemented"
    # bei jedem Einlesen (gesehen 15.11.2026) -- daher gleich abschalten
    quelle = next(p for p in await ma("config/providers") if p["domain"] == "opensubsonic")
    await ma("config/providers/save", provider_domain="opensubsonic", instance_id=quelle["instance_id"],
             values={"enable_podcasts": False})
    print(f"  ✓ Musikquelle Navidrome angelegt (Benutzer '{a.navidrome_benutzer}'), Bibliothek wird eingelesen")


# --- Schritt 4: Integration in Home Assistant -------------------------------------------------
def home_assistant_verbinden(a, ma_token: str) -> None:
    ha_token = Path(a.ha_token_datei).read_text().strip()
    eintraege = http_json("GET", f"{a.ha_url}/api/config/config_entries/entry", token=ha_token)
    if any(e["domain"] == "music_assistant" for e in eintraege):
        print("  · vorhanden: Integration Music Assistant in Home Assistant")
        return
    if a.probelauf:
        print("  [probelauf] würde die Integration in Home Assistant anlegen")
        return
    basis = f"{a.ha_url}/api/config/config_entries/flow"
    ablauf = http_json("POST", basis, {"handler": "music_assistant"}, ha_token)
    fid = ablauf["flow_id"]
    http_json("POST", f"{basis}/{fid}", {"url": a.ma_url}, ha_token)
    # Der Anmeldeschritt ist ein Browser-Ablauf (Weiterleitung zur MA-Anmeldung,
    # zurück kommt ein Sitzungs-Token als "code"). Hier wird dieser Rückweg
    # direkt mit unserem Sitzungs-Token bedient; HA tauscht es selbst gegen ein
    # langlebiges Token. Abschluss erst mit dem GET (so macht es die Oberfläche).
    http_json("POST", f"{basis}/{fid}", {"code": ma_token}, ha_token)
    ergebnis = http_json("GET", f"{basis}/{fid}", token=ha_token)
    if ergebnis.get("type") != "create_entry":
        raise SystemExit(f"  FEHLER Home Assistant: {ergebnis.get('reason') or ergebnis}")
    print("  ✓ Integration Music Assistant in Home Assistant angelegt")


# --- Ablauf -----------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Music Assistant mit Navidrome und Home Assistant verbinden (ADR-0116)")
    ap.add_argument("--ma-url", default="http://127.0.0.1:8095")
    ap.add_argument("--navidrome-url", default="http://127.0.0.1:4533")
    ap.add_argument("--navidrome-benutzer", help="Navidrome-Benutzer für Music Assistant (kein Admin)")
    ap.add_argument("--navidrome-passwort-datei", help="Datei mit dessen Passwort (nur root lesbar)")
    ap.add_argument("--ha-url", default="http://127.0.0.1:8123")
    ap.add_argument("--ha-token-datei", help="Datei mit langlebigem Home-Assistant-Token")
    ap.add_argument("--zugang-datei", type=Path, default=ZUGANG,
                    help="wo der Administrator-Zugang liegt (Standard config/mnemo/zugaenge/; für Tests)")
    ap.add_argument("--probelauf", action="store_true", help="nur anzeigen, nichts ändern")
    a = ap.parse_args()
    if a.navidrome_benutzer and not a.navidrome_passwort_datei:
        ap.error("--navidrome-benutzer braucht --navidrome-passwort-datei")
    print("Music Assistant (ADR-0116):")
    token = anmelden(a.ma_url, a.zugang_datei.resolve(), a.probelauf)
    if token is None:                       # Probelauf ohne Ersteinrichtung: hier ist Schluss
        return 0
    asyncio.run(schritte(a, token))
    if a.ha_token_datei:
        home_assistant_verbinden(a, token)
    print(f"Fertig. Weboberfläche: {a.ma_url} (über den Proxy https://<server>:11443)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
