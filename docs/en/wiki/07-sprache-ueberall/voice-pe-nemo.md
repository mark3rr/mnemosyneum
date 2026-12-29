# Home Assistant Voice PE with its own wake word "Nemo"

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/voice-pe-nemo.md)

The **Home Assistant Voice Preview Edition** (a small voice satellite based on the ESP32‑S3) can
be used as a Mnemosyneum satellite: you say **"Nemo"**, then everything runs **locally** through
the Mnemosyneum pipeline (Whisper → Ollama → Piper) – without cloud.

"Nemo" is a **self-trained** wake word (microWakeWord, German voice samples). Since wake words
are compiled into the device firmware, the Voice PE gets its **own ESPHome firmware** for it –
built from the official project, only extended with "Nemo". That also resolves the encryption
conflict (we set the API key ourselves).

---

## Result

- Wake word **Nemo** (also selectable: Okay Nabu, Hey Jarvis, Hey Mycroft).
- Assistant **Mnemosyneum** (local pipeline), no HA cloud.
- After flashing, the device connects to the Wi-Fi and to Home Assistant by itself.

---

## Components and storage

| What | Where |
|---|---|
| Trained model | `generated/wakeword/ergebnis/nemo.tflite` + `nemo.json` |
| Firmware build (with Wi-Fi/key) | `/opt/voice-pe-nemo/fw` – **not** in the repository/package |
| Secret-free firmware for re-flashing | download on the dashboard under `/extra-projekte/voice-pe-nemo/` |
| Wi-Fi + API key of the device | `config/mnemo/zugaenge/voice-pe-nemo.json` (0600, not in the package) |

---

## How "Nemo" is installed (reproducible)

### 1. Check the model manifest
`nemo.json` must follow the microWakeWord **v2** format – otherwise ESPHome rejects it. Required
fields (learned the hard way): `type: micro`, `wake_word`, `author`, **`website` (valid URL, not
empty)**, `model` (file name, **relative**), **`trained_languages`** (list, e.g. `["de"]`),
`version: 2`, `micro`. During the build, `nemo.json` and `nemo.tflite` are briefly served via a
local HTTP server and compiled into the firmware.

### 2. Build the firmware (ESPHome in a container)
Based on the official project
[`esphome/home-assistant-voice-pe`](https://github.com/esphome/home-assistant-voice-pe). In
`home-assistant-voice.yaml`:
- add an entry for Nemo under `micro_wake_word → models` (`model:` points to the locally served
  `nemo.json`),
- set `api → encryption → key:` to a **fixed, self-generated** key,
- enter `ssid`/`password` for the home Wi-Fi in the `wifi:` block.

Build the **factory** variant (`home-assistant-voice.factory.yaml`, includes the main YAML and
brings provisioning):

```bash
docker run --rm --network host -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest compile /config/home-assistant-voice.factory.yaml
```

Result: `…/build/firmware.factory.bin` (flashes at `0x0`).

### 3. Put the device into flash mode and flash it
The Voice PE uses the ESP32‑S3's **native USB** (no bridge chip) – that's **sensitive**: use a
**good USB‑C data cable** directly on a mainboard port (a charge-only cable or a weak hub isn't
enough; symptom: `unable to enumerate`, `error -71`).

The Voice PE's **centre button is on GPIO0** = the download pin: **hold the centre button, plug
in USB, keep holding for ~3 s.** Then `/dev/ttyACM0` (Espressif USB JTAG/serial) appears on the
server. Flash:

```bash
docker run --rm --network host --device=/dev/ttyACM0 -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest upload /config/home-assistant-voice.factory.yaml --device /dev/ttyACM0
```

Then **power-cycle once** (unplug and replug USB, **without** the button): the esptool reset via
USB‑JTAG often doesn't leave download mode by itself. Only after the power cycle does the new
firmware boot and connect to the Wi-Fi.

### 4. Add to Home Assistant
The device announces itself via Zeroconf. Add the ESPHome integration and enter **the same fixed
key** from step 2 as the encryption key (stored in `config/mnemo/zugaenge/voice-pe-nemo.json`).
If a **wrong** key was stored before (red device, "dropped after encrypted hello"), delete the
old ESPHome entry first.

### 5. Choose wake word and pipeline
On the device in HA:
- **Wake word → Nemo**,
- **Assistant → Mnemosyneum**.

Done – say "Nemo" and talk locally.

---

## "Nemo" reacts too rarely or too often?

Change it in Home Assistant: **Settings → Devices → Home Assistant Voice → "Wake word
sensitivity"**. The choice applies at once, without a rebuild.

| Setting | Threshold | "Nemo" heard (quiet, with noise) | False alarms per hour of film |
|---|---|---|---|
| Slightly sensitive | 0.97 | 70 % | 39 |
| Moderately sensitive | 0.90 | 76 % | 91 |
| Very sensitive | 0.80 | 81 % | 139 |

Measured on the computer on 2026-12-29: with 107 of our own recordings, made quieter and
mixed with noise, and with 7.3 hours of German film sound. These are values for comparison,
not a measurement in the room. If the television is often on, take the stricter step.

The setting affects "Nemo" only from the firmware of 2026-12-29 on. Before, it changed only the
three wake words that come with the device. For this, the script `apply_wake_word_sensitivity`
in `home-assistant-voice.yaml` now also sets `id(nemo).set_probability_cutoff(…)` at its end.

### Build in another value (OTA, without USB)

A freshly trained model often doesn't reach the high default threshold. "Nemo" was first built
with `probability_cutoff: 0.97` and **not recognized at all**; the model of that time triggered
reliably only with **0.6** (measured sliding probability while speaking ~0.64–0.66). Change the
three values in `apply_wake_word_sensitivity`, rebuild and – since the firmware brings ESPHome OTA – install it **via OTA over Wi-Fi**, without
USB/download mode:

```bash
docker run --rm --network host -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest upload /config/home-assistant-voice.factory.yaml --device <DEVICE-IP>
```

If it triggers too often on other speech, raise the value a bit again. Follow live (shows
"Detected 'Nemo' … probability …"): `… esphome:latest logs … --device <DEVICE-IP>`.

Important: **follow the wake word with a command** – the word alone results in
"stt-no-text-recognized" and looks like "no reaction".

**As of 2026-12-05:** after the nightly retraining "Nemo" triggered too often.
The threshold is now **0.97** and the window **10** (`sliding_window_size`,
before 0.95/8), in `/opt/voice-pe-nemo/model/nemo.json`. Since 2026-12-29 this is
the step "Slightly sensitive".

## Typical pitfalls (all experienced)

| Symptom | Cause | Solution |
|---|---|---|
| `unable to enumerate`, `error -71` | charge-only cable / weak port | data-capable USB‑C cable, direct mainboard port |
| No `/dev/ttyACM0` | device not in download mode | hold the centre button (GPIO0) while plugging in |
| No Wi-Fi after flashing | stuck in the ROM bootloader | power-cycle once (without the button) |
| Device **red** in HA, "dropped after encrypted hello" | HA's key ≠ firmware | flash with a fixed, known key and enter it in HA |
| `Invalid manifest file` while building | `nemo.json` incomplete | add `website` (valid URL) + `trained_languages` |
| Red LED ring in operation | microphone muted | check the physical mute switch / mute entity |

---

## Recording page & nightly auto-update

> **Training paused (since 2026-12-05).** The training data (about 40 GB:
> negative datasets, features, Python environment, synthetic samples) was
> deleted on request and the nightly update switched off; the installer no
> longer sets it up either. Kept: the real recordings (`samples_real*`), the
> models (`ergebnis/`) and the scripts; the recording page keeps collecting.
> "Nemo" on the device works unchanged. A new, leaner approach is open
> (`docs/TODO.md`). To set it up again by hand: `bash generated/wakeword/setup.sh`,
> then `systemctl enable --now mnemosyneum-wakeword-update.timer`.

Real voices make "Nemo" considerably more robust. For this there's a recording page and a nightly
automation:

- **Recording page** (service `mnemosyneum-wakeword-recorder`, port 5071, via the Caddy proxy
  under `/nemo-sammeln/`, dashboard tile "Weckwort aufnehmen"): family members record a wake
  word via phone/browser (free word field + name). The clips land as 16 kHz WAV under
  `generated/wakeword/samples_real/<word>/<person>/`. HTTPS is needed for the microphone (so it
  runs via the proxy).
- **Negative samples** (switch "Negativ-Beispiel" on the same page): if "Nemo" triggers falsely
  **too often**, real negative material helps. Simply talk about **anything normal** (just not
  the wake word) – chat for a few seconds, read aloud, also TV/kitchen noise. The clips land
  under `generated/wakeword/samples_real_negativ/<person>/` (no word folder, they apply to every
  wake word). Training includes them as additional **negative data** (weighted higher than the
  bundled datasets) so the model learns to ignore exactly these household sounds. That's the
  sustainable way against false triggers – better than raising the threshold further and further
  (at some point it no longer reacts to the real "Nemo").
- **Nightly update** (`mnemosyneum-wakeword-update.timer`, ~3:30): if there are **new**
  recordings (positive **or** negative), `train_wakeword.py` trains a **combined** model
  (synthetic + ALL real voices + all negative recordings, real positives weighted higher and
  augmented more; training on the **GPU with CPU fallback**), builds the firmware and installs it
  via OTA. The tuned threshold in `nemo.json` is kept. The marker `.letzte-aktualisierung`
  compares the **sum** of positive and negative recordings (at least 20 wake word recordings
  needed).
- **Pitfalls (documented):** GPU training needs `LD_LIBRARY_PATH` pointing to the venv's nvidia
  pip libs (via glob, `import nvidia` fails); loading the large features otherwise blows the RAM →
  **swap** added (OOM protection). Always start scripts with `./venv/bin/python`.
- So **anyone can train their own wake word**: record the word on the page, then
  `./venv/bin/python train_wakeword.py <id> <text> <display> <word>`.

**Included in the installation package.** The **scripts** are a package template under
`services/ki/wakeword/`; the installer rolls them out to `generated/wakeword/` and enables the
recording page (`mnemosyneum-wakeword-recorder`). It currently sets up neither the training
environment nor the nightly retraining (paused, see above). The **recordings**
(`samples_real*/`) are personal voice data and stay exclusively in `generated/` – **never in
Git/the package**. The Voice PE's **OTA target IP** is private as well and isn't in the package;
it's read at runtime from `config/mnemo/zugaenge/voice-pe-nemo.json` (field `geraet_ip`). Details:
`services/ki/wakeword/LIESMICH.md`.

## Companion apps (Apple Watch & iPhone)

Native SwiftUI apps operating via the Home Assistant REST API: **Fragen** (ask – via the
conversation agent of the Mnemosyneum pipeline), **Aktionen** (actions – your HA scenes/scripts
as buttons), **Status**. Source projects as downloads on the dashboard under
`/extra-projekte/mnemo-watch/` (watchOS) and `/extra-projekte/mnemo-ios/` (iOS), built on a Mac
with Xcode. HA is only reachable via HTTP on the home network → set an ATS exception in the app.
See the `LIESMICH.txt` in each ZIP. Apps built with a free Apple developer account must be
re-signed every 7 days.

## Further reading

- [Voice via Home Assistant](sprache-home-assistant.md) – the Mnemosyneum pipeline
- [Ollama](../02-dienste/ollama.md) – the pipeline's local model
- [Changing the speech output voice](../04-betrieb/tts-stimme-wechseln.md) – Piper
