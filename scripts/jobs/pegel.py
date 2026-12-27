# =============================================================================
# pegel.py -- bring speech to one loudness without changing its sound (ADR-0212)
# -----------------------------------------------------------------------------
# OmniVoice takes over the loudness of its reference recording, so a quiet
# recording gave barely audible answers (2026-12-26). One constant gain per file:
# no compression and no single-pass loudnorm, both would alter how the voice sounds.
# Used by: ha_tts.py and rag/tts_server.py (every spoken answer), stimmen_manager.py (recordings),
#          job_api.py (answers for the terminal, also from the fallback voice).
# Needs numpy; the callers treat a failure as "leave the sound as it is".
# =============================================================================
from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

SPRACHE_DBFS = -18.0       # level of the speech itself, pauses not counted
SPITZE_DBFS = -2.0         # peaks never go above this
HUB_MAX_DB = 35.0          # more would only raise noise
STILLE_DBFS = -60.0        # quieter than this is no speech: leave it alone


def rahmen_dbfs(x, rate: int):
    """Level in dBFS of every 20 ms frame of a float signal."""
    import numpy as np
    n = rate // 50
    return 20 * np.log10(np.sqrt((x[: len(x) // n * n].reshape(-1, n) ** 2).mean(axis=1)) + 1e-6)


def hub_db(x, rate: int) -> float:
    """The constant gain in dB that brings this speech to SPRACHE_DBFS."""
    import numpy as np
    if len(x) < rate // 10:
        return 0.0
    db = rahmen_dbfs(x, rate)
    if db.max() < STILLE_DBFS:
        return 0.0
    laut = db[db > db.max() - 25]
    sprache = 10 * np.log10((10 ** (laut / 10)).mean())
    spitze = 20 * np.log10(np.abs(x).max())
    return float(min(SPRACHE_DBFS - sprache, SPITZE_DBFS - spitze, HUB_MAX_DB))


def wav_angleichen(wav: Path) -> None:
    """Level a 16-bit mono WAV file in place."""
    import numpy as np
    with wave.open(str(wav)) as w:
        p = w.getparams()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    faktor = 10 ** (hub_db(x, p.framerate) / 20)
    with wave.open(str(wav), "wb") as w:
        w.setparams(p)
        w.writeframes(np.round(x * faktor * 32767).astype(np.int16).tobytes())


def filterkette(audio: bytes, tempo: float = 1.0) -> str | None:
    """ffmpeg audio filters that bring this speech to the common level and rate, or None
    when nothing is to be changed (within 1 dB) or the sound cannot be read."""
    import numpy as np
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    roh = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "pipe:1"], input=audio, capture_output=True, timeout=30)
    if roh.returncode:
        return None
    hub = hub_db(np.frombuffer(roh.stdout, dtype=np.float32), 16000)
    if abs(hub) < 1 and tempo == 1.0:
        return None
    return f"volume={hub:.1f}dB,atempo={tempo:.2f}"


def ton_angleichen(audio: bytes, tempo: float = 1.0) -> tuple[bytes, str] | None:
    """Level encoded speech (MP3, WAV, ...) and let it speak faster or slower (ffmpeg's
    atempo keeps the pitch). Returns (mp3, type), or None when nothing is to be changed
    or it cannot be processed -- then use the original."""
    kette = filterkette(audio, tempo)
    if not kette:
        return None
    neu = subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
                          "-af", kette, "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                         input=audio, capture_output=True, timeout=30)
    return (neu.stdout, "audio/mpeg") if neu.returncode == 0 and neu.stdout else None
