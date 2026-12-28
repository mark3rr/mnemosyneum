# Mnemo-Voice: voice satellite on the Waveshare ESP32-S3-AUDIO-Board

ESPHome firmware for Home Assistant with the household's wake word "Nemo".
Guide: [wiki](../../docs/en/wiki/07-sprache-ueberall/voice-waveshare.md) ·
🇩🇪 [Deutsch](../../docs/wiki/07-sprache-ueberall/voice-waveshare.md)

| File | Purpose |
|---|---|
| `voice.yaml` | name, time zone, start sound |
| `core.patch` | our changes to `base/core.yaml` of [the original project](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va), v1.5.0, commit `2248601` |
| `wlan-einrichten.py`, `WLAN-einrichten.command` | enter the Wi-Fi over USB on the Mac |

The original `core.yaml`, `sounds/startup.mp3` and the wake word model (`model/nemo.json`, `model/nemo.tflite`)
are not in this folder.
