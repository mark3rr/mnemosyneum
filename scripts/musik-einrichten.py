#!/usr/bin/env python3
"""Connect Music Assistant with Navidrome and Home Assistant (ADR-0116).

Sets up the service from compose/smarthome/musik.yml -- locally, without cloud:

  1. Initial setup of Music Assistant: administrator with a random password,
     credentials in config/mnemo/zugaenge/music-assistant.json (0600, never in
     Git/package). As long as it's missing, any device in the home network could
     create the administrator -- so run it right after the first start.
  2. Switch off add-on services that send artist/album names to foreign servers
     (Apple, TheAudioDB, fanart.tv, Last.fm, Wikipedia); the free
     open data services (MusicBrainz, Cover Art Archive, LRCLIB) stay.
  3. Navidrome as music source (Subsonic interface) with its own,
     non-administrative Navidrome user.
  4. Integration "Music Assistant" in Home Assistant (speakers become
     media players there).
  5. Speakers that only Home Assistant knows (e.g. an ESPHome voice device
     without its own Music Assistant protocol) as players in Music Assistant.

Idempotent: existing things stay, only missing ones are created.

Usage:
  python3 scripts/musik-einrichten.py                          # steps 1-2
  python3 scripts/musik-einrichten.py --navidrome-benutzer music-assistant \\
          --navidrome-passwort-datei <datei>                   # + step 3
  python3 scripts/musik-einrichten.py --ha-token-datei <datei> # + step 4
  python3 scripts/musik-einrichten.py --ha-token-datei <datei> \\
          --ha-lautsprecher media_player.mnemo_voice           # + step 5 (several: comma)
  More options: --ma-url, --navidrome-url, --ha-url, --probelauf

Requirements: Music Assistant is running
(docker compose -p smarthome -f compose/smarthome/musik.yml up -d),
Python package "websockets" (included in the installer). For step 3 create the
Navidrome user in Navidrome first (Benutzer -> +, no admin).
For step 4 a long-lived Home Assistant token (Profil -> Sicherheit).

Pitfall (tested 2026-11-15): Home Assistant logs in with a
long-lived Music Assistant token, and it expires after ONE year.
Then Home Assistant shows "Neu authentifizieren" -- run this script again
with --ha-token-datei or confirm the message in HA.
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

# Add-on services that query metadata from third parties (goal: away from cloud services).
# smart_fades also downloads an AI model from the net and failed on the first start.
# mcp_server: an interface for foreign AI programs that version 2.11 switched on by itself.
CLOUD_DIENSTE = ("mcp_server", "itunes_artwork", "theaudiodb", "fanarttv", "lastfm_recommendations", "wikipedia", "smart_fades")


# Ten years: an expired token would silence the speakers without any visible reason.
HA_TOKEN_TAGE = 3650


# --- HTTP helpers ----------------------------------------------------------------------------
def http_json(methode: str, url: str, daten: dict | None = None, token: str | None = None) -> dict:
    kopf = {"Content-Type": "application/json"}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    anfrage = urllib.request.Request(url, method=methode, headers=kopf,
                                     data=json.dumps(daten).encode() if daten is not None else None)
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.load(antwort)
    except urllib.error.HTTPError as fehler:      # MA reports errors as JSON with a status code
        try:
            return json.load(fehler)
        except ValueError:
            raise SystemExit(f"  FEHLER {methode} {url}: HTTP {fehler.code}") from None


def _anzeige(pfad: Path) -> str:
    """Pfad relativ zum Repo zeigen, wenn er darin liegt."""
    return str(pfad.relative_to(REPO)) if pfad.is_relative_to(REPO) else str(pfad)


def zugang_speichern(pfad: Path, daten: dict) -> None:
    """Create readable for root only -- not even briefly with open permissions."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=1)


def warten_bis_bereit(ma_url: str, sekunden: int = 120) -> None:
    """Right after "docker compose up" Music Assistant needs ~30 s until the
    first response (the installer calls this script immediately afterwards)."""
    for _ in range(sekunden // 5):
        try:
            if http_json("GET", f"{ma_url}/info").get("status") == "running":
                return
        except (OSError, SystemExit):
            pass
        time.sleep(5)
    raise SystemExit(f"  FEHLER: Music Assistant antwortet nicht unter {ma_url}")


# --- Step 1: initial setup and login ---------------------------------------------------------
def anmelden(ma_url: str, zugang_pfad: Path, probelauf: bool) -> str | None:
    """Returns a fresh session token; creates the administrator the first time.
    Deliberately log in anew every time instead of storing a token: session tokens
    expire after 30 days without use."""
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


# --- Websocket session ------------------------------------------------------------------------
class MusicAssistant:
    """Commands to the websocket API (the same one the web interface uses)."""

    def __init__(self, ws):
        self.ws, self.nummer = ws, 0

    async def __call__(self, befehl: str, **argumente):
        self.nummer += 1
        nummer = str(self.nummer)
        await self.ws.send(json.dumps({"command": befehl, "message_id": nummer, "args": argumente}))
        while True:                                  # skip events of other subscriptions
            antwort = json.loads(await self.ws.recv())
            if antwort.get("message_id") == nummer and not antwort.get("partial"):
                if "error_code" in antwort:
                    raise SystemExit(f"  FEHLER {befehl}: {antwort.get('details')}")
                return antwort.get("result")


async def schritte(a, token: str) -> None:
    ws_url = a.ma_url.replace("http", "ws", 1) + "/ws"
    async with websockets.connect(ws_url, max_size=2 ** 24) as ws:
        await ws.recv()                                              # server info
        ma = MusicAssistant(ws)
        await ma("auth", token=token)
        if not http_json("GET", f"{a.ma_url}/info").get("onboard_done"):
            await ma("config/onboard_complete")
            print("  ✓ Ersteinrichtung abgeschlossen")
        await cloud_dienste_aus(ma, a.probelauf)
        if a.navidrome_benutzer:
            await navidrome_anbinden(ma, a)
        if a.ha_lautsprecher:
            await lautsprecher_anbinden(ma, a)


# --- Step 2: switch off add-on services for third parties ------------------------------------------------
async def cloud_dienste_aus(ma: MusicAssistant, probelauf: bool) -> None:
    for anbieter in await ma("config/providers"):
        if anbieter["domain"] in CLOUD_DIENSTE and anbieter["enabled"]:
            if probelauf:
                print(f"  [probelauf] würde abschalten: {anbieter['domain']}")
                continue
            await ma("config/providers/save", provider_domain=anbieter["domain"],
                     instance_id=anbieter["instance_id"], values={"enabled": False})
            print(f"  ✓ abgeschaltet: {anbieter['domain']}")


# --- Step 3: Navidrome as music source -------------------------------------------------------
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
    # Fields see providers/opensubsonic/setup_flow.py in the image: address and
    # port separate; token login (salt) instead of plain text ("legacy" off)
    schritt = await ma("config/flows/submit", flow_id=schritt["flow_id"], values={
        "baseURL": adresse, "port": int(port), "username": a.navidrome_benutzer,
        "password": passwort, "enable_legacy_auth": False})
    if schritt.get("errors"):
        raise SystemExit(f"  FEHLER Navidrome: {schritt['errors']} -- Benutzer/Passwort in Navidrome prüfen")
    # Navidrome knows no podcasts: the query ends with "501 Not Implemented"
    # on every scan (seen 2026-11-15) -- so switch it off right away
    quelle = next(p for p in await ma("config/providers") if p["domain"] == "opensubsonic")
    await ma("config/providers/save", provider_domain="opensubsonic", instance_id=quelle["instance_id"],
             values={"enable_podcasts": False})
    print(f"  ✓ Musikquelle Navidrome angelegt (Benutzer '{a.navidrome_benutzer}'), Bibliothek wird eingelesen")


# --- Step 4: integration in Home Assistant ----------------------------------------------------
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
    # The login step is a browser flow (redirect to the MA login,
    # a session token comes back as "code"). Here this return path is
    # served directly with our session token; HA exchanges it itself for a
    # long-lived token. Completed only with the GET (that's how the UI does it).
    http_json("POST", f"{basis}/{fid}", {"code": ma_token}, ha_token)
    ergebnis = http_json("GET", f"{basis}/{fid}", token=ha_token)
    if ergebnis.get("type") != "create_entry":
        raise SystemExit(f"  FEHLER Home Assistant: {ergebnis.get('reason') or ergebnis}")
    print("  ✓ Integration Music Assistant in Home Assistant angelegt")


# --- Step 5: Home Assistant speakers as players -------------------------------------------------
async def ha_token_erzeugen(a) -> str:
    """A separate long-lived Home Assistant token, so it can be revoked for Music Assistant alone
    (Profil -> Sicherheit) without breaking the other services."""
    async with websockets.connect(a.ha_url.replace("http", "ws", 1) + "/api/websocket", max_size=2 ** 24) as ws:
        await ws.recv()                                              # auth_required
        await ws.send(json.dumps({"type": "auth", "access_token": Path(a.ha_token_datei).read_text().strip()}))
        if json.loads(await ws.recv())["type"] != "auth_ok":
            raise SystemExit("  FEHLER Home Assistant: Token wurde nicht angenommen")
        # The name must be unique per user, hence the date and time.
        await ws.send(json.dumps({"id": 1, "type": "auth/long_lived_access_token", "lifespan": HA_TOKEN_TAGE,
                                  "client_name": time.strftime("Music Assistant %Y-%m-%d %H:%M:%S")}))
        antwort = json.loads(await ws.recv())
        if not antwort.get("success"):
            raise SystemExit(f"  FEHLER Home Assistant: {antwort.get('error')}")
        return antwort["result"]


async def lautsprecher_anbinden(ma: MusicAssistant, a) -> None:
    gewuenscht = [name.strip() for name in a.ha_lautsprecher.split(",") if name.strip()]
    vorhanden = {p["domain"]: p for p in await ma("config/providers")}
    if a.probelauf:
        print(f"  [probelauf] würde als Lautsprecher anbinden: {', '.join(gewuenscht)}")
        return
    if "hass" not in vorhanden:
        schritt = await ma("config/providers/setup", provider_domain="hass")
        schritt = await ma("config/flows/submit", flow_id=schritt["flow_id"], values={
            "url": a.ha_url, "verify_ssl": True, "token": await ha_token_erzeugen(a)})
        if schritt.get("errors"):
            raise SystemExit(f"  FEHLER Home Assistant in Music Assistant: {schritt['errors']}")
        print("  ✓ Music Assistant mit Home Assistant verbunden")
    if "hass_players" not in vorhanden:
        await ma("config/providers/setup", provider_domain="hass_players")
    quelle = next(p for p in await ma("config/providers") if p["domain"] == "hass_players")
    bisher = await ma("config/providers/get_value", instance_id=quelle["instance_id"], key="players") or []
    alle = sorted({*bisher, *gewuenscht})
    await ma("config/providers/save", provider_domain="hass_players", instance_id=quelle["instance_id"],
             values={"players": alle})
    print(f"  ✓ Lautsprecher aus Home Assistant: {', '.join(alle)}")


# --- Flow -------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Music Assistant mit Navidrome und Home Assistant verbinden (ADR-0116)")
    ap.add_argument("--ma-url", default="http://127.0.0.1:8095")
    ap.add_argument("--navidrome-url", default="http://127.0.0.1:4533")
    ap.add_argument("--navidrome-benutzer", help="Navidrome-Benutzer für Music Assistant (kein Admin)")
    ap.add_argument("--navidrome-passwort-datei", help="Datei mit dessen Passwort (nur root lesbar)")
    ap.add_argument("--ha-url", default="http://127.0.0.1:8123")
    ap.add_argument("--ha-token-datei", help="Datei mit langlebigem Home-Assistant-Token")
    ap.add_argument("--ha-lautsprecher", help="Lautsprecher aus Home Assistant für Music Assistant, z. B. "
                    "media_player.mnemo_voice (mehrere mit Komma); braucht --ha-token-datei")
    ap.add_argument("--zugang-datei", type=Path, default=ZUGANG,
                    help="wo der Administrator-Zugang liegt (Standard config/mnemo/zugaenge/; für Tests)")
    ap.add_argument("--probelauf", action="store_true", help="nur anzeigen, nichts ändern")
    a = ap.parse_args()
    if a.navidrome_benutzer and not a.navidrome_passwort_datei:
        ap.error("--navidrome-benutzer braucht --navidrome-passwort-datei")
    if a.ha_lautsprecher and not a.ha_token_datei:
        ap.error("--ha-lautsprecher braucht --ha-token-datei")
    print("Music Assistant (ADR-0116):")
    token = anmelden(a.ma_url, a.zugang_datei.resolve(), a.probelauf)
    if token is None:                       # trial run without initial setup: this is where it ends
        return 0
    asyncio.run(schritte(a, token))
    if a.ha_token_datei:
        home_assistant_verbinden(a, token)
    print(f"Fertig. Weboberfläche: {a.ma_url} (über den Proxy https://<server>:11443)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
