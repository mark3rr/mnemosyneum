# Mnemo-Terminal (M5 Cardputer ADV)

Firmware for the Cardputer ADV: status, questions by voice or keyboard, shopping list, setup.
Deutsche Fassung: [README.de.md](README.de.md)

## Set it up as your own, without changing code

Everything below is entered over USB or with the file `/mnemo-setup.txt` on the SD card. A commented template is
[sd-card/mnemo-setup.example.txt](sd-card/mnemo-setup.example.txt). Step by step:
[guide](../../docs/en/wiki/11-extra-projekte/mnemo-terminal-eigenes.md).

| Line | Meaning |
|---|---|
| `terminal-wlan <name>\|<password>` | add or change a Wi-Fi network (up to 8) |
| `terminal-server https://<name>:<port>` | your Mnemosyneum server, together with `terminal-schluessel` |
| `terminal-zertifikat <file on the card>` | root certificate of your server or home service (PEM, at most 3,900 bytes) |
| `terminal-ki <address>`, `-schluessel`, `-modell` | an AI of your own with the OpenAI interface (`/chat/completions`) |
| `terminal-ki-anweisung <text>` | the instruction the AI gets with every question |
| `terminal-erkennung <address>`, `-schluessel`, `-modell` | speech recognition (`/audio/transcriptions`) |
| `terminal-sprache de` | spoken language, helps the recognition |
| `terminal-stimme <address>`, `-schluessel`, `-modell`, `-name` | the voice (`/audio/speech`, answer as WAV) |
| `terminal-name <text>` | name on the screen, at most 24 characters |
| `terminal-info` | shows what is set, without keys (USB only) |

- A new address deletes the key stored for the old one, so it is never sent somewhere else. Enter the key after it.
- `-` as value removes an entry. Lines that start with `#` are notes.
- As soon as an AI is set, questions go there and not to a Mnemosyneum server. Recognition and voice are optional.
- **Logo:** `/logo.png` on the card, at most 40 KB. It is scaled to 120 x 100 pixels and 256 colours; black and
  transparent stay black.
- **Sound:** `/startton.wav`, see below.
- **Addresses** end before the function, usually with `/v1`. `http://` is possible at home, but then question, key
  and recording travel unencrypted.
- Separate services are tested in the simulator only, not yet with real ones.

## Start sound

While the logo is shown the device plays `/startton.wav` from the SD card (WAV, 16 bit, 8 to 48 kHz, or IMA ADPCM,
at most 10 seconds). Replace the file for another sound, delete it for none. It is as loud as the volume setting
(Fn + - and =), at volume 0 it is silent, and any key ends it.

A ready one is [sd-card/startton.wav](sd-card/startton.wav): disk drive, home computer chip and modem, all calculated by
`sd-card/startton.py` (Python, no extra packages), no recording. Copy it to the top folder of the card.

## Ways to reach the server

1. **Home** (`<server>:1443`) on the home Wi-Fi.
2. **Away, direct** (`<name>.myfritz.net:13443`) through the router port forward.
3. **Relay** (web space) when neither connection works, for example on the phone hotspot.
   The relay needs no port forward. Only ciphertext goes through the web space.

After Wi-Fi has connected, the device checks in the background whether the home server can be reached. If not,
everything goes over the relay. Way 2 is only used when no relay is set up.
Voice questions (up to 60 s of audio) use the same fallback: the recording is streamed to the relay in one encrypted request and the answer comes back inline.

## Relay

- Every relay request is a job: `POST <base>/<name>` with `{"c": "<blob>"}` returns `{"id": "..."}`.
  The answer is polled from `GET <base>/antwort/<id>` about every 1.5 s. Status `offen` means wait,
  `fertig` carries the answer in `c`.
- Names: `frage` (plaintext = question text), `einkaufen` (plaintext `{}` to read,
  `{"titel": "..."}` to propose an item), `status` (plaintext `{}`, answer = status JSON).
- Voice: `POST <base>/sprache` with the recording as plaintext, WAV with IMA ADPCM, 16 kHz (one request, streamed, no copy in RAM).
  The answer is `{"frage", "antwort", "wav"}` (WAV as base64). It is streamed through the SD card, so its size is not limited by RAM.
- Encryption: AES-256-GCM. `blob = base64(nonce[12] || ciphertext || tag[16])`. The key is 32 bytes.
- Authorization: header `Authorization: Bearer <token>`.
- Limit: the encrypted request is at most 16 KB.

## Setup (keys never in Git)

There are two ways, one line per value:

- **USB:** connect the device, open a serial console at 115200 baud and send the lines.
- **SD card:** put the lines on the card as `/mnemo-setup.txt`. The device reads the file at start
  (with a password: after unlocking), overwrites it and deletes it.

```
terminal-schluessel <key of the server>
terminal-relay https://<webspace>/api/terminal
terminal-relay-token <token>
terminal-relay-key <base64 of 32 bytes>
terminal-passwort <at least 4 characters>
```

Use `-` as value to remove an entry again. The values are stored in NVS (`mnemo` namespace). The relay
values come from the server configuration (`config/mnemo/service-webspace.json` on the server), not from
this repository.

## Password

The password is optional. If one is set, the device locks at start, after 3 minutes without input (dark
screen) and with **Fn + L**. While locked it shows nothing, records nothing and asks the server nothing.

- **Set, change, switch off:** page SETUP, line "Passwort", key **s**. First the current password, then the
  new one. An empty new password switches the lock off. **Fn + L** without a password asks for a new one.
- **Wrong input:** from the third try on the device waits 10 s, then longer each time (at most 5 min).
  This also holds after a restart.
- **Forgotten:** send `terminal-zuruecksetzen ja` over USB. This deletes password, keys and Wi-Fi networks.

Only a hash is stored. The lock keeps curious people out. It does not protect against someone who reads the
flash chip or takes the SD card (recordings and answers are stored there unencrypted, if the
server marks them as not private: `X-Privat: 0` or `"privat": false`). Everything else is deleted after it was read
aloud, leftovers at the next start. Deleted does not mean overwritten: special tools can partly recover it. On SETUP
the key **x** deletes everything stored, after a question. If the device is lost,
revoke its keys on the server.

## Keys

The page TASTEN lists all key combinations. **Tab** opens the next page, **Fn + Tab** the previous one.

- **Volume:** **Fn + -** quieter, **Fn + =** louder, level 0 to 10 (0 = sound off). Also works while reading aloud.
- **Screen:** **Fn + ,** darker, **Fn + /** brighter, level 1 to 10.

Both are kept after a restart and also work while locked. The alarm of a timer is always at full volume.

## Notices

About every 2 minutes the device asks for open proposals and server warnings. New ones come with a soft tone
and a line at the bottom, the number at the top right counts all. **Fn + M** opens the list. There,
a **digit** removes that entry and **Del** removes all, on this device only: a proposal stays open. Confirming
is only possible in the iPhone app. Locked or dark it does not ask, missed ones follow afterwards.

## Phone hotspot

An iPhone hides its hotspot soon after the last device has left. So on an iPhone hotspot the device keeps Wi-Fi on
for 30 more minutes after the screen went dark and reconnects by itself in that time. This costs battery. In other
networks Wi-Fi goes off with the screen. After that, or if the iPhone hid the hotspot anyway, open
"Personal Hotspot" in the iPhone settings once.

## Timers and alarms

If the server sends timers with the notices ("Timer 8 Minuten", "Weck mich um 7"), the device counts by itself and
rings loudly, also dark, locked and without a network. Any key ends the alarm, otherwise it stops after 2 minutes.
In the last hour the time left replaces the clock at the top, Fn + M shows all timers. A timer set elsewhere is
known only after the next question to the server, so not while the device is dark or locked. After a restart it
fetches the timers again. Switched off it does not ring. While it waits for an answer, it rings afterwards.

## Status

**Fn + .** on STATUS shows more values: graphics cards, AI models, disks, network and more.

## Reading aloud

Answers to spoken questions are read aloud, the text is on the screen meanwhile.

- **Typed:** if the question starts with "Lies" (read), "Sag" (say) or "Sprich" (speak) or contains "vorlesen"
  (read aloud), the answer is read aloud, too. This needs the SD card and a server that knows typed requests.
- **Early start (at home):** the text appears as soon as it is ready, and the voice starts with the first sentence
  while the server is still speaking the rest. This needs a server that knows `fluss=1`. Otherwise, and over the
  relay, the sound arrives in one piece as before.
- **Stop:** press any key. The text stays.
- **Read along:** Fn + . turns the page, Fn + ; goes back. The voice keeps reading.

## Clicks in the speaker

The amplifier in the device is always on. When the audio chip changes between microphone and speaker, this
can be heard as a click. Which way of switching is silent can only be heard on the device:

1. Press **Fn + T**. Four ways follow, way 1 with one beep, way 2 with two and so on. After each there is
   half a second of silence before the switching.
2. Press the digit of the way that does not click. The device remembers it. Enter changes nothing.

Way 1 is the default. Way 4 switches as up to version 1.0.45.

## Build

Nothing has to be filled in: addresses, keys and names are entered on the device, see above. If you prefer to build the
address and root certificate of your server in, copy `src/site.example.h` to `src/site.h` and fill it in.

```
~/.platformio/penv/bin/pio run
```

The SD card folder `sd-inhalt/` holds ready firmware images for the Launcher.
