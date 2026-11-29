#!/usr/bin/env python3
# Lädt die gemeinsamen Trainingsdaten einmalig: Raumhall (RIR), Hintergrund-
# geräusche (FMA, AudioSet) und die vorberechneten Negativ-Datensätze.
# Quelle: microWakeWord basic_training_notebook (Zellen 4 und 8).
# Aufruf mit dem venv-Python: ./venv/bin/python download_shared.py
import os, subprocess, sys
from pathlib import Path
import numpy as np, scipy.io.wavfile, datasets
from tqdm import tqdm

BASE = Path("/Mnemosyneum/generated/wakeword"); os.chdir(BASE)


def rirs():
    out = Path("mit_rirs")
    if out.exists():
        print("mit_rirs: vorhanden"); return
    out.mkdir()
    ds = datasets.load_dataset("davidscripka/MIT_environmental_impulse_responses", split="train", streaming=True)
    for row in tqdm(ds, desc="RIR"):
        name = row["audio"]["path"].split("/")[-1]
        scipy.io.wavfile.write(out / name, 16000, (row["audio"]["array"] * 32767).astype(np.int16))


def _to16k(glob_dir, pattern, out_name):
    out = Path(out_name)
    if out.exists():
        print(f"{out_name}: vorhanden"); return
    out.mkdir()
    files = [str(p) for p in Path(glob_dir).glob(pattern)]
    if not files:
        print(f"{out_name}: keine Quelldateien ({glob_dir}/{pattern}) -- übersprungen"); return
    ds = datasets.Dataset.from_dict({"audio": files}).cast_column("audio", datasets.Audio(sampling_rate=16000))
    for row in tqdm(ds, desc=out_name):
        name = Path(row["audio"]["path"]).name.rsplit(".", 1)[0] + ".wav"
        scipy.io.wavfile.write(out / name, 16000, (row["audio"]["array"] * 32767).astype(np.int16))


def fma():
    if not Path("fma/fma_small").exists():
        Path("fma").mkdir(exist_ok=True)
        subprocess.run(["wget", "-q", "-O", "fma/fma_xs.zip",
                        "https://huggingface.co/datasets/mchl914/fma_xsmall/resolve/main/fma_xs.zip"], check=True)
        subprocess.run(["unzip", "-q", "fma_xs.zip"], cwd="fma", check=True)
    _to16k("fma/fma_small", "**/*.mp3", "fma_16k")


def audioset():
    # Nur EIN Teil (bal_train09) -- reicht als Hintergrund, hält den Download klein.
    if not Path("audioset/audio").exists():
        Path("audioset").mkdir(exist_ok=True)
        try:
            subprocess.run(["wget", "-q", "-O", "audioset/bal_train09.tar",
                            "https://huggingface.co/datasets/agkphysics/AudioSet/resolve/main/data/bal_train09.tar"], check=True)
            subprocess.run(["tar", "-xf", "bal_train09.tar"], cwd="audioset", check=True)
        except subprocess.CalledProcessError:
            print("audioset: Download fehlgeschlagen -- weiter nur mit FMA"); return
    _to16k("audioset/audio", "**/*.flac", "audioset_16k")


def negatives():
    out = Path("negative_datasets")
    root = "https://huggingface.co/datasets/kahrendt/microwakeword/resolve/main/"
    out.mkdir(exist_ok=True)
    for fname in ("dinner_party.zip", "dinner_party_eval.zip", "no_speech.zip", "speech.zip"):
        ziel = out / fname.replace(".zip", "")
        if ziel.exists():
            print(f"negatives/{ziel.name}: vorhanden"); continue
        subprocess.run(["wget", "-q", "-O", str(out / fname), root + fname], check=True)
        subprocess.run(["unzip", "-q", str(out / fname), "-d", str(out)], check=True)
        (out / fname).unlink(missing_ok=True)


if __name__ == "__main__":
    rirs(); fma(); audioset(); negatives()
    print("FERTIG gemeinsame Daten")
