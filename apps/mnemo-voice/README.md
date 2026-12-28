# Mnemo-Voice: voice satellite on the Waveshare ESP32-S3-AUDIO-Board

ESPHome firmware for Home Assistant that learns from its wake-ups, opens its own Wi-Fi for the setup and can answer over
the Mnemosyneum relay away from home. Step by step:
[guide](../../docs/en/wiki/07-sprache-ueberall/voice-waveshare.md) ·
🇩🇪 [Deutsch](../../docs/wiki/07-sprache-ueberall/voice-waveshare.md)

```
./prepare.sh
esphome compile voice.yaml
```

| File | Purpose |
|---|---|
| `prepare.sh` | gets the original `core.yaml`, applies `core.patch`, makes `secrets.yaml` with random passwords |
| `voice.yaml` | name, time zone, start sound, wake word of your own |
| `core.patch` | our changes to `base/core.yaml` of [the original project](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va), v1.5.0, commit `2248601` (MIT, `LICENSE-original`) |
| `learning.yaml`, `components/wake_clips` | right and wrong wake-ups, training clips |
| `away.yaml`, `components/mnemo_relay` | setup Wi-Fi and its page, further networks, relay |
| `sounds/` | start sound and the script that calculates it |
| `wlan-einrichten.py`, `WLAN-einrichten.command` | setup over USB on the Mac |

The setup page takes the relay access as three values or as one setup code: base64 of `address|token|key`.

What has been tested on the device and what has not is in the guide under "Status". Never pass on `secrets.yaml` or a
firmware you built: your passwords are in both.
