#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- Allgemeines Wake-Word-Training (synthetisch + ECHTE Stimmen)
# -----------------------------------------------------------------------------
# Datei : generated/wakeword/train_wakeword.py
# Zweck : Ein Weckwort-Modell trainieren und dabei die ECHTEN Aufnahmen aus
#         der Aufnahmeseite (samples_real/<wort>/<person>/) mit einbeziehen --
#         hoeher gewichtet und staerker augmentiert, weil wenige, aber sehr
#         wertvolle Beispiele (eure Stimmen, euer Raum, euer Mikrofon).
#         So kann sich spaeter jede*r ein EIGENES Weckwort antrainieren:
#           python3 train_wakeword.py <id> "<tts-text>" "<Anzeige>" "<echt-ordner>"
#         z. B.  python3 train_wakeword.py nemo_echt nemo Nemo nemo
# Device: Trainings-Schritt auf GPU (entlaedt davor kurz das Chat-Modell);
#         Beispielerzeugung + Spektrogramme CPU (GPU bleibt derweil frei).
# =============================================================================
import os, sys, json, shutil, subprocess
from pathlib import Path

BASE = Path("/Mnemosyneum/generated/wakeword"); os.chdir(BASE)
ENV_CPU = {**os.environ, "CUDA_VISIBLE_DEVICES": ""}


def _nvidia_libs() -> str:
    """LD_LIBRARY_PATH fuer die CUDA-Libs der nvidia-pip-Pakete im venv (per glob)."""
    import glob
    dirs = glob.glob(str(BASE / "venv/lib/python*/site-packages/nvidia/*/lib"))
    return ":".join(dirs + [os.environ.get("LD_LIBRARY_PATH", "")])


ENV_GPU = {**os.environ, "TF_FORCE_GPU_ALLOW_GROWTH": "true", "TF_CPP_MIN_LOG_LEVEL": "1",
           "LD_LIBRARY_PATH": _nvidia_libs()}

WID = sys.argv[1] if len(sys.argv) > 1 else "nemo_echt"
TTS_TEXT = sys.argv[2] if len(sys.argv) > 2 else "nemo"
ANZEIGE = sys.argv[3] if len(sys.argv) > 3 else "Nemo"
ECHT_SLUG = sys.argv[4] if len(sys.argv) > 4 else "nemo"   # Ordner unter samples_real/
MAX_SAMPLES = 2000
TRAIN_STEPS = 20000
MAX_SPEAKERS = 200

samples_dir = BASE / f"samples_{WID}"          # synthetische Positive
echt_flach = BASE / f"samples_{WID}_echt"      # echte Positive (flach gesammelt)
neg_flach = BASE / f"samples_{WID}_negativ"    # echte Negative (flach gesammelt)
feat_dir = BASE / f"features_{WID}"            # Spektrogramme synthetisch
feat_echt = BASE / f"features_{WID}_echt"      # Spektrogramme echt (Positiv)
feat_neg = BASE / f"features_{WID}_negativ"    # Spektrogramme echt (Negativ)
train_dir = BASE / "trained_models" / WID
cfg_path = BASE / f"config_{WID}.yaml"


def log(m): print(f"[{WID}] {m}", flush=True)


# --- 1. Synthetische Positivbeispiele (deutsche Sprecher) --------------------
DE = BASE / "piper-sample-generator" / "models" / "de"
DE_STIMMEN = ["mls", "thorsten", "eva_k", "karlsson", "kerstin", "pavoque", "ramona"]
if not samples_dir.exists():
    log(f"erzeuge {MAX_SAMPLES} synthetische Beispiele fuer „{TTS_TEXT}“")
    modelle = []
    for n in DE_STIMMEN:
        if (DE / f"{n}.onnx").exists():
            modelle += ["--model", f"models/de/{n}.onnx"]
    subprocess.run([str(BASE / "venv/bin/python"), "-m", "piper_sample_generator", TTS_TEXT,
                    *modelle, "--max-samples", str(MAX_SAMPLES), "--max-speakers", str(MAX_SPEAKERS),
                    "--output-dir", str(samples_dir)], cwd=str(BASE / "piper-sample-generator"),
                   env=ENV_GPU, check=True)
else:
    log("synthetische Beispiele vorhanden")

# --- 1b. Echte Aufnahmen flach einsammeln (samples_real/<wort>/<person>/) ----
quelle = BASE / "samples_real" / ECHT_SLUG
echte = sorted(quelle.glob("*/*.wav")) if quelle.exists() else []
if echte:
    echt_flach.mkdir(exist_ok=True)
    for w in echte:
        ziel = echt_flach / f"{w.parent.name}_{w.name}"   # Person im Dateinamen -> keine Kollision
        if not ziel.exists():
            shutil.copy(w, ziel)
    log(f"{len(echte)} ECHTE Aufnahmen gefunden (von {len(set(w.parent.name for w in echte))} Person(en))")
else:
    log("keine echten Aufnahmen gefunden -- es wird nur synthetisch trainiert "
        "(Aufnahmeseite: https://<server>:1443/nemo-sammeln/)")

# --- 1c. Echte NEGATIV-Aufnahmen einsammeln (samples_real_negativ/<person>/) --
# Normales Reden/Alltagsgeraeusche aus dem Haus. Als Negativ-Daten senken sie
# gezielt Fehlausloeser ("springt zu oft an"): das Modell lernt, genau diese
# echten Haus-Geraeusche NICHT fuer das Weckwort zu halten. Gelten fuer jedes
# Weckwort gleich, liegen daher ohne Wort-Ordner.
neg_quelle = BASE / "samples_real_negativ"
negative = sorted(neg_quelle.glob("*/*.wav")) if neg_quelle.exists() else []
if negative:
    neg_flach.mkdir(exist_ok=True)
    for w in negative:
        ziel = neg_flach / f"{w.parent.name}_{w.name}"   # Person im Dateinamen -> keine Kollision
        if not ziel.exists():
            shutil.copy(w, ziel)
    log(f"{len(negative)} echte NEGATIV-Aufnahmen gefunden "
        f"(von {len(set(w.parent.name for w in negative))} Person(en))")
else:
    log("keine echten Negativ-Aufnahmen -- nur die mitgelieferten negative_datasets")

# --- 2. Augmentieren -> Spektrogramme (synthetisch + echt getrennt) ----------
from microwakeword.audio.augmentation import Augmentation
from microwakeword.audio.clips import Clips
from microwakeword.audio.spectrograms import SpectrogramGeneration
from mmap_ninja.ragged import RaggedMmap

AUG = dict(augmentation_duration_s=3.2,
           augmentation_probabilities={"SevenBandParametricEQ": 0.15, "TanhDistortion": 0.15,
               "PitchShift": 0.15, "BandStopFilter": 0.15, "AddColorNoise": 0.15,
               "AddBackgroundNoise": 0.75, "Gain": 1.0, "RIR": 0.5},
           impulse_paths=["mit_rirs"],
           background_paths=[p for p in ("fma_16k", "audioset_16k") if (BASE / p).exists()],
           background_min_snr_db=-5, background_max_snr_db=10, min_jitter_s=0.195, max_jitter_s=0.205)


def spektrogramme(src_dir: Path, out_dir: Path, train_rep: int):
    """Clips -> augmentierte Spektrogramme (train/validation/test). train_rep
    steuert, wie oft jedes Beispiel augmentiert wird (echt = oefter)."""
    if out_dir.exists():
        log(f"Spektrogramme vorhanden: {out_dir.name}"); return
    clips = Clips(input_directory=str(src_dir), file_pattern="*.wav", max_clip_duration_s=None,
                  remove_silence=False, random_split_seed=10, split_count=0.1)
    aug = Augmentation(**AUG)
    for split, split_name, rep, slide in (("training", "train", train_rep, 10),
                                          ("validation", "validation", 1, 10),
                                          ("testing", "test", 1, 1)):
        (out_dir / split).mkdir(parents=True, exist_ok=True)
        spg = SpectrogramGeneration(clips=clips, augmenter=aug, slide_frames=slide, step_ms=10)
        RaggedMmap.from_generator(out_dir=str(out_dir / split / "wakeword_mmap"),
                                  sample_generator=spg.spectrogram_generator(split=split_name, repeat=rep),
                                  batch_size=100, verbose=True)


log("Spektrogramme: synthetisch")
spektrogramme(samples_dir, feat_dir, train_rep=2)
if echte:
    log("Spektrogramme: echt (staerker augmentiert, 10x)")
    spektrogramme(echt_flach, feat_echt, train_rep=10)   # wenige Clips -> viel augmentieren
if negative:
    log("Spektrogramme: echt NEGATIV (augmentiert, 5x)")
    spektrogramme(neg_flach, feat_neg, train_rep=5)

# --- 3. Konfiguration: echte Positive hoeher gewichten -----------------------
import yaml
positive = [{"features_dir": str(feat_dir), "sampling_weight": 2.0, "penalty_weight": 1.0,
             "truth": True, "truncation_strategy": "truncate_start", "type": "mmap"}]
if echte:
    positive.append({"features_dir": str(feat_echt), "sampling_weight": 6.0, "penalty_weight": 1.0,
                     "truth": True, "truncation_strategy": "truncate_start", "type": "mmap"})
# Negativdaten: die mitgelieferten grossen Datensaetze + (falls vorhanden) die
# eigenen Haus-Negative. Letztere hoeher gewichtet, weil wenige, aber genau die
# Geraeusche, die bei uns faelschlich ausloesen.
negativ = [
    {"features_dir": "negative_datasets/speech", "sampling_weight": 10.0, "penalty_weight": 1.0,
     "truth": False, "truncation_strategy": "random", "type": "mmap"},
    {"features_dir": "negative_datasets/dinner_party", "sampling_weight": 10.0, "penalty_weight": 1.0,
     "truth": False, "truncation_strategy": "random", "type": "mmap"},
    {"features_dir": "negative_datasets/no_speech", "sampling_weight": 5.0, "penalty_weight": 1.0,
     "truth": False, "truncation_strategy": "random", "type": "mmap"},
    {"features_dir": "negative_datasets/dinner_party_eval", "sampling_weight": 0.0, "penalty_weight": 1.0,
     "truth": False, "truncation_strategy": "split", "type": "mmap"},
]
if negative:
    negativ.append({"features_dir": str(feat_neg), "sampling_weight": 8.0, "penalty_weight": 1.0,
                    "truth": False, "truncation_strategy": "random", "type": "mmap"})
config = {
    "window_step_ms": 10, "train_dir": str(train_dir),
    "features": positive + negativ,
    "training_steps": [TRAIN_STEPS], "positive_class_weight": [1], "negative_class_weight": [20],
    "learning_rates": [0.001], "batch_size": 64,
    "time_mask_max_size": [5], "time_mask_count": [1], "freq_mask_max_size": [5], "freq_mask_count": [1],
    "eval_step_interval": 500, "clip_duration_ms": 1500,
    "target_minimization": 0.9, "minimization_metric": None, "maximization_metric": "average_viable_recall",
}
cfg_path.write_text(yaml.dump(config))

# --- 4. VRAM frei machen + Training (GPU) -------------------------------------
try:
    import urllib.request
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate",
        data=json.dumps({"model": "qwen3:8b", "keep_alive": 0}).encode(),
        headers={"Content-Type": "application/json"}), timeout=15).read()
    log("Chat-Modell entladen (VRAM frei fuers Training)")
except Exception as e:
    log(f"Hinweis: Chat-Modell nicht entladen ({e})")

log(f"Training startet ({TRAIN_STEPS} Schritte, GPU; echt={'ja' if echte else 'nein'})")
_cmd = [str(BASE / "venv/bin/python"), "-m", "microwakeword.model_train_eval",
                "--training_config=" + str(cfg_path), "--train", "1", "--restore_checkpoint", "1",
                "--test_tf_nonstreaming", "0", "--test_tflite_nonstreaming", "0",
                "--test_tflite_nonstreaming_quantized", "0", "--test_tflite_streaming", "0",
                "--test_tflite_streaming_quantized", "1", "--use_weights", "best_weights",
                "mixednet", "--pointwise_filters", "64,64,64,64", "--repeat_in_block", "1, 1, 1, 1",
                "--mixconv_kernel_sizes", "[5], [7,11], [9,15], [23]", "--residual_connection", "0,0,0,0",
                "--first_conv_filters", "32", "--first_conv_kernel_size", "5", "--stride", "3"]
try:
    subprocess.run(_cmd, env=ENV_GPU, check=True); log("Training auf GPU fertig")
except subprocess.CalledProcessError:
    log("GPU-Training fehlgeschlagen -> Fallback auf CPU (zuverlaessig, langsamer)")
    subprocess.run(_cmd, env=ENV_CPU, check=True)

# --- 5. Ergebnis: tflite + ESPHome-JSON --------------------------------------
tflite = train_dir / "tflite_stream_state_internal_quant" / "stream_state_internal_quant.tflite"
ziel = BASE / "ergebnis"; ziel.mkdir(exist_ok=True)
if tflite.exists():
    shutil.copy(tflite, ziel / f"{WID}.tflite")
    manifest = {"type": "micro", "wake_word": ANZEIGE, "author": "Mnemosyneum",
                "website": "https://github.com/esphome/micro-wake-word-models",
                "model": f"{WID}.tflite", "trained_languages": ["de"], "version": 2,
                "micro": {"probability_cutoff": 0.7, "sliding_window_size": 5,
                          "feature_step_size": 10, "tensor_arena_size": 30000,
                          "minimum_esphome_version": "2024.7.0"}}
    (ziel / f"{WID}.json").write_text(json.dumps(manifest, indent=2))
    log(f"FERTIG -> ergebnis/{WID}.tflite (+ .json)")
else:
    log(f"FEHLER: tflite nicht gefunden unter {tflite}"); sys.exit(1)
