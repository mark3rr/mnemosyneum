# =============================================================================
# vorlesefluss.py -- read an answer aloud while it is still being spoken (ADR-0207)
# -----------------------------------------------------------------------------
# The Mnemo-Terminal waited for the whole sound of an answer: 38 s for a recipe of
# 136 s. Here the text is cut at sentence ends and each piece becomes sound on its own;
# the terminal gets ONE continuous WAV of which every piece is sent as soon as it exists.
#
# The sound is IMA ADPCM, 16 kHz mono, in blocks of BLOCK bytes that each decode on
# their own. So pieces can simply follow each other, as long as every piece fills its
# last block -- it is padded with silence.
#
# Used by: job_api.py (POST /v1/terminal/sprache?stimme=1&fluss=1). Needs ffmpeg.
# =============================================================================
from __future__ import annotations

import io
import re
import shutil
import struct
import subprocess
import wave

RATE = 16000
BLOCK = 1024                               # bytes; the firmware takes up to this
WERTE_JE_BLOCK = (BLOCK - 4) * 2 + 1       # first value in the block head, two per byte after it
ERSTE_LAENGE = 60                          # characters, about 4 s of speech: soon there, and
MAX_LAENGE = 350                           # long enough to finish the next, larger piece meanwhile


def stuecke(text: str) -> list[str]:
    """Cut at sentence ends into growing pieces, like the Mac app (Vorlesen.swift). Growing,
    because every cut costs a little of the natural melody."""
    saetze = [s for s in (t.strip() for t in re.split(r"(?<=[.!?…:;])(?<!\d\.)(?<!\b\w\.)\s+|\n+", text)) if re.search(r"\w", s)]   # "---" is nothing to say
    teile, stueck, grenze = [], "", ERSTE_LAENGE
    for satz in (kurz for s in saetze for kurz in _hoechstens(s)):
        if stueck and len(stueck) + 1 + len(satz) > grenze:
            teile.append(stueck)
            grenze = min(MAX_LAENGE, max(ERSTE_LAENGE, len(stueck)) * 5 // 2)
            stueck = satz
        else:
            stueck = f"{stueck} {satz}".strip()
    return [*teile, stueck] if stueck else teile


def _hoechstens(satz: str) -> list[str]:
    """A sentence longer than MAX_LAENGE is cut at a comma or a space."""
    aus = []
    while len(satz) > MAX_LAENGE:
        schnitt = max(satz.rfind(", ", 0, MAX_LAENGE) + 1, 0) or satz.rfind(" ", 0, MAX_LAENGE)
        schnitt = schnitt if schnitt > 0 else MAX_LAENGE
        aus.append(satz[:schnitt].strip())
        satz = satz[schnitt:].strip()
    return [*aus, satz] if satz else aus


def kopf() -> bytes:
    """Head of an endless IMA ADPCM WAV. The length is not known yet; the largest signed
    number says "very long" to every player."""
    lang = 0x7FFFFFFF
    fmt = struct.pack("<HHIIHHHH", 0x11, 1, RATE, RATE * BLOCK // WERTE_JE_BLOCK, BLOCK, 4, 2, WERTE_JE_BLOCK)
    return b"RIFF" + struct.pack("<I", lang) + b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", lang - 60)


def bloecke(wav: bytes) -> bytes:
    """A 16 kHz mono 16-bit WAV as whole IMA blocks, without a head. Raises on failure."""
    with wave.open(io.BytesIO(wav)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("unerwartetes Tonformat")
        pcm = w.readframes(w.getnframes())
    fehlt = -(len(pcm) // 2) % WERTE_JE_BLOCK
    r = subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
                        "-c:a", "adpcm_ima_wav", "-block_size", str(BLOCK), "-fflags", "+bitexact", "-f", "wav", "pipe:1"],
                       input=pcm + b"\0\0" * fehlt, capture_output=True, timeout=30)
    if r.returncode:
        raise ValueError("ffmpeg: " + r.stderr.decode("utf-8", "replace")[:200])
    daten = r.stdout[r.stdout.index(b"data") + 8:]
    ganze = (len(pcm) // 2 + fehlt) // WERTE_JE_BLOCK * BLOCK
    if len(daten) < ganze:
        raise ValueError("Ton unvollständig")
    return daten[:ganze]
