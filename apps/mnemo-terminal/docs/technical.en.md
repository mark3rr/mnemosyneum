# Mnemo-Terminal: technical notes

🇬🇧 **English** · 🇩🇪 [Deutsch](technik.de.md) · [Back to the overview](../README.md)

For everyone who connects the terminal to a server or changes the code. Handling and setup are described in the
[handbook](handbook.en.md).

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
- The other questions also go through `status`, so the webspace needs no change and does not see what is asked:
  `{"was": "hinweise"}`, `{"was": "termine"}`, `{"was": "listen"}`, `{"was": "notiz", "id", "text"}` and
  `{"was": "liste", "id", "liste", "titel", "aktion"}`.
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

The password is optional. If one is set, the device locks at start and with
**Fn + L**. With `terminal-sperre dunkel` it also locks when the screen goes dark. While locked it shows nothing, records nothing and asks the server nothing.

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

## Routes on the server

All below `/v1/terminal`, with the key in the header `X-Mnemo-Api-Key`.

| Route | Purpose |
|---|---|
| `POST /frage`, `POST /sprache` | question as text or recording |
| `GET /einkaufen`, `POST /einkaufen` | read the shopping list, propose an item |
| `GET /hinweise` | notices and running timers |
| `GET /termine` | `{"stand", "termine": [{"tag", "von", "bis", "titel", "ort"}]}` |
| `POST /notiz` | `{"id", "text"}`, becomes a proposal |
| `GET /listen` | `{"listen": [{"name", "nur_lesen", "hinzufuegen", "eintraege", "wartet"}]}` |
| `POST /liste` | `{"id", "liste", "titel", "aktion"}`, action `hinzufuegen` (add) or `abhaken` (tick), becomes a proposal |

Notes and list changes carry an `id`. The server accepts the same one only once, so the terminal may repeat it until an answer
arrives.

Lists that the Mac syncs by itself are read only on the terminal, because nobody is asked there any more. You allow ticking one by one in
`config/mnemo/terminal-listen.json`: `{"abhaken_ohne_ja": ["Einkaufen"]}`.

## Sleep and podcasts

- **Light sleep:** in the dark with the Wi-Fi off, at most 100 ms at a time. The keyboard chip (GPIO 11) and the timer that asks the motion
  sensor wake it. The clock drifts a little while sleeping, so the terminal fetches the time again about 10 minutes before an alarm if
  there is a Wi-Fi network. The keyboard line wakes by its level; its interrupt has to be switched off meanwhile, otherwise it fires without end and the
  watchdog restarts the device (fault in 1.1.0 to 1.2.0).
- **Podcast:** the episode goes to the card as `<id>.teil` and is renamed when complete. Interruptions are continued with `Range`.
  Downloading happens in small pieces in the main loop, the queue is in `/podcasts/warten.txt`. If another request needs the memory, the download gives its
  connection up meanwhile. Playback runs in a task of its own on core 0, the display then has only 8 bits of colour. The decoder is
  minimp3 with one change: the 16 KB of working memory come from the caller instead of the stack. Above 32 kHz the sound is filtered to
  half the sample rate, the output is mono.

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
