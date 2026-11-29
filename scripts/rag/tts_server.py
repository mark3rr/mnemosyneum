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
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import voice

HOST = "0.0.0.0"
PORT = 5050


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
        voice_id = payload.get("voice")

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

        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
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
