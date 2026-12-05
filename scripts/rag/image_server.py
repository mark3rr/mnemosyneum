#!/usr/bin/env python3
"""Image bridge: OpenAI images API -> local ComfyUI with FLUX.1 schnell (ADR-0143).

Runs on the host as systemd service mnemo-bild-bridge (port 5051). Open WebUI's
image generation is set to engine "openai" with this bridge as base URL
(scripts/openwebui_seed_config.py). Stdlib only, like tts_server.py.

Why a bridge and not Open WebUI -> ComfyUI directly: the GPU (24 GB) is shared.
The chat model alone holds ~20 GB, FLUX needs ~17 GB. Per image the bridge
  1. translates the wish to English with the chat model (FLUX follows English
     prompts much better) and lets Ollama unload it right after (keep_alive 0),
  2. makes sure no Ollama model is left in GPU memory,
  3. runs the FLUX workflow in ComfyUI and fetches the picture,
  4. tells ComfyUI to free its memory, so the next chat question can load the
     chat model again (costs it a few seconds once).
Only one image at a time (lock). The picture file is deleted from ComfyUI's
output folder after delivery -- Open WebUI keeps its own copy in the chat.

Endpoints: POST /v1/images/generations, GET /v1/models, GET /health
"""
from __future__ import annotations

import base64
import json
import random
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# --- Configuration -----------------------------------------------------------
HOST, PORT = "0.0.0.0", 5051
OLLAMA = "http://127.0.0.1:11434"
COMFY = "http://127.0.0.1:8188"
CHECKPOINT = "flux1-schnell-fp8.safetensors"
OUTPUT_DIR = Path("/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/appdata/comfyui/output")
STEPS = 4                  # FLUX schnell is distilled for 1-4 steps
MAX_SIDE = 1440            # larger sizes cost memory and time for little gain
IMAGE_TIMEOUT = 300        # seconds for one picture incl. model loading
REPO = Path(__file__).resolve().parents[2]
# 2026-12-05: images had garbled signs ("BONIEHHEIM" for a place name the
# translation turned into a sign) and odd extra objects from overloaded prompts.
# FLUX schnell can't spell and gets confused by long lists -- so: a short,
# concrete scene, place names only as atmosphere, no lettering unless asked for.
TRANSLATE_PROMPT = (
    "Turn the following image request into ONE short English prompt for the FLUX image model "
    "(at most 45 words). Describe one clear, coherent scene: main subject first, then setting, "
    "light and style. Keep the user's details and wishes; do not invent extra objects, people or "
    "props. Place names describe the atmosphere only -- never put them on signs. Add NO signs, "
    "lettering, labels or text unless the request explicitly asks for written text; if it does, "
    "quote that text exactly and keep it short. Output only the prompt.\n\nRequest: ")

_LOCK = threading.Lock()   # one image at a time: the GPU fits only one FLUX run


# --- Helpers -----------------------------------------------------------------
def _http(url: str, data: dict | None = None, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    return json.loads(body) if body else {}


def _chat_model() -> str:
    """The central chat model (config/mnemo/ki-modelle.json, ADR-0138)."""
    try:
        return json.loads((REPO / "config" / "mnemo" / "ki-modelle.json").read_text())["chat"]["modell"]
    except (OSError, KeyError, ValueError):
        return "qwen3:8b"


def translate(prompt: str) -> str:
    """German (or any) wish -> English FLUX prompt; unloads the model afterwards."""
    if not re.search(r"[äöüßÄÖÜ]|\b(ein|eine|der|die|das|mit|und|auf|im)\b", prompt):
        return prompt  # already English enough
    try:
        r = _http(f"{OLLAMA}/api/generate", {"model": _chat_model(), "prompt": TRANSLATE_PROMPT + prompt,
                                              "stream": False, "think": False, "keep_alive": 0,
                                              "options": {"num_predict": 200, "temperature": 0.2}}, timeout=120)
        out = (r.get("response") or "").strip().strip('"')
        return out or prompt
    except Exception as exc:  # noqa: BLE001 -- untranslated still works, just worse
        print(f"[bild-bridge] Übersetzung fehlgeschlagen: {exc}", file=sys.stderr)
        return prompt


def unload_ollama() -> None:
    """Ask Ollama to unload every loaded model and wait until GPU memory is free."""
    for m in _http(f"{OLLAMA}/api/ps").get("models", []):
        _http(f"{OLLAMA}/api/generate", {"model": m["name"], "keep_alive": 0}, timeout=60)
    for _ in range(30):
        if not [m for m in _http(f"{OLLAMA}/api/ps").get("models", []) if m.get("size_vram")]:
            return
        time.sleep(1)


def _size(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)x(\d+)", str(text or ""))
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1024, 1024)
    scale = min(1.0, MAX_SIDE / max(w, h))
    # multiples of 16 (latent grid of FLUX)
    return max(256, int(w * scale) // 16 * 16), max(256, int(h * scale) // 16 * 16)


def workflow(prompt: str, width: int, height: int, prefix: str) -> dict:
    """ComfyUI API workflow for FLUX schnell (single checkpoint with CLIP/T5/VAE)."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CHECKPOINT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": ""}},
        "4": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
                                                   "latent_image": ["4", 0], "seed": random.randint(0, 2**31),
                                                   "steps": STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                   "scheduler": "simple", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": prefix}},
    }


def generate(prompt: str, size: str) -> bytes:
    """One picture as PNG bytes."""
    width, height = _size(size)
    prefix = f"bridge-{int(time.time() * 1000)}"
    with _LOCK:
        english = translate(prompt)
        unload_ollama()
        pid = _http(f"{COMFY}/prompt", {"prompt": workflow(english, width, height, prefix)})["prompt_id"]
        deadline = time.time() + IMAGE_TIMEOUT
        try:
            while time.time() < deadline:
                hist = _http(f"{COMFY}/history/{pid}").get(pid)
                if hist and hist.get("outputs"):
                    img = next(iter(hist["outputs"].values()))["images"][0]
                    q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                                "type": "output"})
                    with urllib.request.urlopen(f"{COMFY}/view?{q}", timeout=60) as r:
                        data = r.read()
                    (OUTPUT_DIR / img.get("subfolder", "") / img["filename"]).unlink(missing_ok=True)
                    print(f"[bild-bridge] {width}x{height} fertig: {english[:80]!r}", file=sys.stderr)
                    return data
                if hist and hist.get("status", {}).get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI: {json.dumps(hist['status'])[:300]}")
                time.sleep(1)
            raise TimeoutError("Bild nicht rechtzeitig fertig")
        finally:
            try:  # GPU back to the chat model
                _http(f"{COMFY}/free", {"unload_models": True, "free_memory": True})
            except Exception:  # noqa: BLE001
                pass


# --- HTTP --------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[bild-bridge] {self.address_string()} {fmt % args}\n")

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.rstrip("/")
        if path in ("", "/health"):
            return self._json(200, {"status": "ok"})
        if path in ("/models", "/v1/models"):
            return self._json(200, {"object": "list", "data": [{"id": "flux-schnell", "object": "model"}]})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.rstrip("/") not in ("/images/generations", "/v1/images/generations"):
            return self._json(404, {"error": "not found"})
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "invalid JSON"})
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt:
            return self._json(400, {"error": "missing 'prompt'"})
        try:
            images = [generate(prompt, payload.get("size", "1024x1024"))
                      for _ in range(max(1, min(int(payload.get("n") or 1), 4)))]
        except Exception as exc:  # noqa: BLE001
            print(f"[bild-bridge] Fehler: {exc}", file=sys.stderr)
            return self._json(500, {"error": {"message": str(exc)}})
        self._json(200, {"created": int(time.time()),
                         "data": [{"b64_json": base64.b64encode(i).decode()} for i in images]})


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"mnemo Bild-Bridge auf {HOST}:{PORT} -> {COMFY}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
