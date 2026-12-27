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
import urllib.request
from pathlib import Path

import pegel

REPO_ROOT = Path(__file__).resolve().parents[2]
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"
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
