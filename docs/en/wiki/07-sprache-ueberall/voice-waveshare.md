# Voice device with the Waveshare ESP32-S3-AUDIO-Board

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/voice-waveshare.md)

With ESPHome the **Waveshare ESP32-S3-AUDIO-Board** becomes a voice satellite for Home Assistant. It listens
to "Okay Nabu" or a wake word of your own, learns from its mistakes and can answer through the Mnemosyneum relay when it
is away from home. The firmware of the [Voice PE](voice-pe-nemo.md) does not fit this board, its microphone and sound
chips are different.

---

## Status (2026-12-29)

**Tested on the device:** operation in the Wi-Fi and in Home Assistant, wake word, microphone, answers, start sound,
updates over Wi-Fi, and learning from use (46 right wake-ups and 3 wrong ones in the first 22 hours, with the
strict threshold 0.99).

**Tested on a computer only, not on the device yet:** the setup Wi-Fi with its page, further networks, the way over the
relay and the password for updates. Building from this package with "Okay Nabu" works, it has not been flashed like that.

---

## Requirements

- The board, a USB-C data cable and a computer with macOS or Linux
- Home Assistant with an Assist pipeline
- For building: ESPHome 2026.12.1 or newer and about 5 GB of free space

---

## Step by step

### 1. Back up the old software

The board came with "XiaoZhi". The backup may contain Wi-Fi credentials, so do not pass it on.

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 read_flash 0 0x1000000 original-16MB.bin
```

### 2. Prepare the files

```bash
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-voice
./prepare.sh
```

The script downloads the base
[esphome-waveshare-esp32-s3-audio-va](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va) v1.5.0,
checks it, applies our changes and creates `secrets.yaml` with two random passwords: one for the setup Wi-Fi, one for
updates. **Write down the password of the setup Wi-Fi**, you need it in step 4. Do not pass `secrets.yaml` on.

Everything you may want to change is in `voice.yaml`:

| What | Line |
|---|---|
| Name in Home Assistant and of the setup Wi-Fi | `friendly_name` |
| Time zone | `posix_timezone` |
| Start sound (MP3, FLAC or WAV) | `boot_sound_file` |
| Wake word of your own | section `micro_wake_word` at the end, remove the `#` |

"Okay Nabu" is the default, Alexa, Hey Jarvis and Hey Mycroft are included. A model of your own such as "Nemo" goes into
the folder `model`. Ours is not included, because it was trained with voices of the family.

### 3. Build and flash

`erase_flash` deletes everything on the board, so check the backup first (exactly 16,777,216 bytes).

```bash
esphome compile voice.yaml
esptool.py --port /dev/cu.usbmodem101 erase_flash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 \
  .esphome/build/mnemo-voice/build/firmware.factory.bin
```

### 4. Enter the Wi-Fi

1. Wait about a minute until the ring glows slowly in warm white.
2. On the phone choose the Wi-Fi **"Mnemo Voice"**, its password is in `secrets.yaml`.
3. The page usually opens by itself, otherwise go to `http://192.168.4.1`.
4. Choose your network, enter its password, save. The board supports 2.4 GHz only. The page is in German: "Passwort" is
   the password, "Speichern" is save.

The first network counts as the one at home. Up to four more, for example a phone hotspot, are added on the same page.
To open it again later, hold the **middle key for 5 seconds** or press "Open setup network" in Home Assistant. After 10
minutes without input the device returns to its network.

On a Mac it also works over USB with `WLAN-einrichten.command`. The helper uses the Python of PlatformIO
(`~/.platformio/penv`).

### 5. Add it in Home Assistant

"Mnemo Voice" appears under **Settings → Devices & services**. If it does not, add the integration "ESPHome" there and
enter the address of the device. Then choose the assistant on the device's page, and the wake word under "Wake word".

**Services of your own:** which speech recognition, AI and voice answer is set in Home Assistant, in the assistant.
Mnemosyneum is not needed for that.

### 6. Away from home over the relay (only with a Mnemosyneum server)

If the device finds no Home Assistant for 20 seconds in a Wi-Fi, it asks its questions over the relay on the web space,
like the [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md). Enter address, token and key on the setup page under
"Relais-Zugang". They are the same values as for the terminal: if the access is locked, both devices are locked. The
contents are encrypted. Timers, announcements and music do not work this way.

**Private contents** are off on this way, because everybody in the room can hear the answer. For the server the device
counts as its own device "Mnemo-Voice" and not as the terminal. You can allow them on the page "Datenschutz" (privacy).

### 7. Learning and training clips

- **Learning ("Learn from use", on):** if a sentence is understood after the wake word, the call was right and the device
  slowly gets more sensitive. If nothing is understood, it gets stricter. A second call within 10 seconds takes that
  back. A television can count as a right call.
- **Training clips (off):** with `wake_clip_url` in `voice.yaml` the device sends the two seconds up to the wake word to
  your recording page when a call was right, see [Voice PE](voice-pe-nemo.md). The question after it is not included,
  voices of guests may be. Without an address nothing is stored or sent.

### The LED ring

It lights up during an interaction (listening, thinking, replying, errors, volume, mute, a ringing timer) and in the
first five minutes of the setup Wi-Fi. Otherwise it stays dark, also **without a connection**. It shows a running timer
only if "Timer countdown on ring" is switched on.

---

## How to check

Say the wake word: the LED ring lights up, and a question after it gets a spoken answer.

---

## Common problems

| Sign | Solution |
|---|---|
| No `/dev/cu.usbmodem…` on the Mac | unlock the Mac and allow the accessory |
| No Wi-Fi "Mnemo Voice" in sight | wait a minute; if a known network is there, hold the middle key for 5 seconds |
| The ring blinks red away from home | later the reason is in Home Assistant at "Last wake-up"; check the relay access |
| The wake word reacts too rarely | raise "Wake word sensitivity" in Home Assistant |
| The wake word reacts too often | choose "Slightly sensitive" there. If that is not enough: set "Wake word threshold" to 0.98 or 0.99, then choose "Custom". It applies to all wake words of the device |

**Security:** updates over Wi-Fi need the password from `secrets.yaml`. Whoever knows the password of the setup Wi-Fi and
is nearby can change networks and relay access and install firmware while that Wi-Fi is open. The page never shows
stored access data, but with tools it can be read from the memory of the board.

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
