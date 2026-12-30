# Handbook for the Mnemo-Terminal 1.2.1

🇬🇧 **English** · 🇩🇪 [Deutsch](handbuch.de.md) · [Back to the overview](../README.md)

The interface of the device is German; the page names below are the ones you see on the screen.

1. [What you need](#1-what-you-need)
2. [Installing the firmware](#2-installing-the-firmware)
3. [Setting it up](#3-setting-it-up)
4. [Handling and all keys](#4-handling-and-all-keys)
5. [The pages](#5-the-pages)
6. [Services of your own instead of a server](#6-services-of-your-own-instead-of-a-server)
7. [All settings](#7-all-settings)
8. [Name, logo and start sound](#8-name-logo-and-start-sound)
9. [Battery and saving power](#9-battery-and-saving-power)
10. [SD card](#10-sd-card)
11. [Security and privacy](#11-security-and-privacy)
12. [Troubleshooting](#12-troubleshooting)
13. [Building it yourself](#13-building-it-yourself)

## 1. What you need

- an **M5Stack Cardputer ADV**
- a **microSD card**, FAT32. Notes, lists, podcasts and spoken questions need it.
- a **2.4 GHz Wi-Fi**. The device cannot use 5 GHz.
- for installing: the M5Launcher on the device **or** a USB cable and a computer

Everything else is optional: a Mnemosyneum server, Home Assistant or an AI of your own.

## 2. Installing the firmware

### With the M5Launcher (recommended)

The [M5Launcher](https://github.com/bmorcelli/Launcher) starts programs from the SD card and keeps the others.

1. Copy `mnemo-terminal-1.2.1.bin` to the SD card.
2. Select the file in the launcher and install it.

### Over USB

**This replaces everything on the device, the launcher too.** Take the file with `-usb` in its name.

1. Connect the Cardputer with a data cable and switch it on.
2. Run this command (needs Python and `pip install esptool`):

```
esptool --chip esp32s3 write-flash 0x0 mnemo-terminal-1.2.1-usb.bin
```

If the device is not found: switch it off, hold the **G0** button, switch it on and try again.

### Comparing the checksum

`shasum -a 256 mnemo-terminal-1.2.1.bin` (Windows: `certutil -hashfile FILE SHA256`) has to give the number in
[`SHA256SUMS`](../firmware/SHA256SUMS).

## 3. Setting it up

### Only Wi-Fi: on the device

**Fn + 9** opens SETUP. Key **n**, network name, Enter, password, Enter. Up to 8 networks fit, **p** marks the preferred one.
A phone hotspot works the same way.

### Everything else: the setup file

1. Open the [template](../sd-card/mnemo-setup.example.txt) in a plain text editor.
2. Remove the `#` in front of the lines you need and enter your values.
3. Save it as **`mnemo-setup.txt`** in the top folder of the SD card and start the terminal.

The terminal takes the values over, overwrites the file and deletes it, because it can hold keys. The same lines
also work over USB, in a serial console at 115200 baud.

### With a Mnemosyneum server

```
terminal-server https://my-server.local:1443
terminal-zertifikat ca.pem
terminal-schluessel THE-KEY-FROM-THE-SERVER
```

`ca.pem` is the root certificate of your server and goes on the card, too. For the road there is the encrypted relay, see the
[technical notes](technical.en.md#relay). Calendar, notes and iCloud lists need a server with ADR-0229.

## 4. Handling and all keys

Every page has a symbol at the top, the open one shows its name. On the right: number of notices, clock or remaining time of a
timer, battery.

| Key | Effect |
|---|---|
| **Tab**, **Fn + Tab** | next, previous page |
| **Fn + 1** to **Fn + 9**, **Fn + 0** | straight to the first to tenth page |
| **;** and **.** | on KALENDER, NOTIZEN, LISTEN, WECKER, PODCAST: up and down |
| **Fn + ;** and **Fn + .** | scroll anywhere |
| **Enter** | send, open, tick, switch on and off |
| **Del** | delete a character; with an empty input the selected entry |
| **Esc** (top left) | back, drop the input; **hold** on FRAGEN = talk |
| **Fn + E** | on LISTEN: change an entry or rename a list |
| **Fn + -**, **Fn + =** | quieter, louder |
| **Fn + ,**, **Fn + /** | darker, brighter |
| **Fn + M** | notices of the server |
| **Fn + L** | lock at once |
| **Fn + R** | restart |
| **Fn + T** | sound test against clicks |

As soon as something is typed, **;** and **.** are ordinary characters. If the screen is dark, the first key only wakes it.

## 5. The pages

### STATUS and FRAGEN (ask)

<img src="bilder/status.png" alt="Page STATUS" width="360"> <img src="bilder/fragen.png" alt="Page FRAGEN" width="360">

STATUS shows the server, **Fn + .** more values. On FRAGEN type and press Enter. Or hold **Esc**, wait for "Sprich jetzt ...",
talk (at most 60 seconds) and let go.

### KALENDER (calendar)

<img src="bilder/kalender.png" alt="Page KALENDER with events for today, tomorrow and Wednesday" width="360">

The next 14 days, read only. **Enter** loads again, otherwise every 15 minutes while the page is open. The last state is kept on the
card and is there without a network; its age is shown at the bottom.

- **With a Mnemosyneum server** it works by itself. The calendars are set on the server in
  `config/mnemo/terminal-kalender.json`, for example `{"kalender": ["calendar.familie"], "tage": 14}`.
- **Straight from Home Assistant:** create a long-lived token (profile → security) and enter:

```
terminal-kalender http://homeassistant.local:8123
terminal-kalender-schluessel THE-LONG-LIVED-TOKEN
terminal-kalender-namen calendar.family,calendar.work
```

The token may do everything your Home Assistant account may do. Create an account of its own without administrator rights.

### NOTIZEN (notes)

<img src="bilder/notizen.png" alt="Page NOTIZEN with two notes" width="360">

Just type, **Enter** saves (at most 1,000 characters). Every note is a text file on the card at once. **Enter** on a note opens it,
**Del** twice deletes it from the terminal.

- **With a Mnemosyneum server** it then goes to the iPhone app as a proposal. After your yes the Mac creates it in Apple Notes in the
  folder "Mnemo", so it is in iCloud, too. The Mac has to be awake for this.
- **Without a network** it says "wartet" (waiting), the terminal hands it over later.
- **Deleted on the terminal** does not mean deleted in iCloud.

### LISTEN (lists)

<img src="bilder/listen.png" alt="Overview of the lists" width="360"> <img src="bilder/liste.png" alt="A list with three entries" width="360">

**Local lists** (white) are on the card and need no network:

| You want | How |
|---|---|
| a new list | type a name, Enter |
| a new entry | open the list, type, Enter |
| to tick | select the entry, Enter; once more = open again |
| to change | select the entry, **Fn + E**, change the text, Enter; Esc cancels |
| to rename | **Fn + E** in the overview |
| to delete | **Del** twice; ticked entries at once |

Every list is a text file in `/listen`, one line per entry: `[ ] open` or `[x] done`. You can edit them on a computer. Limits: 30 lists,
100 entries per list.

**iCloud lists** (cyan) are lists of Apple Reminders that you shared in the Mnemosyneum app on the iPhone. You see the open entries and can
**add** and **tick** them. Both are proposals and say "wartet" (waiting) until you say yes in the app. Changing and deleting only works in
Apple Reminders. Lists that the Mac syncs by itself are read only here.

### WECKER (alarm clock)

<img src="bilder/wecker.png" alt="Page WECKER with two alarms and a timer" width="360">

| Input | Meaning |
|---|---|
| `7:30` | once, at the next 7:30 |
| `7:30 mo-fr Get up` | Monday to Friday, with a text |
| `9 sa,so` | Saturday and Sunday at 9 |
| `6:45 täglich` | every day; also `werktags` (weekdays), `wochenende` (weekend) |
| `+10 Tea` | timer, in 10 minutes |

The days are German: mo, di, mi, do, fr, sa, so. **Enter** switches an alarm off and on again, **Del** deletes it. It rings loudly, also dark,
locked and without a network. The **space bar** gives 5 more minutes, any other key ends it, otherwise it stops after 2 minutes.

- **Switched off, nothing rings.** The switch on the side has to be ON.
- After switching on the terminal needs Wi-Fi once to get the time.
- Alarms survive a restart, timers do not. Limit: 12 alarms.

### PODCAST

<img src="bilder/podcast.png" alt="Episodes of a podcast" width="360"> <img src="bilder/laden.png" alt="Downloading an episode with a bar" width="360"> <img src="bilder/player.png" alt="Playing an episode" width="360">

1. Type a name, Enter. The search uses the directory of Apple Podcasts. You can also type the address of a feed.
2. Select a result, Enter: subscribed, the 15 newest episodes appear.
3. **Enter** downloads the episode and then plays it, **l** only downloads it. "da" means: it is on the card.

**Downloading** goes on in the background: on other pages, with a dark screen and after a restart. **Esc** leaves the display, **Del** cancels. While a
podcast plays the download pauses, because there is not enough memory for both.

**Listening** also goes on on every page and in the dark. Talking and alarms interrupt it, afterwards it continues by itself.

| Key while listening | Effect |
|---|---|
| **space bar** | pause and continue, on every page while nothing is typed |
| **,** and **/** | 15 seconds back, 30 seconds forward |
| **;** and **.** | louder, quieter (on other pages Fn + = and Fn + -) |
| **t** | sleep timer: 15, 30, 45, 60 minutes, at the end of the episode, off |
| **Esc** | look at other episodes, the sound goes on |
| **Del** | end; the place is remembered |

**The 3 newest episodes** of every subscription are fetched automatically once the terminal has been dark for two minutes: on the charger every 6
hours, otherwise once a day with at least 60 % battery, never over an iPhone hotspot. Older ones that came this way are deleted again. Episodes you
downloaded or started stay. "Neueste Folgen jetzt laden" starts it at once, you can switch it off on SETUP.

**Headphones:** the 3.5 mm jack works, the speaker then switches off. USB-C headphones do not work, because the USB-C port of the device does not supply
power. Bluetooth headphones do not work directly, the chip only has Bluetooth LE. Buttons on the cable are not connected.

Delete subscriptions and episodes with **Del** twice. MP3 only, the sound is mono. The search is set to Germany, another country with
`terminal-land GB`.

### EINKAUF (shopping), SETUP and TASTEN (keys)

EINKAUF needs a Mnemosyneum server. **Enter** ticks an item, typing and Enter proposes a new one. You confirm both in the iPhone app. For lists that your
Mac syncs by itself, ticking has to be allowed on the server first ([technical notes](technical.en.md#routes-on-the-server)).

<img src="bilder/setup.png" alt="Page SETUP with options and their state" width="360">

SETUP shows every option with its state. **;** and **.** select, **Enter** changes ("an" = on, "aus" = off):

| Line | Meaning |
|---|---|
| WLAN | opens the networks: **Enter** change, **n** new, **d** delete, **p** prefer, **Esc** back |
| Passwort | set, change or (empty) switch off the password |
| Sperren, wenn es dunkel wird | lock when the screen goes dark; off: only at start and with Fn + L |
| Anheben macht hell | picking it up wakes the screen if it was lying still before |
| Ablegen macht dunkel | putting it down switches the screen off; preset: off |
| Stromsparschlaf | light sleep in the dark |
| Podcasts von selbst laden | the 3 newest episodes per subscription |
| Gespeicherte Antworten | deletes recordings and answers on the card |
| Akku, Version, Speicher | battery, version, memory: only to look at |
| Neustart: ... | only there if the device crashed the last time, see [Troubleshooting](#12-troubleshooting) |

## 6. Services of your own instead of a server

Questions also work without Mnemosyneum. Only an AI with the OpenAI interface is needed, for example Ollama at home:

```
terminal-ki http://192.168.1.10:11434/v1
terminal-ki-modell MODEL-NAME
terminal-erkennung http://192.168.1.10:8000/v1
terminal-erkennung-modell whisper-1
terminal-stimme http://192.168.1.10:8001/v1
terminal-stimme-modell tts-1
terminal-stimme-name alloy
```

Recognition and voice are optional. In detail:
[Build and adapt the Mnemo-Terminal yourself](../../../docs/en/wiki/11-extra-projekte/mnemo-terminal-eigenes.md).

## 7. All settings

As a line in `mnemo-setup.txt` or over USB. `-` as value removes an entry.

| Line | Meaning |
|---|---|
| `terminal-wlan <name>\|<password>` | add or change a Wi-Fi network |
| `terminal-server <https address>` | Mnemosyneum server |
| `terminal-schluessel <key>` | key for this server |
| `terminal-zertifikat <file>` | root certificate of your own (PEM, at most 3,900 bytes) |
| `terminal-relay`, `-relay-token`, `-relay-key` | relay for the road |
| `terminal-ki`, `-ki-schluessel`, `-ki-modell`, `-ki-anweisung` | AI of your own |
| `terminal-erkennung`, `-schluessel`, `-modell` | speech recognition of your own |
| `terminal-stimme`, `-schluessel`, `-modell`, `-name` | voice of your own |
| `terminal-sprache en` | spoken language |
| `terminal-kalender`, `-kalender-schluessel`, `-kalender-namen` | calendar straight from Home Assistant |
| `terminal-land GB` | country of the podcast search |
| `terminal-zeitzone <TZ>` | preset `CET-1CEST,M3.5.0,M10.5.0/3` |
| `terminal-name <text>` | name on the screen, at most 24 characters |
| `terminal-passwort <text>` | device password, at least 4 characters |
| `terminal-sperre start` or `dunkel` | lock only at start and with Fn + L, or also when the screen is dark |
| `terminal-anheben an` or `aus` | picking it up wakes the screen, on or off |
| `terminal-ablegen an` or `aus` | putting it down switches the screen off, on or off |
| `terminal-podcasts-laden an` or `aus` | fetch the 3 newest episodes per subscription, on or off |
| `terminal-schlaf an` or `aus` | light sleep in the dark, on or off |
| `terminal-info` | shows everything that is set, without keys (USB only) |
| `terminal-zuruecksetzen ja` | deletes all settings (USB only) |

A new address deletes the key of the old one, so it never goes to a foreign server.

## 8. Name, logo and start sound

- **Name:** `terminal-name Jarvis`
- **Logo:** `/logo.png` on the card, at most 40 KB. It is reduced to 120 x 100 pixels.
- **Start sound:** `/startton.wav` on the card, at most 10 seconds, 16-bit WAV. Without the file it starts silently. A ready one is in
  [`sd-card/startton.wav`](../sd-card/startton.wav).

## 9. Battery and saving power

- The screen is dimmed after 45 seconds and goes off after 90 seconds.
- In the dark the terminal switches off Wi-Fi, screen and gyroscope and sleeps between short looks at the keys and the motion sensor. On an
  iPhone hotspot the Wi-Fi stays on for 30 minutes, because the iPhone would hide the hotspot otherwise.
- **What saves most:** lower the brightness (**Fn + ,**), download podcasts beforehand, switch picking up off (SETUP).
- **Putting it down switches off** ("Ablegen macht dunkel" on SETUP): when the device lies completely still for 1 to 2.5 seconds after being put
  down, the screen goes off. A key press after that keeps it on. This does not apply to loading and listening on the podcast page. If you rest it firmly on something while reading, it can go dark in your hand, too.
- It does not sleep while connected to a computer, so the USB connection stays.

**Battery symbol:** yellow below 25 %, red below 10 %, with a bolt while charging. Percent and voltage are on SETUP. The device has no fuel gauge,
both are estimated from the voltage. On a plain charger the bolt appears only after some minutes.

**Charging:** the switch on the side has to be **ON**. On OFF the battery is cut off, SETUP then says "voll oder Schalter auf OFF" (full, or switch
on OFF).

## 10. SD card

| Path | Content |
|---|---|
| `/notizen`, `/notizen/offen` | notes; `offen` = not handed over yet |
| `/listen` | local to-do lists |
| `/podcasts` | subscriptions, episodes and remembered places |
| `/kalender.json`, `/icloud.json` | last state of the calendar and the iCloud lists |
| `/absturz.txt` | only after a crash: during what, free memory, running time; no content |
| `/aufnahmen`, `/antworten` | spoken questions and answers, only those that are not private |
| `/logo.png`, `/startton.wav`, `/mnemo-setup.txt` | your files |

An hour of podcast at 128 kbit/s takes about 58 MB. Nothing is tidied up automatically.

## 11. Security and privacy

- **The card is not encrypted.** Whoever takes it out can read notes, lists and calendar. The password only protects the device.
- **The password** locks at start and with Fn + L. Otherwise anyone can open a dark but running terminal. If you do not want that, switch on
  "Sperren, wenn es dunkel wird" on SETUP.
- **Forgotten:** `terminal-zuruecksetzen ja` over USB. This also deletes keys and Wi-Fi networks.
- **The terminal only proposes.** Shopping list, notes and iCloud lists are changed by your yes in the iPhone app.
- **Lost?** Lock its key on the server. It can be read out of the device with tools.
- **Podcasts** come straight from the publisher. The publisher and its counting services see your IP address, Apple sees the search term.
- **`http://`** sends everything unencrypted, keys too. Use it only in your own home network.

## 12. Troubleshooting

| Message or problem | Solution |
|---|---|
| No Wi-Fi | 2.4 GHz only; check name and password on SETUP |
| "Der Server kennt den Kalender noch nicht" | update the Mnemosyneum server |
| "Der Server liefert keinen Kalender" | on the road: the relay service on the server has to be new, too |
| "Gespeichert, der Server nimmt noch keine Notizen" | the note is on the card and goes out after the update |
| iCloud lists are missing | choose lists in the iPhone app under reminders |
| "Diesen Podcast gibt es nicht als MP3" | the terminal cannot play this format |
| "Karte antwortet nicht" (card does not answer) | the download goes on by itself after a minute; if it happens often, use another SD card |
| The device restarts by itself | the bottom of SETUP and `/absturz.txt` on the card say during what; please include that in a report |
| "Zu wenig Speicher" | restart with **Fn + R** |
| The alarm does not ring | switch ON? Does the terminal show the time? Is the alarm "an"? |
| Wrong time | connect to Wi-Fi for a moment; outside Central Europe set `terminal-zeitzone` |
| Keys do not react in the dark | `terminal-schlaf aus`, then please report it |
| Picking it up does not wake it | it must have been lying still before; SETUP, "Anheben macht hell" |
| Clicks in the speaker | **Fn + T**, then press the number at which it was silent |
| Battery empty despite the cable | switch to ON, plug the cable in again |

## 13. Building it yourself

```
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-terminal
pio run
```

The result is `.pio/build/cardputer/firmware.bin`, `pio run -t upload` installs it directly. Nothing has to be filled in. Ways to the server, relay
and protocol are described in the [technical notes](technical.en.md).
