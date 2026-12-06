#!/usr/bin/env python3
"""Image bridge: OpenAI images API -> local ComfyUI, Qwen-Image or FLUX.1 schnell (ADR-0143, ADR-0150).

Runs on the host as systemd service mnemo-bild-bridge (port 5051). Open WebUI's
image generation is set to engine "openai" with this bridge as base URL
(scripts/openwebui_seed_config.py). Stdlib only, like tts_server.py.

Why a bridge and not Open WebUI -> ComfyUI directly: the GPU (24 GB) is shared.
The chat model alone holds ~20 GB, an image model 17-20 GB. Per image the bridge
  1. translates the wish to English with the chat model (both image models follow
     English prompts better) and lets Ollama unload it right after (keep_alive 0),
  2. makes sure no Ollama model is left in GPU memory,
  3. runs the workflow of the chosen model in ComfyUI and fetches the picture,
  4. tells ComfyUI to free its memory, so the next chat question can load the
     chat model again (costs it a few seconds once).
Only one image at a time (lock). The picture file is deleted from ComfyUI's
output folder after delivery -- Open WebUI keeps its own copy in the chat.

Models ("model" in the request, Open WebUI: Admin settings -> Images -> model):
  qwen-image    default since 2026-12-06: clearly better scenes and lettering,
                ~45 s, 1328x1328 (8-step Lightning LoRA), Apache 2.0
  flux-schnell  faster (~15-30 s), more detail errors, can't spell
  Qwen-Image-Edit-2511 is not chosen by name: it is used for "modus aendern"
                (change an existing picture by text, ADR-0155) when installed.
Model files: /var/lib/mnemo-comfyui/models (scripts/bilder-einrichten.sh).

SVG graphics (ADR-0152): POST /v1/svg/generations draws a flat illustration with
the image model and vectorizes it (scripts/rag/vektorisieren.py, run with the venv
/opt/mnemo-vektor). The language model writing SVG code by hand gave poor logos;
a generated picture traced into ~150 flat shapes looks like the picture.
Request: {prompt, size, farben 2-32, detail 1-5, art "logo"|"illustration",
nur_vorlage (picture only, no SVG), skizze_b64 (PNG/JPEG), naehe 1-5,
modus "skizze"|"aendern"}. With a sketch the vision model (qwen2.5vl) reads it
together with the wish and the picture starts from the sketch (img2img); "naehe"
sets how close it stays (ADR-0154). Used by the Open WebUI tool "SVG-Grafik"
(scripts/rag/openwebui_svg_tool.py) and, picture only, by the logo page
(scripts/jobs/logo_manager.py).

Photo editing in the chat (ADR-0167): POST /v1/images/edits is the OpenAI edit
API that Open WebUI calls for its built-in tool "edit_image" ("mach daraus ein
Bild im 90er-Stil" with an uploaded photo). Multipart form: prompt, image or
image[] (the first is edited, up to two more are references, e.g. the original
photo whose face to keep), size, n. It runs the same path as "change by
text" on the logo page -- Qwen-Image-Edit keeps the picture and changes only
what is asked. Before, the chat had no way to edit a photo and fell back to the
SVG tool, which drew an unrelated logo (2026-12-06). The uploaded photo is
written to ComfyUI's input folder only for the run and deleted right after.

Endpoints: POST /v1/images/generations, POST /v1/images/edits, POST /v1/svg/generations,
GET /v1/models, GET /health
"""
from __future__ import annotations

import base64
import email.parser
import email.policy
import json
import random
import re
import subprocess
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
OUTPUT_DIR = Path("/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive/appdata/comfyui/output")
INPUT_DIR = OUTPUT_DIR.parent / "input"     # sketches for picture-from-sketch, deleted right after use
STANDARD_MODEL = "qwen-image"   # ADR-0150: owner's choice after the comparison on 2026-12-06
FLUX_CHECKPOINT = "flux1-schnell-fp8.safetensors"
FLUX_STEPS = 4             # FLUX schnell is distilled for 1-4 steps
QWEN_FILES = {"unet": "qwen_image_fp8_e4m3fn.safetensors", "clip": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
              "vae": "qwen_image_vae.safetensors", "lora": "Qwen-Image-Lightning-8steps-V1.0.safetensors"}
MODELS_DIR = Path("/var/lib/mnemo-comfyui/models")   # same as compose/ki/bilder.yml
# ADR-0155: Qwen-Image-Edit-2511 changes an existing picture by instruction
# ("make the ice cream pink") and keeps everything else. img2img (picture as
# start + new prompt) could not do that: colours stayed, unwanted objects came.
# Same text encoder and VAE as Qwen-Image (QWEN_FILES).
EDIT_FILES = {"unet": "qwen_image_edit_2511_fp8mixed.safetensors",
              "lora": "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors"}
EDIT_PIXELS = 1328 * 1328  # same area as Qwen-Image (1.76 MP); 1 MP looked soft on a phone (2026-12-06)
# Sharpening after an edit: Real-ESRGAN x2 (BSD-3, scripts/bilder-einrichten.sh)
# doubles the picture with real detail, then it is scaled to UPSCALE_PIXELS --
# sharp on a phone, still a handy size in the chat. Without the file the step is
# left out. Owner's feedback 2026-12-06: the 80s photo looked blurry.
UPSCALE_MODEL = "RealESRGAN_x2plus.pth"
UPSCALE_PIXELS = 4_000_000
REFERENCE_PIXELS = 1024 * 1024   # extra reference pictures of an edit ("image 2/3")
QWEN_STEPS = 8             # Lightning LoRA: 8 instead of ~50 steps, same look
QWEN_PIXELS = 1328 * 1328  # Qwen-Image's native size; other aspect ratios keep this area
MAX_SIDE = 1440            # FLUX: larger sizes cost memory and time for little gain
IMAGE_TIMEOUT = 300        # seconds for one picture incl. model loading
REPO = Path(__file__).resolve().parents[2]
VISION_MODEL = "qwen2.5vl:7b"   # reads sketches (same model as the webflyer agent's flyer reading)
# "Nähe zur Skizze" 1-5 -> denoise: 1 = only the idea, 5 = close to the lines.
# Tested 2026-12-06 with a black line sketch: 0.6 returned the bare lines without
# any colour, 0.8 kept the elements but moved them around -- the useful range is narrow.
SKETCH_DENOISE = {1: 0.95, 2: 0.88, 3: 0.82, 4: 0.77, 5: 0.72}
MAX_SKETCH_BYTES = 15 * 1024 ** 2
# 2026-12-05: images had garbled signs ("BONIEHHEIM" for a place name the
# translation turned into a sign) and odd extra objects from overloaded prompts.
# FLUX schnell can't spell and gets confused by long lists -- so: a short,
# concrete scene, place names only as atmosphere, no lettering unless asked for.
TRANSLATE_PROMPT = (
    "Turn the following image request into ONE short English prompt for an image generator "
    "(at most 45 words). Describe one clear, coherent scene: main subject first, then setting, "
    "light and style. Keep the user's details and wishes; do not invent extra objects, people or "
    "props. Place names describe the atmosphere only -- never put them on signs. Add NO signs, "
    "lettering, labels or text unless the request explicitly asks for written text; if it does, "
    "quote that text exactly and keep it short. Output only the prompt.\n\nRequest: ")

# SVG: the picture is traced into flat colour areas, so ask for exactly that look.
SVG_STYLE = (", flat vector illustration, clean bold shapes, limited colour palette, "
             "solid colours without gradients or texture, crisp edges")
# 2026-12-06: "Logo als SVG: ein Fahrradladen" came back as a street scene with a
# shop front -- the translation is told to describe "one coherent scene". For
# logos it must describe an emblem instead.
LOGO_WORDS = re.compile(r"logo|emblem|signet|icon|wappen|badge|abzeichen", re.IGNORECASE)
LOGO_HINT = ("This is a LOGO: describe a simple, centred logo design -- one bold symbol or emblem "
             "plus the requested lettering, on a pure white (#ffffff) background. Not a photo, not a scene, "
             "no surroundings. ")
VEKTOR_PYTHON = Path("/opt/mnemo-vektor/bin/python")   # pillow, numpy, scipy, vtracer (bilder-einrichten.sh)
VEKTOR_SCRIPT = REPO / "scripts" / "rag" / "vektorisieren.py"
VEKTOR_TIMEOUT = 180       # seconds; ~20 s for 1328x1328 on this host

_LOCK = threading.Lock()   # one image at a time: the GPU fits only one image model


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


def translate(prompt: str, hint: str = "") -> str:
    """German (or any) wish -> English image prompt; unloads the model afterwards.
    `hint` adds an instruction for the kind of picture (SVG logos, see generate_svg)."""
    if not hint and not re.search(r"[äöüßÄÖÜ]|\b(ein|eine|der|die|das|mit|und|auf|im)\b", prompt):
        return prompt  # already English enough
    try:
        r = _http(f"{OLLAMA}/api/generate", {"model": _chat_model(), "prompt": TRANSLATE_PROMPT.replace(
                      "Output only the prompt.", hint + "Output only the prompt.") + prompt,
                                              "stream": False, "think": False, "keep_alive": 0,
                                              "options": {"num_predict": 200, "temperature": 0.2}}, timeout=120)
        out = (r.get("response") or "").strip().strip('"')
        return out or prompt
    except Exception as exc:  # noqa: BLE001 -- untranslated still works, just worse
        print(f"[bild-bridge] Übersetzung fehlgeschlagen: {exc}", file=sys.stderr)
        return prompt


def sketch_prompt(sketch: bytes, wish: str, hint: str = "", mode: str = "skizze") -> str:
    """Sketch/picture + wish (any language) -> English image prompt, written by the
    vision model that SEES the picture. The chat model can't see pictures; a prompt
    from the wish alone would ignore what the picture shows.
    mode "skizze": a rough sketch becomes a finished design.
    mode "aendern": an existing picture with changes (ADR-0155) -- everything not
    mentioned must stay as it is, so the prompt describes the WHOLE picture."""
    if mode == "aendern":
        instruction = (
            "This is an existing picture. The owner wants these changes: "
            f"\"{wish}\"\n"
            "Write ONE English prompt (at most 70 words) for an image generator that describes the picture "
            "AFTER the changes: describe the whole picture in detail -- subject, composition, colours, style, "
            "every lettering quoted exactly -- keep everything that is not mentioned exactly as it is, and "
            "apply only the requested changes. Output only the prompt.")
    else:
        instruction = (
            "This picture is a rough sketch for a graphic. The owner says what to keep or change: "
            f"\"{wish}\"\n" + hint +
            "Write ONE English prompt (at most 60 words) for an image generator that describes the finished, "
            "polished design: the composition and elements of the sketch that should be kept, with the "
            "requested changes applied. Quote any lettering exactly. Output only the prompt.")
    try:
        r = _http(f"{OLLAMA}/api/chat", {"model": VISION_MODEL, "stream": False, "keep_alive": 0,
                                          "options": {"num_predict": 220, "temperature": 0.2},
                                          "messages": [{"role": "user", "content": instruction,
                                                        "images": [base64.b64encode(sketch).decode()]}]},
                  timeout=180)
        out = ((r.get("message") or {}).get("content") or "").strip().strip('"')
        return out or translate(wish, hint)
    except Exception as exc:  # noqa: BLE001 -- the wish alone still gives a picture
        print(f"[bild-bridge] Skizze lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return translate(wish, hint)


def unload_ollama() -> None:
    """Ask Ollama to unload every loaded model and wait until GPU memory is free."""
    for m in _http(f"{OLLAMA}/api/ps").get("models", []):
        _http(f"{OLLAMA}/api/generate", {"model": m["name"], "keep_alive": 0}, timeout=60)
    for _ in range(30):
        if not [m for m in _http(f"{OLLAMA}/api/ps").get("models", []) if m.get("size_vram")]:
            return
        time.sleep(1)


def _size(text: str, model: str) -> tuple[int, int]:
    """Requested size -> size for the model, multiples of 16 (latent grid).
    Qwen-Image keeps the aspect ratio at its native area (Open WebUI asks for
    1024x1024, Qwen looks best at 1328x1328); FLUX keeps the request, capped."""
    m = re.fullmatch(r"(\d+)x(\d+)", str(text or ""))
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1024, 1024)
    scale = (QWEN_PIXELS / (w * h)) ** 0.5 if model == "qwen-image" else min(1.0, MAX_SIDE / max(w, h))
    return max(256, int(w * scale) // 16 * 16), max(256, int(h * scale) // 16 * 16)


def workflow(model: str, prompt: str, width: int, height: int, prefix: str,
             sketch: str = "", denoise: float = 1.0) -> dict:
    """ComfyUI workflow; with `sketch` (file name in ComfyUI's input folder) the
    picture starts from the sketch instead of noise ("img2img"), `denoise`
    0.5-0.95 = how far it may move away from the sketch."""
    wf = _workflow_qwen(prompt, width, height, prefix) if model == "qwen-image" \
        else _workflow_flux(prompt, width, height, prefix)
    if sketch:
        latent, sampler, vae = ("8", "9", ["5", 0]) if model == "qwen-image" else ("4", "5", ["1", 2])
        pixels = QWEN_PIXELS if model == "qwen-image" else MAX_SIDE * MAX_SIDE // 2
        # The sketch keeps its aspect ratio at the model's usual picture area;
        # resolution_steps 16 = the latent grid both models need.
        wf["s1"] = {"class_type": "LoadImage", "inputs": {"image": sketch}}
        wf["s2"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": ["s1", 0], "upscale_method": "lanczos", "megapixels": round(pixels / 1e6, 2),
            "resolution_steps": 16}}
        wf[latent] = {"class_type": "VAEEncode", "inputs": {"pixels": ["s2", 0], "vae": vae}}
        wf[sampler]["inputs"]["denoise"] = denoise
    return wf


def _workflow_qwen(prompt: str, width: int, height: int, prefix: str) -> dict:
    """ComfyUI API workflow for Qwen-Image: separate model/text encoder/VAE, Lightning LoRA."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": QWEN_FILES["unet"], "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": QWEN_FILES["lora"],
                                                              "strength_model": 1.0}},
        "3": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["2", 0], "shift": 3.1}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": QWEN_FILES["clip"], "type": "qwen_image"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": QWEN_FILES["vae"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": prompt}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": ""}},
        "8": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "9": {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["6", 0], "negative": ["7", 0],
                                                   "latent_image": ["8", 0], "seed": random.randint(0, 2**31),
                                                   "steps": QWEN_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                   "scheduler": "simple", "denoise": 1.0}},
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["5", 0]}},
        "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": prefix}},
    }


def _workflow_flux(prompt: str, width: int, height: int, prefix: str) -> dict:
    """ComfyUI API workflow for FLUX schnell (single checkpoint with CLIP/T5/VAE)."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": FLUX_CHECKPOINT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": ""}},
        "4": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
                                                   "latent_image": ["4", 0], "seed": random.randint(0, 2**31),
                                                   "steps": FLUX_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                   "scheduler": "simple", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": prefix}},
    }


def _edit_installed() -> bool:
    return (MODELS_DIR / "diffusion_models" / EDIT_FILES["unet"]).exists() and \
        (MODELS_DIR / "loras" / EDIT_FILES["lora"]).exists() and _qwen_installed()


def _workflow_edit(instruction: str, picture: str, prefix: str, references: tuple[str, ...] = ()) -> dict:
    """ComfyUI workflow for Qwen-Image-Edit-2511 (8-step Lightning LoRA): the
    picture goes into the text encoder as reference AND is the starting latent,
    so the result keeps its size and everything the instruction doesn't touch.
    `references` (at most two file names) become "image 2" and "image 3" -- e.g.
    the original photo whose face the edited picture should take on."""
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": EDIT_FILES["unet"], "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": EDIT_FILES["lora"],
                                                              "strength_model": 1.0}},
        "3": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["2", 0], "shift": 3.1}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": QWEN_FILES["clip"], "type": "qwen_image"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": QWEN_FILES["vae"]}},
        "6": {"class_type": "LoadImage", "inputs": {"image": picture}},
        "7": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["6", 0], "upscale_method": "lanczos",
                                                                  "megapixels": round(EDIT_PIXELS / 1e6, 2),
                                                                  "resolution_steps": 16}},
        "8": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["4", 0], "prompt": instruction,
                                                                      "vae": ["5", 0], "image1": ["7", 0]}},
        "9": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"clip": ["4", 0], "prompt": "",
                                                                      "vae": ["5", 0], "image1": ["7", 0]}},
        # 2511: reference latents enter at timestep zero (ComfyUI's template for this model)
        "10": {"class_type": "FluxKontextMultiReferenceLatentMethod",
               "inputs": {"conditioning": ["8", 0], "reference_latents_method": "index_timestep_zero"}},
        "11": {"class_type": "FluxKontextMultiReferenceLatentMethod",
               "inputs": {"conditioning": ["9", 0], "reference_latents_method": "index_timestep_zero"}},
        "12": {"class_type": "VAEEncode", "inputs": {"pixels": ["7", 0], "vae": ["5", 0]}},
        "13": {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["10", 0], "negative": ["11", 0],
                                                    "latent_image": ["12", 0], "seed": random.randint(0, 2**31),
                                                    "steps": QWEN_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                    "scheduler": "simple", "denoise": 1.0}},
        "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["5", 0]}},
        "15": {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": prefix}},
    }
    if (MODELS_DIR / "upscale_models" / UPSCALE_MODEL).exists():
        wf["16"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALE_MODEL}}
        wf["17"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["16", 0], "image": ["14", 0]}}
        wf["18"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": ["17", 0], "upscale_method": "lanczos", "megapixels": UPSCALE_PIXELS / 1e6, "resolution_steps": 8}}
        wf["15"]["inputs"]["images"] = ["18", 0]
    # Extra reference pictures: only seen by the text encoder (the result keeps
    # picture 1's layout); ~1 MP each is enough to recognise a face.
    for nr, name in enumerate(references[:2], start=2):
        wf[f"r{nr}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        wf[f"rs{nr}"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [f"r{nr}", 0], "upscale_method": "lanczos", "megapixels": REFERENCE_PIXELS / 1e6,
            "resolution_steps": 16}}
        for kodierer in ("8", "9"):
            wf[kodierer]["inputs"][f"image{nr}"] = [f"rs{nr}", 0]
    return wf


EDIT_TRANSLATE_PROMPT = (
    "Turn the following change request for an existing picture into ONE short English instruction for an "
    "image editing model (imperative, at most 30 words, e.g. 'Change the ice cream colour to strawberry pink'). "
    "Only the requested change; quote any lettering exactly. Keep references to 'image 1', 'image 2', "
    "'image 3' exactly (image 1 = the picture to edit, the others = references, e.g. a face to copy). "
    "Output only the instruction.\n\nRequest: ")


def translate_edit(wish: str) -> str:
    """German (or any) change request -> short English edit instruction."""
    try:
        r = _http(f"{OLLAMA}/api/generate", {"model": _chat_model(), "prompt": EDIT_TRANSLATE_PROMPT + wish,
                                              "stream": False, "think": False, "keep_alive": 0,
                                              "options": {"num_predict": 120, "temperature": 0.2}}, timeout=120)
        return (r.get("response") or "").strip().strip('"') or wish
    except Exception as exc:  # noqa: BLE001 -- the edit model understands other languages, just less well
        print(f"[bild-bridge] Übersetzung (Änderung) fehlgeschlagen: {exc}", file=sys.stderr)
        return wish


def _qwen_installed() -> bool:
    return all((MODELS_DIR / sub / QWEN_FILES[key]).exists() for key, sub in
               (("unet", "diffusion_models"), ("clip", "text_encoders"), ("vae", "vae"), ("lora", "loras")))


def _model(requested) -> str:
    """Requested model, else the standard; Qwen-Image only when its files are there
    (bilder-einrichten.sh fetches them only for GPUs with enough memory) -- else FLUX."""
    model = requested if requested in ("qwen-image", "flux-schnell") else STANDARD_MODEL
    return model if model != "qwen-image" or _qwen_installed() else "flux-schnell"


def generate(prompt: str, size: str, model: str = STANDARD_MODEL, style: str = "", hint: str = "",
             sketch: bytes = b"", denoise: float = 1.0, mode: str = "skizze",
             references: tuple[bytes, ...] = ()) -> bytes:
    """One picture as PNG bytes; `style` (English) is appended after the translation,
    `hint` goes into the translation instruction. With `sketch` the vision model
    reads the sketch together with the wish and the picture starts from it."""
    width, height = _size(size, model)
    prefix = f"bridge-{int(time.time() * 1000)}"
    sketch_file = INPUT_DIR / f"{prefix}-skizze.png" if sketch else None
    edit = bool(sketch) and mode == "aendern" and _edit_installed()
    ref_files = [INPUT_DIR / f"{prefix}-ref{i}.png" for i in range(len(references[:2]))] if edit else []
    with _LOCK:
        if edit:
            english = translate_edit(prompt)
        else:
            english = (sketch_prompt(sketch, prompt, hint, mode) if sketch else translate(prompt, hint)) + style
        unload_ollama()
        if sketch_file:
            sketch_file.write_bytes(sketch)
        for datei, inhalt in zip(ref_files, references):
            datei.write_bytes(inhalt)
        try:
            wf = _workflow_edit(english, sketch_file.name, prefix, tuple(f.name for f in ref_files)) if edit else \
                workflow(model, english, width, height, prefix, sketch_file.name if sketch_file else "", denoise)
            pid = _http(f"{COMFY}/prompt", {"prompt": wf})["prompt_id"]
        except Exception:
            for datei in [sketch_file, *ref_files]:
                if datei:
                    datei.unlink(missing_ok=True)
            raise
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
                    print(f"[bild-bridge] {'qwen-image-edit' if edit else model} fertig: {english[:80]!r}", file=sys.stderr)
                    return data
                if hist and hist.get("status", {}).get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI: {json.dumps(hist['status'])[:300]}")
                time.sleep(1)
            raise TimeoutError("Bild nicht rechtzeitig fertig")
        finally:
            for datei in [sketch_file, *ref_files]:   # third-party rule: never left lying around
                if datei:
                    datei.unlink(missing_ok=True)
            try:  # GPU back to the chat model
                _http(f"{COMFY}/free", {"unload_models": True, "free_memory": True})
            except Exception:  # noqa: BLE001
                pass


def vectorize(png: bytes, colours: int = 14, detail: int = 3) -> str:
    """PNG bytes -> SVG text via vektorisieren.py (separate venv, keeps this file stdlib-only)."""
    if not VEKTOR_PYTHON.exists():
        raise RuntimeError("Vektorisierer fehlt -- sudo scripts/bilder-einrichten.sh ausführen")
    r = subprocess.run([str(VEKTOR_PYTHON), "-I", str(VEKTOR_SCRIPT), "--farben", str(colours),
                        "--detail", str(detail)],
                       input=png, capture_output=True, timeout=VEKTOR_TIMEOUT)
    if r.returncode != 0:
        raise RuntimeError("Vektorisieren fehlgeschlagen: " + r.stderr.decode(errors="replace")[-300:])
    return r.stdout.decode()


def generate_svg(prompt: str, size: str, colours: int, detail: int, kind: str = "", only_picture: bool = False,
                 sketch: bytes = b"", closeness: int = 3, mode: str = "skizze") -> dict:
    """Flat illustration -> SVG (plus the picture itself, for download).
    kind "logo" (or a logo word in the wish) draws an emblem instead of a scene.
    only_picture: just the PNG -- the logo page (scripts/jobs/logo_manager.py)
    vectorizes it itself, again and again while the sliders move."""
    hint = LOGO_HINT if kind == "logo" or (kind != "illustration" and LOGO_WORDS.search(prompt)) else ""
    # The hint alone gave grey grounds (2026-12-06); the English suffix after the
    # translation reaches the image model unchanged.
    if mode == "aendern":
        # Changing a picture: its look stays -- no flat-style or white-ground suffix.
        hint, style = "", ""
    else:
        style = SVG_STYLE + (", isolated on a pure white background" if hint else "")
    png = generate(prompt, size, _model(None), style, hint, sketch, SKETCH_DENOISE.get(closeness, 0.8), mode)
    result = {"png_b64": base64.b64encode(png).decode()}
    if not only_picture:
        result["svg"] = vectorize(png, colours, detail)
    return result


# --- HTTP --------------------------------------------------------------------
MAX_EDIT_BODY = 25 * 1024 ** 2   # multipart body of /v1/images/edits: one phone photo plus a few fields
PICTURE_MAGIC = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF")   # PNG, JPEG, WebP (RIFF....WEBP)


def parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], list[bytes]]:
    """Multipart form -> (text fields, file contents in order). The email parser
    of the standard library reads multipart/form-data well enough for the
    simple forms Open WebUI sends (aiohttp.FormData)."""
    nachricht = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    felder, dateien = {}, []
    for teil in nachricht.iter_parts():
        name = teil.get_param("name", header="content-disposition") or ""
        inhalt = teil.get_payload(decode=True) or b""
        if teil.get_filename():
            dateien.append(inhalt)
        else:
            felder[name] = inhalt.decode(errors="replace")
    return felder, dateien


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

    def _edit(self) -> None:
        """POST /v1/images/edits: change an uploaded picture by instruction (ADR-0167)."""
        laenge = int(self.headers.get("Content-Length") or 0)
        if not 0 < laenge <= MAX_EDIT_BODY:
            return self._json(413, {"error": {"message": "Bild fehlt oder ist größer als 25 MB"}})
        try:
            felder, dateien = parse_multipart(self.headers.get("Content-Type", ""), self.rfile.read(laenge))
        except Exception:  # noqa: BLE001 -- broken form: the client gets a plain 400
            return self._json(400, {"error": {"message": "ungültiges Formular"}})
        prompt = (felder.get("prompt") or "").strip()
        bild = dateien[0] if dateien else b""
        # Further pictures are references (Open WebUI sends image[] in the order the
        # model listed them): "make the face in picture 1 like in picture 2".
        vorlagen = tuple(d for d in dateien[1:3] if d.startswith(PICTURE_MAGIC))
        if not prompt or not bild.startswith(PICTURE_MAGIC):
            return self._json(400, {"error": {"message": "prompt und ein Bild (PNG/JPEG/WebP) nötig"}})
        try:
            # mode "aendern": Qwen-Image-Edit when installed, else img2img with the
            # vision model describing the changed picture (same as the logo page).
            images = [generate(prompt, felder.get("size") or "1024x1024", sketch=bild, mode="aendern",
                               references=vorlagen)
                      for _ in range(max(1, min(int(felder.get("n") or 1), 2)))]
        except Exception as exc:  # noqa: BLE001
            print(f"[bild-bridge] Bearbeiten fehlgeschlagen: {exc}", file=sys.stderr)
            return self._json(500, {"error": {"message": str(exc)}})
        self._json(200, {"created": int(time.time()),
                         "data": [{"b64_json": base64.b64encode(i).decode()} for i in images]})

    def do_GET(self):
        path = self.path.rstrip("/")
        if path in ("", "/health"):
            return self._json(200, {"status": "ok"})
        if path in ("/models", "/v1/models"):
            return self._json(200, {"object": "list", "data": [{"id": "qwen-image", "object": "model"},
                                                               {"id": "flux-schnell", "object": "model"},
                                                               {"id": "qwen-image-edit", "object": "model"}]})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.rstrip("/")
        if path in ("/images/edits", "/v1/images/edits"):
            return self._edit()
        if path not in ("/images/generations", "/v1/images/generations", "/v1/svg/generations"):
            return self._json(404, {"error": "not found"})
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "invalid JSON"})
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt:
            return self._json(400, {"error": "missing 'prompt'"})
        if path == "/v1/svg/generations":
            try:
                colours = max(2, min(int(payload.get("farben") or 14), 32))
                detail = max(1, min(int(payload.get("detail") or 3), 5))
                sketch = base64.b64decode(payload.get("skizze_b64") or "")
                if len(sketch) > MAX_SKETCH_BYTES or (sketch and not sketch.startswith((b"\x89PNG", b"\xff\xd8\xff"))):
                    return self._json(400, {"error": {"message": "Skizze: nur PNG/JPEG bis 15 MB"}})
                closeness = max(1, min(int(payload.get("naehe") or 3), 5))
                return self._json(200, generate_svg(prompt, payload.get("size", "1024x1024"), colours, detail,
                                                    str(payload.get("art") or ""), bool(payload.get("nur_vorlage")),
                                                    sketch, closeness,
                                                    "aendern" if payload.get("modus") == "aendern" else "skizze"))
            except Exception as exc:  # noqa: BLE001
                print(f"[bild-bridge] SVG-Fehler: {exc}", file=sys.stderr)
                return self._json(500, {"error": {"message": str(exc)}})
        try:
            images = [generate(prompt, payload.get("size", "1024x1024"), _model(payload.get("model")))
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
