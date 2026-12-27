"""Mnemosyneum Voice Dialog MVP (ADR-0038, Sprint 011; voice
management ADR-0053, Sprint 017).

Sprache -> STT -> Retrieval -> LLM -> TTS -> Sprachausgabe, entirely
local/open-source: faster-whisper (STT, `base` model) and Piper (TTS).
File-based I/O -- this environment has no microphone/speaker hardware
or ALSA tooling, so input/output are WAV files, consistent with
ADR-0034/ADR-0039's design (this module IS the "Ollama (already
running)" + a new local STT/TTS pair sitting below whatever front end
-- Alexa or otherwise -- eventually calls it; no Alexa-specific code
here at all, per that design's explicit layering).

Since ADR-0053, the active voice is no longer a single hardcoded file:
any `.onnx`/`.onnx.json` pair dropped into `VOICE_MODEL_DIR` is picked
up automatically (`list_voices()`), and callers (the TTS bridge, in
practice) pass a `voice` id per request (`resolve_voice_path()`) --
this is what lets Open WebUI's own voice dropdown pick any installed
Piper voice without a code change or service restart. `DEFAULT_VOICE_ID`
is only the fallback for callers that don't name a voice (`mnemo
voice`) or name one that no longer exists on disk.

No wake word (deliberately out of scope, per Sprint 011's own Aufgabe
3 instructions). No live audio device support -- a real microphone/
speaker integration is future work (`docs/TODO.md`).
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import core

VOICE_MODEL_DIR = core.REPO_ROOT / "services" / "voice" / "piper-voices"
# Thorsten (Piper) is the fallback voice since 2026-11-15 (ADR-0115 addendum):
# used when no central voice is configured and whenever OmniVoice is
# unreachable. The answer voice itself is chosen centrally (ADR-0139), see
# docs/wiki/04-betrieb/tts-stimme-wechseln.md.
PIPER_FALLBACK_VOICE_ID = "de_DE-thorsten-medium"
# The default can be overridden centrally: "stimme" in config/mnemo/ki-modelle.json
# (e.g. "omnivoice-lena"); without that entry Thorsten stays the default.
DEFAULT_VOICE_ID = core.ki_modelle_roh().get("stimme") or PIPER_FALLBACK_VOICE_ID
WHISPER_MODEL_SIZE = "base"
# The one answer voice for everything that speaks, chosen on the page "Eigene Stimme" (ADR-0212).
ANTWORTSTIMME = core.REPO_ROOT / "config" / "mnemo" / "stimme.json"

# --- OmniVoice (optional, Wyoming service wyoming-omnivoice) ------------------
# Natural voices described in words or cloned (one folder per voice under
# stimmen/de_DE/). Offered as voice ids "omnivoice-<name>". On a GPU a
# sentence takes ~1.5 s (CPU: ~18 s, too slow as an answer voice).
OMNIVOICE_PREFIX = "omnivoice-"
OMNIVOICE_ADDR = (os.environ.get("MNEMO_OMNIVOICE_HOST", "127.0.0.1"),
                  int(os.environ.get("MNEMO_OMNIVOICE_PORT", "10201")))
OMNIVOICE_VOICE_DIR = core.REPO_ROOT / "services" / "smarthome" / "sprache" / "omnivoice" / "stimmen" / "de_DE"


def gewaehlte_stimme() -> str | None:
    """The chosen answer voice as a voice id, or None. Read on every call: a change
    applies at once, without restarting the service."""
    try:
        name = str(json.loads(ANTWORTSTIMME.read_text()).get("voice") or "")
    except (OSError, ValueError, AttributeError):
        return None
    return OMNIVOICE_PREFIX + name if name else None


def list_voices() -> list[dict[str, str]]:
    """Installed Piper voices (`.onnx` + matching `.onnx.json` pairs).

    Scans the directory fresh on every call (not cached at import/
    process-start time) so a newly installed voice file shows up
    immediately -- in Open WebUI's voice dropdown, in particular --
    without restarting the TTS bridge.
    """
    voices = []
    for onnx_path in sorted(VOICE_MODEL_DIR.glob("*.onnx")):
        if onnx_path.with_suffix(".onnx.json").exists():
            voices.append({"id": onnx_path.stem, "name": onnx_path.stem})
    if OMNIVOICE_VOICE_DIR.is_dir():
        for folder in sorted(p for p in OMNIVOICE_VOICE_DIR.iterdir() if p.is_dir()):
            voices.append({"id": OMNIVOICE_PREFIX + folder.name, "name": f"{folder.name} (OmniVoice)"})
    return voices


def resolve_voice_path(voice_id: str | None) -> Path:
    """Map a requested voice id to an installed model file.

    Falls back to `DEFAULT_VOICE_ID` if no id was given, or if the
    given id doesn't match a currently installed voice (e.g. a stale
    `audio.tts.voice` value left over from a since-removed voice file)
    -- callers should never hard-fail just because of an unknown voice
    name, the same way an unknown OpenAI voice name wouldn't take down
    a real OpenAI TTS integration.
    """
    installed = {v["id"] for v in list_voices()}
    resolved_id = voice_id if voice_id in installed else PIPER_FALLBACK_VOICE_ID
    return VOICE_MODEL_DIR / f"{resolved_id}.onnx"


# faster-whisper's `base` model, tested with real synthesized audio,
# reliably mis-transcribed "Mnemosyneum" ("Was ist Mnemosyneum?" ->
# "Was ist eine Mosegnung?") -- an invented project name has no
# support in the model's training vocabulary. `initial_prompt` (a
# genuine, documented Whisper decoding-bias feature, not a hack) fixed
# this in direct testing: the same audio transcribed correctly once
# the prompt primed the decoder with the word.
_VOCABULARY_HINT = "Mnemosyneum ist ein lokales Wissenssystem."


_whisper_model = None


def _get_whisper_model():
    # Sprint 020 (performance audit): transcribe() used to construct a
    # fresh WhisperModel on every call -- measured via real profiling
    # to mean every STT request pays full model-load cost (disk read +
    # int8 weight init), not just inference. faster-whisper's own model
    # object is stateless/reusable across transcribe() calls, so a
    # process-lifetime singleton is safe: this module already runs
    # inside long-lived contexts only (mnemo-tts-bridge.service-style
    # daemons, job processes), never a short-lived one-shot script where
    # caching would leak into a program that exits immediately anyway.
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel

        _whisper_model = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
    return _whisper_model


def transcribe(audio_path: Path) -> str:
    model = _get_whisper_model()
    segments, _info = model.transcribe(
        str(audio_path), language="de", initial_prompt=_VOCABULARY_HINT,
    )
    return " ".join(seg.text.strip() for seg in segments).strip()


def _wyoming_event(sock: socket.socket, kind: str, data: dict) -> None:
    raw = json.dumps(data).encode()
    sock.sendall(json.dumps({"type": kind, "data_length": len(raw)}).encode() + b"\n" + raw)


def _omnivoice_synthesize(text: str, out_path: Path, name: str) -> None:
    """Speak via the Wyoming protocol (JSON header line + data + payload)."""
    with socket.create_connection(OMNIVOICE_ADDR, timeout=60) as sock:
        stream = sock.makefile("rb")
        _wyoming_event(sock, "synthesize", {"text": text, "voice": {"name": name}})
        audio, rate, width, channels = b"", 24000, 2, 1
        while True:
            header = json.loads(stream.readline() or b"{}")
            if not header:
                raise RuntimeError("OmniVoice: Verbindung vorzeitig beendet")
            data = header.get("data") or {}
            if header.get("data_length"):
                data = json.loads(stream.read(header["data_length"]))
            payload = stream.read(header["payload_length"]) if header.get("payload_length") else b""
            if header["type"] == "audio-start":
                rate, width, channels = data.get("rate", rate), data.get("width", width), data.get("channels", channels)
            elif header["type"] == "audio-chunk":
                audio += payload
            elif header["type"] == "audio-stop":
                break
    if not audio:
        raise RuntimeError("OmniVoice: keine Audiodaten")
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(audio)


def synthesize(text: str, out_path: Path, voice: str | None = None) -> None:
    voice = voice or gewaehlte_stimme() or DEFAULT_VOICE_ID
    if voice.startswith(OMNIVOICE_PREFIX):
        try:
            _omnivoice_synthesize(text, out_path, voice[len(OMNIVOICE_PREFIX):])
            return
        except (OSError, RuntimeError, ValueError) as exc:
            # OmniVoice down or overloaded: speak with Piper rather than not at all.
            print(f"OmniVoice nicht verfügbar ({exc}) -- Piper-Fallback", file=sys.stderr)
            voice = PIPER_FALLBACK_VOICE_ID
    piper_voice = resolve_voice_path(voice)
    if not piper_voice.exists():
        raise FileNotFoundError(
            f"Piper-Stimme nicht gefunden: {piper_voice} -- keine Stimme "
            f"unter {VOICE_MODEL_DIR} installiert, siehe docs/wiki/"
            "04-betrieb/tts-stimme-wechseln.md, Abschnitt 'Neue Stimme "
            "installieren'."
        )
    proc = subprocess.run(
        # Piper normalises to full scale (peak 32767, measured); on small
        # speakers such as the iPhone's that clipped audibly ("crackling").
        # 0.7 leaves headroom, similar to OmniVoice's level.
        ["python3", "-m", "piper", "-m", str(piper_voice), "-f", str(out_path), "--volume", "0.7"],
        input=text, capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Piper TTS fehlgeschlagen: {proc.stderr}")


def run_voice_dialog(audio_in: Path, audio_out: Path) -> dict:
    question = transcribe(audio_in)
    # core.answer() (ADR-0042) is the one shared grounded-answer
    # implementation -- consolidated in Sprint 012 from what used to be
    # a near-duplicate copy of this exact search -> expand -> prompt ->
    # Ollama sequence living here and in cli.py separately.
    result = core.answer(question, spoken=True)
    synthesize(result["answer"], audio_out)
    return {
        "question": question,
        "answer": result["answer"],
        "sources": [f"{h.title} ({h.source_uri})" for h in result["hits"]],
        "audio_out": str(audio_out),
    }
