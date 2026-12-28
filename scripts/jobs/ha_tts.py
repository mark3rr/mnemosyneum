# =============================================================================
# ha_tts.py -- speak in the Assist voice via Home Assistant TTS (ADR-0192)
# -----------------------------------------------------------------------------
# The Job API route POST /v1/tts uses this to synthesize an answer in EXACTLY the
# voice the owner chose for Home Assistant Assist. The Assist "Mnemosyneum"
# pipeline uses the OmniVoice engine (tts.omnivoice) with voice "lena" -- a neural
# voice, far nicer than the local Piper fallback. OmniVoice speaks only the
# Wyoming protocol, so we go through HA's REST TTS, the same path Assist uses:
#   POST /api/tts_get_url {engine_id, message, language, options:{voice}}
#     -> {url, path};  then GET the audio.
#
# The engine/voice/language are read from HA's Assist pipeline config at call time
# (so changing the Assist voice also changes the Mac's), with a fallback to
# omnivoice/lena/de-DE. The HA token is the one the server already uses for HA
# (config/mnemo/zugaenge/ha-kameras.secret). Standard library only; returns None
# on any problem so the caller can fall back to the Piper bridge.
# =============================================================================
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

import pegel

REPO_ROOT = Path(__file__).resolve().parents[2]
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"
# Speaker for announcements: {"ziel": "assist_satellite.…" | "media_player.…", "tts": optional engine}
ANSAGE_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "alarme-stimme.json"
ANSAGE_ZIEL_RE = re.compile(r"(assist_satellite|media_player)\.[a-z0-9_]+")
PIPELINES = (REPO_ROOT / "services" / "smarthome" / "homeassistant"
             / "config" / ".storage" / "assist_pipeline.pipelines")

# Fallback if the pipeline config can't be read -- matches the Assist default.
STANDARD = {"engine": "tts.omnivoice", "voice": "lena", "language": "de-DE"}


def _gewaehlte_stimme() -> str:
    """ADR-0212: the own voice the owner picked (stimmen_manager.waehlen),
    config/mnemo/stimme.json {"voice": ...}. Empty/absent -> use the Assist
    pipeline's voice instead."""
    try:
        from pathlib import Path as _P
        cfg = _P(__file__).resolve().parents[2] / "config" / "mnemo" / "stimme.json"
        return str(json.loads(cfg.read_text()).get("voice") or "")
    except (OSError, ValueError):
        return ""


def tempo() -> float:
    """Speaking rate chosen on the page "Eigene Stimme" (1.0 = as the voice speaks)."""
    cfg = REPO_ROOT / "config" / "mnemo" / "stimme.json"
    try:
        return min(1.5, max(0.8, float(json.loads(cfg.read_text()).get("tempo") or 1.0)))
    except (OSError, ValueError, TypeError, AttributeError):
        return 1.0


def _assist_stimme() -> dict:
    """The answer voice: a hand-picked own voice (ADR-0212) wins; otherwise read
    engine/voice/language from HA's Assist pipelines (prefer the German
    "Mnemosyneum" pipeline), falling back to STANDARD. OmniVoice is the engine
    for a cloned/own voice."""
    gew = _gewaehlte_stimme()
    if gew:
        return {"engine": "tts.omnivoice", "voice": gew, "language": "de-DE"}
    try:
        items = json.loads(PIPELINES.read_text(encoding="utf-8")).get("data", {}).get("items", [])
    except (OSError, ValueError):
        return STANDARD
    deutsche = [p for p in items if p.get("tts_engine")
                and str(p.get("tts_language") or p.get("language") or "").lower().startswith("de")]
    p = deutsche[0] if deutsche else None
    if not p:
        return STANDARD
    return {"engine": p["tts_engine"],
            "voice": p.get("tts_voice") or STANDARD["voice"],
            "language": p.get("tts_language") or STANDARD["language"]}


def _token() -> str | None:
    try:
        return HA_TOKEN_DATEI.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _http(method: str, url: str, token: str, body: dict | None = None, timeout: float = 30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}"})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def synthesize(text: str, voice: str | None = None, timeout: float = 30):
    """Return (audio_bytes, content_type) in the Assist voice, or None on failure."""
    text = (text or "").strip()
    token = _token()
    if not text or not token:
        return None
    cfg = _assist_stimme()
    try:
        roh, _ = _http("POST", HA_URL + "/api/tts_get_url", token, {
            "engine_id": cfg["engine"], "message": text, "language": cfg["language"],
            "options": {"voice": voice or cfg["voice"]},
        }, timeout=timeout)
        pfad = json.loads(roh or b"{}").get("path")
        if not pfad:
            return None
        # Fetch the cached audio via localhost (the returned url may be a LAN IP).
        audio, ctype = _http("GET", HA_URL + pfad, token, timeout=timeout)
        if not audio:
            return None
        try:
            return pegel.ton_angleichen(audio, tempo()) or (audio, ctype or "audio/mpeg")
        except Exception:  # noqa: BLE001 -- numpy/ffmpeg missing: better quiet than silent
            return audio, ctype or "audio/mpeg"
    except (OSError, ValueError):
        return None


def ha_stimme_setzen(name: str) -> int:
    """Use this OmniVoice voice in every German Assist pipeline, so Home Assistant, its
    app and the Voice PE speak like everything else (ADR-0212). "" = the default voice.
    Pipelines in other languages keep theirs. Returns how many were changed; raises on
    failure. The pipelines can only be changed over the websocket."""
    import asyncio
    import websockets
    name = name or STANDARD["voice"]
    token = _token()
    if not token:
        raise OSError("kein Zugang zu Home Assistant")

    async def setzen() -> int:
        async with websockets.connect(HA_URL.replace("http", "ws", 1) + "/api/websocket", max_size=2 ** 24) as ws:
            await ws.recv()
            await ws.send(json.dumps({"type": "auth", "access_token": token}))
            if json.loads(await ws.recv()).get("type") != "auth_ok":
                raise OSError("Home Assistant lehnt den Zugang ab")
            nummer = 0

            async def befehl(daten: dict) -> dict:
                nonlocal nummer
                nummer += 1
                await ws.send(json.dumps({"id": nummer, **daten}))
                while True:
                    antwort = json.loads(await ws.recv())
                    if antwort.get("id") == nummer:
                        if not antwort.get("success"):
                            raise OSError(str(antwort.get("error")))
                        return antwort["result"]

            geaendert = 0
            neu = {"tts_engine": "tts.omnivoice", "tts_language": "de-DE", "tts_voice": name}
            for p in (await befehl({"type": "assist_pipeline/pipeline/list"}))["pipelines"]:
                deutsch = str(p.get("tts_language") or "").lower().startswith("de")
                if not p.get("tts_engine") or not deutsch or all(p.get(k) == v for k, v in neu.items()):
                    continue
                kennung = p.pop("id")
                await befehl({"type": "assist_pipeline/pipeline/update", "pipeline_id": kennung, **p, **neu})
                geaendert += 1
            return geaendert

    return asyncio.run(asyncio.wait_for(setzen(), 20))


def cache_leeren() -> None:
    """Drop Home Assistant's cached speech, needed when a voice of the same name
    sounds different from now on (ADR-0212). Raises on failure."""
    token = _token()
    if token:
        _http("POST", HA_URL + "/api/services/tts/clear_cache", token, {}, timeout=10)


# --- Loud alert on the iPhone (ADR-0216) ------------------------------------
# The Home Assistant app may show "critical" alerts, which sound although the phone is
# silent or in a focus. They travel through the servers of Home Assistant, Google and Apple:
# only pass texts that anybody may read.
_handys: tuple[float, list[str]] = (0.0, [])


def handys() -> list[str]:
    """Phones with the Home Assistant app ("mobile_app_…"), asked at most every ten minutes."""
    global _handys
    token = _token()
    if token and time.time() - _handys[0] > 600:
        try:
            roh, _ = _http("GET", HA_URL + "/api/services", token, timeout=4)
            _handys = (time.time(), sorted(n for d in json.loads(roh) if d["domain"] == "notify" for n in d["services"] if n.startswith("mobile_app_")))
        except (OSError, ValueError, KeyError):
            _handys = (time.time() - 540, _handys[1])         # try again in a minute, keep what is known
    return _handys[1]


def handy_laut(ziel: str, text: str, laut: bool = True) -> bool:
    """True if Home Assistant took the message; whether the phone allows critical alerts is
    only known there."""
    token = _token()
    if not token or ziel not in handys():
        return False
    push = {"interruption-level": "critical", "sound": {"name": "default", "critical": 1, "volume": 1.0}} if laut else {"interruption-level": "passive"}
    try:
        _http("POST", f"{HA_URL}/api/services/notify/{ziel}", token, {"title": "Mnemosyneum", "message": text, "data": {"tag": "mnemo-laut", "push": push}}, timeout=20)
        return True
    except OSError:
        return False


# --- Announcements on a speaker (alarms ADR-0123, notifications ADR-0216) ----
def _ansage_konfig() -> dict:
    try:
        k = json.loads(ANSAGE_KONFIG.read_text(encoding="utf-8"))
        return k if isinstance(k, dict) else {}
    except (OSError, ValueError):
        return {}


def ansage_ziel() -> str:
    """The chosen speaker, "" if none is set up."""
    ziel = str(_ansage_konfig().get("ziel") or "")
    return ziel if ANSAGE_ZIEL_RE.fullmatch(ziel) else ""


def lautsprecher() -> list[dict]:
    """Voice satellites and speakers Home Assistant knows: [{"id", "name"}]; [] if it does not answer."""
    token = _token()
    if not token:
        return []
    try:
        roh, _ = _http("GET", HA_URL + "/api/states", token, timeout=4)
        return sorted(({"id": e["entity_id"], "name": e.get("attributes", {}).get("friendly_name") or e["entity_id"]}
                       for e in json.loads(roh) if ANSAGE_ZIEL_RE.fullmatch(e["entity_id"])), key=lambda e: e["name"].lower())
    except (OSError, ValueError, KeyError):
        return []


def ansage_ziel_setzen(ziel: str) -> bool:
    """Choose the speaker ("" = none). A fixed "tts" engine from an older setup is dropped,
    so the chosen answer voice speaks here as well (ADR-0212)."""
    if ziel and ziel not in {e["id"] for e in lautsprecher()}:
        return False
    neu = ANSAGE_KONFIG.with_suffix(".tmp")
    with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"ziel": ziel}, f)
    os.replace(neu, ANSAGE_KONFIG)
    return True


def ansage(text: str) -> dict:
    """Speak a text on the chosen speaker. A voice satellite gets assist_satellite.announce,
    a speaker tts.speak in the chosen answer voice. {"ok": bool, "grund"?}; never raises."""
    k, ziel, token = _ansage_konfig(), ansage_ziel(), _token()
    if not ziel or not token:
        return {"ok": False, "grund": "kein Lautsprecher gewählt"}
    if ziel.startswith("assist_satellite."):
        dienst, daten = "assist_satellite/announce", {"entity_id": ziel, "message": text}
    else:
        stimme = _assist_stimme()
        dienst, daten = "tts/speak", {"entity_id": k.get("tts") or stimme["engine"], "media_player_entity_id": ziel, "message": text}
        if not k.get("tts"):
            daten.update(language=stimme["language"], options={"voice": stimme["voice"]})
    try:
        _http("POST", f"{HA_URL}/api/services/{dienst}", token, daten, timeout=20)
        return {"ok": True}
    except OSError as exc:
        return {"ok": False, "grund": str(exc)[:120]}
