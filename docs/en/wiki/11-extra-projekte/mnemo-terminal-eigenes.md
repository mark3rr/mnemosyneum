# Build and customise your own Mnemo-Terminal: own server, own services, name, logo and sound

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-terminal-eigenes.md)

This is how an M5Stack Cardputer ADV becomes your own terminal: with your Mnemosyneum server, or without one and only
with an AI, a speech recognition and a voice of your choice. From firmware 1.0.63 on you do not have to change code.

---

## Goal

Your terminal is on Wi-Fi, answers questions through the services you picked, and shows your name, your logo and your
start sound.

---

## Requirements

- An **M5Stack Cardputer ADV** and a **microSD card** (FAT32).
- A computer with **Python** and [PlatformIO](https://platformio.org/install/cli), only if you want to build the firmware yourself.
- **Wi-Fi with 2.4 GHz**. The device cannot use 5 GHz.
- One of the two options:

| | A: Mnemosyneum server | B: separate services |
|---|---|---|
| You need | your server and a key for the terminal | an AI with the OpenAI interface |
| Type questions | yes | yes |
| Speak questions | yes | yes, with a speech recognition |
| Answers read aloud | yes | yes, with a voice |
| Alarms, timers, local lists, notes on the card, podcasts | yes | yes, even without any service |
| Calendar | yes | yes, straight from Home Assistant |
| Server status, shopping list, notices, iCloud lists | yes | no |
| Away from home | over the relay | yes, if the services can be reached on the internet |

---

## Step by step

### 1. Download or build the firmware

**Download it ready-made (from 1.1.0 on):** the [folder firmware](https://github.com/Mark3rr/mnemosyneum/tree/main/apps/mnemo-terminal/firmware) holds one file for the M5Launcher and one with `-usb` in
its name for installing over USB. They contain no addresses, keys or names.

**Or build it yourself:**

```
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-terminal
pio run
```

The result is `.pio/build/cardputer/firmware.bin`. Your addresses and keys are not in it.

### 2. Install the firmware

**With the M5Launcher** (the SD card can hold several programs): copy `firmware.bin` to the card and select it in the
Launcher.

**Directly over USB with the ready-made file** (replaces everything on the device, the launcher too):
`esptool --chip esp32s3 write-flash 0x0 mnemo-terminal-1.2.1-usb.bin`

**Directly over USB when building it yourself** (replaces the program on the device): connect the terminal and run `pio run -t upload`.

### 3. Write the setup file

1. Open the template `sd-card/mnemo-setup.example.txt` in a plain text editor.
2. Remove the `#` in front of the lines you need and enter your values.
3. Save it as **`mnemo-setup.txt`** in the top folder of the SD card.

At the next start the terminal takes the values over, overwrites the file and deletes it, because it can hold keys.
Keep a copy in a safe place if you will need it again.

### 4a. With a Mnemosyneum server

```
terminal-wlan MyNetwork|my-wifi-password
terminal-server https://my-server.local:1443
terminal-zertifikat ca.pem
terminal-schluessel THE-KEY-FROM-THE-SERVER
```

- `ca.pem` is the root certificate of your server. Put the file on the card, too. The terminal remembers its content,
  afterwards you can delete it.
- The address has to be the name in the server's certificate. So an IP address usually does not work.
- Three more lines are needed away from home, see [Mnemo-Terminal](mnemo-terminal.md).

### 4b. With separate services

Each service has its own address, key and model. You can mix them freely, for example an AI on the internet and the
speech recognition at home.

```
terminal-wlan MyNetwork|my-wifi-password
terminal-ki https://api.example.com/v1
terminal-ki-schluessel MY-KEY
terminal-ki-modell MODEL-NAME
terminal-erkennung http://192.168.1.10:8000/v1
terminal-erkennung-modell whisper-1
terminal-sprache en
terminal-stimme http://192.168.1.10:8001/v1
terminal-stimme-modell tts-1
terminal-stimme-name alloy
```

| Service | Function that is called | What it has to do |
|---|---|---|
| AI (`terminal-ki`) | `<address>/chat/completions` | the OpenAI interface for chats |
| Recognition (`terminal-erkennung`) | `<address>/audio/transcriptions` | accept a WAV file, answer `{"text": "..."}` |
| Voice (`terminal-stimme`) | `<address>/audio/speech` | answer with `response_format: wav`, 16 bit |

- **Only the AI is required.** Without recognition you type your questions, without a voice you read the answers.
- **The address ends before the function**, usually with `/v1`.
- **AI at home:** Ollama offers the interface at `http://<IP of the computer>:11434/v1`. For that it has to be
  reachable in the home network, not only on its own computer.
- **Names of models and voices** are in the documentation of the service.
- **Your own instruction for the AI:** `terminal-ki-anweisung Always answer in one sentence.`

### 5. Name, logo and sound

| What | How | Back to the original |
|---|---|---|
| Name | `terminal-name Jarvis`, at most 24 characters | `terminal-name -` |
| Logo | `/logo.png` on the card, at most 40 KB | delete the file |
| Start sound | `/startton.wav` on the card, at most 10 seconds | copy the file from `sd-card/` again |

- **Logo:** it is scaled to 120 x 100 pixels and 256 colours. Simple shapes in strong colours on a transparent or
  black ground look best. Behind text it is darker.
- **Sound:** WAV with 16 bit and 8 to 48 kHz. To convert another file:
  `ffmpeg -i sound.mp3 -ac 1 -ar 16000 -c:a pcm_s16le startton.wav`
- **No sound:** delete the file, or set the volume to 0 with **Fn + -**.
- With your own name the page TASTEN says "basiert auf Mnemosyneum" (based on Mnemosyneum).

### 6. Change something later

Write a new `mnemo-setup.txt` with only the lines that change. Or use USB: open a serial console at 115200 baud, for
example `pio device monitor`, and send the same lines. `terminal-info` shows all settings there, without keys and
passwords. `-` as value removes an entry, for example `terminal-ki -`.

From firmware 1.0.64 on, a new address deletes the key of the old one, so it is never sent to another server. Enter it
again afterwards.

---

## Verification

The texts on the device are in German.

- **SETUP** shows the network name at "WLAN", and "eigene" at "Dienste" or "gesetzt" at "Schlüssel".
- **STATUS** shows, with separate services, a bright dot in front of KI, Erkennung and Stimme if they are set. Whether
  they answer can only be seen with a question.
- Type "Hello" on **FRAGEN** and press Enter: the answer appears.
- Hold **Esc**, speak, let go: first your question appears, then the answer, then you hear it.

---

## Common problems

| Message | Meaning | Solution |
|---|---|---|
| `KI: nicht erreichbar` | wrong address, service off, or unknown certificate | check the address on a computer in the same Wi-Fi; with your own certificate set `terminal-zertifikat` |
| `KI: Schlüssel fehlt oder ist falsch` | the service refused the key | enter the key again |
| `KI: Adresse oder Modell gibt es dort nicht` | often `/v1` is missing, or the model name is wrong | compare both with the documentation of the service |
| `Keine Spracherkennung eingestellt` | `terminal-erkennung` is missing | enter it, or type your questions |
| `Nichts verstanden` | the recognition returned no text | speak closer, check `terminal-sprache` |
| `Stimme: Fehler ...` | the voice did not answer | the text stays readable; check address, model and voice name |
| `Ton: Format` | the voice does not deliver a suitable WAV | use a service that offers WAV with 16 bit |
| `logo.png nicht lesbar` or `höchstens 40 KB` | file damaged or too large | save it again as a small PNG |
| The setup file is still on the card | wrong name or folder, or the terminal is locked | `mnemo-setup.txt` in the top folder; with a password unlock first |

**Privacy:** with separate services, question, recording and answer go to exactly the providers you enter. `http://`
sends everything unencrypted, the key as well. Use it only in your own home network. The keys are in the memory of the
device and can be read there with tools. So use separate keys for the terminal that you can revoke one by one.

**Status (December 2026):** separate services, your own name and your own logo have been tested in the simulator, not
yet with real services and not on the device. The start sound from the card is confirmed on the device.

---

## Undo

- **Remove one entry:** the line with `-` as value, for example `terminal-name -`.
- **Delete everything:** `terminal-zuruecksetzen ja` over USB. This removes keys, services, password, name and Wi-Fi
  networks.
- **Logo and sound:** delete the files on the SD card.

---

## Further reading

- [Handbook for the Mnemo-Terminal](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbook.en.md): all pages, keys and settings
- [Mnemo-Terminal](mnemo-terminal.md): ways from outside, relay and technology
- [Using the Mnemo-Terminal](mnemo-terminal-bedienung.md): all keys on the Cardputer ADV
