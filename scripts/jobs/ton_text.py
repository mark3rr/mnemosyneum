#!/usr/bin/env python3
"""Sound library: write down what is said, with the time of every word (ADR-0225).

  python3 ton_text.py <work folder> <model folder> cuda|cpu
Reads ton.m4a, writes text.json [{von, bis, text, w: [[von, bis, word, certainty]]}] and
text_stand.json {stand: laeuft|fertig|keiner|fehlt, bis}.

A file of its own because it runs in two places (ton_manager.py): in the whisper container on
the graphics card (27 minutes of podcast in 24 seconds) or, without one, in the same sandbox
as ton_worker.py on the processor. Neither has a network. No text goes to the log.
"""
import json
import os
import re
import sys
import time
from pathlib import Path


def schreiben(pfad: Path, inhalt) -> None:
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps(inhalt, ensure_ascii=False))
    tmp.replace(pfad)


def saetze(woerter: list) -> list:
    """Words -> sentences with exact times, so that one tap selects one sentence."""
    zeilen, zeile = [], []
    for w in woerter:
        # A new sentence also begins after a pause: another voice, or the next sound.
        if zeile and w[0] - zeile[-1][1] > 1.0:
            zeilen.append(zeile)
            zeile = []
        zeile.append(w)
        if re.search(r"[.!?…]$", w[2]):
            zeilen.append(zeile)
            zeile = []
    if zeile:
        zeilen.append(zeile)
    return [{"von": z[0][0], "bis": z[-1][1], "text": " ".join(w[2] for w in z), "w": z} for z in zeilen]


def main() -> int:
    ordner, modellordner, geraet = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    stand = ordner / "text_stand.json"
    schreiben(stand, {"stand": "laeuft", "bis": 0})
    try:
        from faster_whisper import BatchedInferencePipeline, WhisperModel
        modell = WhisperModel(modellordner, device=geraet, compute_type="int8_float16" if geraet == "cuda" else "int8",
                              cpu_threads=max(2, (os.cpu_count() or 4) // 2))
        if geraet == "cuda":
            abschnitte, _ = BatchedInferencePipeline(modell).transcribe(str(ordner / "ton.m4a"), batch_size=8, word_timestamps=True)
        else:
            abschnitte, _ = modell.transcribe(str(ordner / "ton.m4a"), vad_filter=True, beam_size=1, word_timestamps=True)
        woerter, zuletzt = [], 0.0
        for a in abschnitte:
            woerter += [[round(float(w.start), 2), round(float(w.end), 2), w.word.strip(), round(float(w.probability), 2)] for w in a.words or []]
            if (ordner / "stopp").exists():
                break
            if time.time() - zuletzt > 2:
                zuletzt = time.time()
                schreiben(ordner / "text.json", saetze(woerter))
                schreiben(stand, {"stand": "laeuft", "bis": round(float(a.end))})
        schreiben(ordner / "text.json", saetze(woerter))
        schreiben(stand, {"stand": "fertig" if woerter else "keiner"})
        return 0
    except Exception:  # noqa: BLE001 -- the text is an extra; the reason could name the content
        schreiben(stand, {"stand": "fehlt"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
