#!/usr/bin/env python3
"""Minimal OpenAI-compatible TTS shim over Piper (ADR-0042, Sprint 012;
voice management ADR-0053, Sprint 017).

Open WebUI's built-in TTS engines are openai/elevenlabs/azure/
transformers/mistral -- none of them speak Piper directly, and
`transformers` is a different (SpeechT5) local engine, which would mean
a second, inconsistent voice service alongside Piper (violating
Aufgabe 6's "nur einen Sprachdienst"). This shim is the one, minimal
piece of "eigene Erweiterung" actually required: it implements just
enough of the OpenAI `/v1/audio/speech` contract (see
open_webui/routers/audio.py's `_tts_openai`: POST {model, input, voice}
-> raw audio bytes) for Open WebUI's existing `openai` TTS engine
option to call the *same* Piper voices `mnemo voice` already uses --
not a new engine, just a thin adapter so an existing Open WebUI engine
option can reach it.

Since ADR-0053, it also implements `GET /audio/voices` (`{"voices":
[{"id", "name"}, ...]}`), the contract Open WebUI's own
`get_available_voices()` (routers/audio.py) already calls for any
custom `openai`-engine base URL to populate its Admin Settings ->
Audio -> TTS voice dropdown -- no Open WebUI-side change needed, it
already expected this endpoint and silently 404'd against it before.
`/audio/speech`'s `voice` field is now forwarded to
`rag.voice.synthesize()` instead of being ignored, so picking a
different voice in that dropdown changes what's actually spoken,
immediately, with no restart of this service.

Stdlib-only (http.server), matching core.py's dependency-minimalism --
this runs continuously as a systemd service (scripts/systemd/
mnemo-tts-bridge.service), unlike the on-demand mnemo job commands.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import voice
from sprachen import sprachpakete  # ADR-0157: voice matching the answer language
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "jobs"))
import ha_tts  # noqa: E402  -- the chosen speaking rate (ADR-0212)
import pegel   # noqa: E402  -- one loudness for every voice (ADR-0212)

HOST = "0.0.0.0"
PORT = 5050

# Open WebUI transcodes a WAV answer itself to MP3 with ffmpeg's default
# (measured: 32 kbit/s) and plays each sentence as its own clip; on the iPhone
# that crackled. So the bridge delivers MP3 itself (the OpenAI default
# response_format) at a proper bitrate, with a few ms fade in/out and a short
# tail of silence so clip boundaries don't click. WAV stays available.
MP3_BITRATE = "128k"
FADE_SECONDS = 0.015
TAIL_SILENCE_SECONDS = 0.08
# OmniVoice speaks at 24 kHz, Piper at 22.05 kHz. iPhones play at 48 kHz and
# would resample themselves (with a cheap resampler, especially while the
# microphone is open in voice mode). So the bridge resamples once, with the
# high-quality soxr resampler, to the rate the device uses anyway.
OUTPUT_RATE = 48000


def pick_voice(text: str, requested: str | None) -> str | None:
    """The voice for this text. German is always spoken by the chosen answer voice, whatever
    German voice the chat still has in its settings; a text or a requested voice in another
    installed language keeps that language's voice (ADR-0157)."""
    chosen = voice.gewaehlte_stimme()
    german = not requested or requested.startswith(("de_", voice.OMNIVOICE_PREFIX))
    if not chosen or not german:
        return sprachpakete.stimme_fuer_text(text, requested)
    spoken = sprachpakete.stimme_fuer_text(text, voice.PIPER_FALLBACK_VOICE_ID)
    return chosen if spoken == voice.PIPER_FALLBACK_VOICE_ID else spoken


def wav_to_mp3(wav: bytes) -> bytes:
    """Encode WAV to MP3 at the common level and speaking rate, with soft edges at 48 kHz
    (ffmpeg); raises on failure."""
    try:
        level = pegel.filterkette(wav, ha_tts.tempo())
    except Exception:  # noqa: BLE001 -- numpy missing: speak without levelling
        level = None
    filters = ((level + "," if level else "") + f"afade=t=in:d={FADE_SECONDS},areverse,afade=t=in:d={FADE_SECONDS},areverse,"
               f"apad=pad_dur={TAIL_SILENCE_SECONDS},"
               f"aresample={OUTPUT_RATE}:resampler=soxr")
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "wav", "-i", "pipe:0", "-af", filters,
         "-codec:a", "libmp3lame", "-b:a", MP3_BITRATE, "-f", "mp3", "pipe:1"],
        input=wav, capture_output=True, timeout=60,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"ffmpeg: {proc.stderr.decode(errors='replace')[:200]}")
    return proc.stdout


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[tts-bridge] {self.address_string()} {fmt % args}\n")

    def do_POST(self):
        if self.path.rstrip("/") not in ("/audio/speech", "/v1/audio/speech"):
            self.send_error(404, "not found")
            return

        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_error(400, "invalid JSON")
            return

        text = payload.get("input", "")
        if not text:
            self.send_error(400, "missing 'input'")
            return
        voice_id = pick_voice(text, payload.get("voice"))

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            out_path = Path(tmp.name)
        try:
            voice.synthesize(text, out_path, voice=voice_id)
            audio = out_path.read_bytes()
        except Exception as exc:
            self.send_error(500, str(exc))
            return
        finally:
            out_path.unlink(missing_ok=True)

        content_type = "audio/wav"
        if payload.get("response_format", "mp3") == "mp3":
            try:
                audio, content_type = wav_to_mp3(audio), "audio/mpeg"
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                # No ffmpeg or encoding failed: WAV still plays, just transcoded by the client.
                print(f"[tts-bridge] MP3 encoding failed, sending WAV: {exc}", file=sys.stderr)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def do_GET(self):
        path = self.path.rstrip("/")
        if path in ("", "/health"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if path in ("/audio/voices", "/v1/audio/voices"):
            body = json.dumps({"voices": voice.list_voices()}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404, "not found")


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"mnemo TTS bridge listening on {HOST}:{PORT}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
