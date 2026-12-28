# Voice device with the Waveshare ESP32-S3-AUDIO-Board

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/voice-waveshare.md)

With ESPHome the **Waveshare ESP32-S3-AUDIO-Board** becomes a voice satellite for Home Assistant, with our own wake
word **"Nemo"** as on the [Voice PE](voice-pe-nemo.md). The Voice PE firmware itself does not fit this board, its
microphone and sound chips are different.

---

## Status (2026-12-28)

**Tested:** build with ESPHome 2026.12.2, flashing over USB with a verified checksum, 45 seconds of start without
errors in the log, "Nemo" loaded, Wi-Fi scan over USB, operation in the Wi-Fi and in Home Assistant, wake word,
microphone and answers. The LED ring reports itself only during an interaction.

**Still open:** on the first day the board woke up 16 times without any words being recognised afterwards, next to 13
answered requests, so also without being called. The threshold is now stricter at 0.99; whether that is enough is still
being watched. The model was tuned on the
Voice PE, this board may need another sensitivity.

---

## Requirements

- The board, a USB-C data cable and a Mac
- Home Assistant with an Assist pipeline
- For building: ESPHome 2026.12.1 or newer and about 5 GB of free space

---

## Step by step

### 1. Back up the old software

The board came with "XiaoZhi". The backup may contain Wi-Fi credentials, so do not pass it on.

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 read_flash 0 0x1000000 original-16MB.bin
```

### 2. Put the files together

The base is
[esphome-waveshare-esp32-s3-audio-va](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va),
v1.5.0, commit `2248601`. Our files are in `apps/mnemo-voice`.

1. Put `base/core.yaml` and `base/sounds/startup.mp3` next to `voice.yaml` (as `core.yaml`, `sounds/startup.mp3`).
2. Run `patch core.yaml < core.patch`.
3. Put `nemo.json` and `nemo.tflite` into the folder `model`, see [Voice PE](voice-pe-nemo.md).

Our changes: no Wi-Fi credentials in the firmware, encrypted connection to Home Assistant, "Nemo" as the default wake
word. Alexa, Okay Nabu, Hey Jarvis and Hey Mycroft are still included.

The LED ring only lights up during an interaction: listening, thinking, replying, errors, volume, mute, a ringing timer.
At start and **without Wi-Fi or Home Assistant it stays dark**, so a dark ring does not mean that everything is
connected. It shows a running timer only if "Timer countdown on ring" is switched on.

### 3. Build and flash

`erase_flash` deletes everything on the board, so check the backup first (exactly 16,777,216 bytes).

```bash
esphome compile voice.yaml
esptool.py --port /dev/cu.usbmodem101 erase_flash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 \
  .esphome/build/mnemo-voice/build/firmware.factory.bin
```

### 4. Enter the Wi-Fi

Connect the board to the Mac and double-click `WLAN-einrichten.command`. Choose the network, enter the password. The
password only goes to the board over USB and is not saved on the Mac. The board supports 2.4 GHz only. The helper uses
the Python of PlatformIO (`~/.platformio/penv`).

### 5. Add it to Home Assistant

"Mnemo Voice" appears under **Settings → Devices & services**. Add it, then choose the assistant on the device page and
the wake word under "Wake word".

---

## How to check

Say "Nemo": the LED ring lights up, and a question after it gets a spoken answer.

---

## Common problems

| Sign | Solution |
|---|---|
| No `/dev/cu.usbmodem…` on the Mac | unlock the Mac and allow the accessory |
| "Nemo" reacts too rarely | raise "Wake word sensitivity" in Home Assistant |
| "Nemo" reacts too often | choose "Slightly sensitive" there. If that is not enough: set "Wake word threshold" to 0.98 or 0.99, then choose "Custom". It applies to all wake words of the device |

**Security:** firmware updates over Wi-Fi are **not protected by a password** in this version. Anyone in the home
network could install other firmware.

---

## Undo

Write the backup back (not tried yet):

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 original-16MB.bin
```

---

## Further reading

- [Voice PE with its own wake word "Nemo"](voice-pe-nemo.md)
- [Voice via Home Assistant](sprache-home-assistant.md)
