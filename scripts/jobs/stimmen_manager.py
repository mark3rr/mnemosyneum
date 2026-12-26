#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum
# -----------------------------------------------------------------------------
# File        : scripts/jobs/stimmen_manager.py
# Purpose     : Own voices from a recording (ADR-0212). OmniVoice clones a voice
#               from a reference recording: a folder
#               <stimmen>/<lang>/<name>/ with ref.wav + ref.txt (the transcript
#               of the recording). A cloned voice has a FIXED timbre, so answers
#               sound the same from sentence to sentence -- unlike the built-in
#               "described" voice (instruct.txt), which OmniVoice re-synthesises
#               each time and therefore drifts a little per sentence.
# Runs in     : the Job API (host, root -> may write the shared voice folder and
#               restart the OmniVoice container so it rescans).
# Storage     : services/smarthome/sprache/omnivoice/stimmen/<lang>/<name>/
#               (mounted into wyoming-omnivoice as /data/stimmen). Recordings are
#               the owner's own data; they live only on the server (not in Git --
#               the stimmen tree is gitignored -- and never on the web).
# Selection   : config/mnemo/stimme.json {"voice": <name>}; ha_tts reads it so the
#               terminal/voice/Mac answer in the chosen voice.
# Decision    : ADR-0212.
# =============================================================================
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from sprache import t

REPO = Path(__file__).resolve().parents[2]
STIMMEN = REPO / "services" / "smarthome" / "sprache" / "omnivoice" / "stimmen"
STANDARD_SPRACHE = "de_DE"                 # new cloned voices go here
CFG = REPO / "config" / "mnemo" / "stimme.json"   # the chosen answer voice
CONTAINER = "wyoming-omnivoice"
RESERVIERT = {"omnivoice"}                 # OmniVoice's built-in speaker name
_MAX_AUDIO = 8 * 1024 * 1024               # ~ up to a minute of WAV
_lock = threading.Lock()


class StimmeFehler(ValueError):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:32]
    return s


def _reload() -> None:
    """Make OmniVoice rescan the voice folder. It reloads on restart; voice
    changes are rare (an admin action), so a restart is the reliable way."""
    ff = shutil.which("docker")
    if ff:
        try:
            subprocess.run([ff, "restart", CONTAINER], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass


def gewaehlt() -> str:
    try:
        return str(json.loads(CFG.read_text()).get("voice") or "")
    except (OSError, ValueError):
        return ""


def liste() -> dict:
    """All voices on disk: name, kind (clone/instruct), which one is chosen."""
    gew = gewaehlt()
    stimmen = []
    if STIMMEN.is_dir():
        for lang_dir in sorted(p for p in STIMMEN.iterdir() if p.is_dir()):
            for d in sorted(p for p in lang_dir.iterdir() if p.is_dir()):
                if (d / "ref.wav").is_file() and (d / "ref.txt").is_file():
                    art = "klon"
                elif (d / "instruct.txt").is_file():
                    art = "beschrieben"
                else:
                    continue
                stimmen.append({"name": d.name, "sprache": lang_dir.name,
                                "art": art, "gewaehlt": d.name == gew})
    return {"stimmen": stimmen, "gewaehlt": gew}


def erstellen(name: str, text: str, audio: bytes) -> dict:
    """Create a cloned voice from a recording: write ref.wav (16 kHz mono via
    ffmpeg) + ref.txt, then reload OmniVoice. `text` is what is spoken in the
    recording (OmniVoice needs it to clone)."""
    slug = _slug(name)
    if not slug or slug in RESERVIERT:
        raise StimmeFehler(t("Bitte einen Namen angeben (Buchstaben/Ziffern).",
                             "Please give a name (letters/digits)."))
    text = (text or "").strip()
    if len(text) < 3:
        raise StimmeFehler(t("Bitte den gesprochenen Text der Aufnahme eingeben.",
                             "Please enter the text spoken in the recording."))
    if not audio or len(audio) > _MAX_AUDIO:
        raise StimmeFehler(t("Aufnahme fehlt oder ist zu groß.", "Recording missing or too large."))
    ff = shutil.which("ffmpeg")
    if not ff:
        raise StimmeFehler(t("Audioumwandlung nicht verfügbar.", "Audio conversion unavailable."), 503)
    ziel = STIMMEN / STANDARD_SPRACHE / slug
    with _lock:
        ziel.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".in") as src:
            src.write(audio)
            src.flush()
            p = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y",
                                "-i", src.name, "-ac", "1", "-ar", "16000",
                                str(ziel / "ref.wav")], capture_output=True, timeout=60)
        if p.returncode != 0 or not (ziel / "ref.wav").is_file():
            shutil.rmtree(ziel, ignore_errors=True)
            raise StimmeFehler(t("Aufnahme nicht lesbar.", "Recording not readable."))
        (ziel / "ref.txt").write_text(text, encoding="utf-8")
    _reload()
    return {"name": slug, "art": "klon"}


def loeschen(name: str) -> dict:
    slug = _slug(name)
    if not slug or slug in RESERVIERT:
        raise StimmeFehler(t("Diese Stimme kann nicht gelöscht werden.", "This voice cannot be deleted."))
    entfernt = False
    with _lock:
        for lang_dir in (p for p in STIMMEN.iterdir() if p.is_dir()) if STIMMEN.is_dir() else []:
            d = lang_dir / slug
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                entfernt = True
        if gewaehlt() == slug:               # chosen voice gone -> back to default
            try:
                CFG.unlink()
            except OSError:
                pass
    if entfernt:
        _reload()
    return {"geloescht": entfernt, "name": slug}


def waehlen(name: str) -> dict:
    """Pick the answer voice (what the terminal/voice/Mac speaks). Empty name
    resets to the Assist pipeline default."""
    slug = _slug(name)
    if slug and not any(s["name"] == slug for s in liste()["stimmen"]):
        raise StimmeFehler(t("Stimme nicht gefunden.", "Voice not found."), 404)
    CFG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CFG.with_suffix(".tmp")
    tmp.write_text(json.dumps({"voice": slug}, ensure_ascii=False))
    os.replace(tmp, CFG)
    return {"gewaehlt": slug}
