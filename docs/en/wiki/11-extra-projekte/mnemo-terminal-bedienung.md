# Using the Mnemo-Terminal: keys on the Cardputer ADV

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-terminal-bedienung.md)

The Mnemo-Terminal on the M5 Cardputer ADV has these keys and key combinations: Tab = next
page, Fn + Tab = previous page, Enter = send, Del = delete a character, hold Esc = speak, Fn + ; = scroll up,
Fn + . = scroll down, Fn + - = quieter, Fn + = louder, Fn + , = darker, Fn + / = brighter, Fn + L = lock, Fn + M = notices (there: digit = remove one, Del = remove all), Fn + R = restart, Fn + T = sound test. There are no
combinations with Ctrl. The Cardputer ADV is used with its keyboard only, the display is not
a touchscreen. The device shows German labels.

---

## Goal

After this article you can type and speak questions on the Cardputer ADV, change pages, set
up Wi-Fi and a password, and lock the device.

---

## Requirements

- A [Mnemo-Terminal](mnemo-terminal.md) that is set up (keys as of firmware 1.2.1).
  The page SETUP shows the version running on the Cardputer ADV. What differs in 1.0.45 is
  listed under "Common problems".
- For spoken questions on the Cardputer ADV: a microSD card in the slot.

---

## All key combinations at a glance

| Key on the Cardputer ADV | What it does |
|---|---|
| **Tab** | next page: STATUS, FRAGEN (ask), EINKAUF (shopping), KALENDER (calendar), NOTIZEN (notes), LISTEN (lists), WECKER (alarm clock), PODCAST, SETUP, TASTEN (keys) |
| **Fn + Tab** | previous page (from firmware 1.0.51 on) |
| **Fn + 1** to **Fn + 9**, **Fn + 0** | straight to the first to tenth page (from firmware 1.1.0 on) |
| **;** and **.** | up and down on KALENDER, NOTIZEN, LISTEN, WECKER and PODCAST while nothing is typed (from firmware 1.1.0 on) |
| **Fn + E** | on LISTEN: change an entry or rename a list (from firmware 1.1.0 on) |
| **Enter** | send the input; on STATUS: refresh now |
| **Del** | delete the last character |
| **hold Esc** (top left) | on FRAGEN: speak, releasing sends |
| **Fn + ;** | scroll up |
| **Fn + .** | scroll down; on STATUS: more values (from firmware 1.0.53 on) |
| **Fn + -** and **Fn + =** | quieter and louder (from firmware 1.0.59 on) |
| **Fn + ,** and **Fn + /** | display darker and brighter (from firmware 1.0.59 on) |
| **Fn + M** | show the notices (from firmware 1.0.53 on) |
| **Fn + L** | lock at once; without a password: set one |
| **Fn + R** | restart |
| **Fn + T** | sound test against clicks in the speaker |
| **any key** | wake a dark display; stop the reading aloud |

---

## Step by step

**Change the page on the Cardputer ADV:** Tab moves on, Fn + Tab goes back. After the last page
TASTEN comes STATUS again. Unfinished input is lost when you change the page.

**Type a question on the Cardputer ADV:** press Tab until FRAGEN, type the question, Enter. Scroll
long answers up with Fn + ; and down with Fn + .

**Ask a question by voice on the Cardputer ADV (speak instead of typing):** press Tab until FRAGEN. Hold the Esc key at the top
left, wait until "Sprich jetzt ..." (speak now) appears at the bottom, speak, release. A
recording is at most 60 seconds. The answer is shown and read aloud.

**Have something read aloud or repeated on the Cardputer ADV:** speak on FRAGEN (in German): "Sprich: Das
Essen ist fertig" or "Sag Guten Morgen" speaks exactly this text in the chosen voice. "Lies mir das Rezept
Tiramisu vor" (recipe), "Lies mir die Einkaufsliste vor" (shopping list) and "Lies mir den Artikel über die
Nachtschicht vor" (article) read the content instead of summarising it. "Lies das noch mal vor" repeats the
last answer.

**Reading aloud on the Cardputer ADV by keyboard (typed):** from firmware 1.0.54 on it also works typed, if
the input starts with "Lies" or "Lese" (read), "Sag" (say) or "Sprich" (speak) or contains "vorlesen" (read
aloud), for example "sag: Das Essen ist fertig". This needs the SD card in the slot. Other typed questions
are answered as text only.

**Early start of reading aloud on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.55 on, at home the
text appears as soon as it is ready, and the voice starts with the first sentence while the server is still
speaking the rest. Away from home, over the relay, the sound arrives in one piece as before. Tested in the
simulator.

**Limits of reading aloud on the Cardputer ADV:** it cannot read notes and messages. Of a long article you
hear the beginning, about three minutes. With long texts it takes a good minute until the voice starts. Away
from home a very long recipe arrives as text only.

**Stop the reading on the Cardputer ADV:** press any key, the text stays. Fn + ; and Fn + . scroll the
text while the voice keeps reading.

**Change volume and brightness on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.59 on, Fn + - is quieter and
Fn + = louder (level 0 to 10, at 0 the sound is off). Fn + , makes the display darker, Fn + / brighter (level 1 to
10). A bar shows the level. It works on every page, while reading aloud and while locked, and is kept after a restart.
A timer always rings at full volume.

**Change or switch off the start sound of the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.62 on, the device
plays the file `/startton.wav` from the SD card while the logo is shown (WAV, 16 kHz, mono, at most 10 seconds), as
loud as the volume setting. Another file with this name replaces the sound, without the file it stays silent. Any key
ends it. A ready sound is in the project under `apps/mnemo-terminal/sd-card/`.

**Keep the iPhone hotspot on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.60 on, Wi-Fi stays on for 30 more
minutes on an iPhone hotspot after the display went dark, and reconnects by itself in that time. This costs battery.
After that, open "Personal Hotspot" in the iPhone settings once.

**Stop clicks on the Cardputer ADV:** press Fn + T. Four ways of switching follow, way 1 with one beep,
way 2 with two and so on. Then press the digit of the way that does not click. The Cardputer ADV
remembers it.

**Calendar on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.1.0 on, the page KALENDER shows the events of the next 14
days, read only. Enter loads again. The last state is kept on the SD card and is there without a network, too.

**Create a note on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.1.0 on, just type on the page NOTIZEN, Enter saves it on
the SD card. With a network it goes to the iPhone app as a proposal. After your yes the Mac creates it in Apple Notes (iCloud) in the
folder "Mnemo".

**To-do lists on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.1.0 on, type a name on the page LISTEN and press Enter: a new
list. Inside the list, typing and Enter adds an entry, Enter ticks it, Fn + E changes it, Del twice deletes it, Esc goes back. The lists
are text files in `/listen` on the SD card and need no network.

**iCloud lists on the Mnemo-Terminal (Cardputer ADV):** lists of Apple Reminders that you shared in the iPhone app appear in cyan on the
page LISTEN. Adding and ticking are proposals that you confirm in the iPhone app. Lists that the Mac syncs by itself are read only on the
terminal. You can allow ticking there list by list, see [Mnemo-Terminal](mnemo-terminal.md). Changing and deleting only works in Apple Reminders.

**Set an alarm on the Mnemo-Terminal (Cardputer ADV) without a server:** from firmware 1.1.0 on, type `7:30`, `7:30 mo-fr Get up` or
`+10 Tea` (timer in 10 minutes) on the page WECKER, Enter. When it rings, the space bar gives 5 more minutes, any other key ends it.

**Listen to a podcast on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.1.0 on, type the name on the page PODCAST, Enter searches,
Enter again subscribes. Enter downloads an episode and then plays it, l only downloads it. From firmware 1.2.1 on both go on in the background, on
every page and with a dark display. Space bar = pause, comma and slash jump, t = sleep timer, Del ends. MP3 only.

**Fetch new podcast episodes automatically on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.2.0 on it keeps the 3 newest episodes of every
subscription on the SD card, never over an iPhone hotspot. Switch it off on SETUP, line "Podcasts von selbst laden".

**Headphones on the Mnemo-Terminal (Cardputer ADV):** headphones with a 3.5 mm plug work, the speaker then switches off. USB-C and Bluetooth headphones do
not work directly: the USB-C port does not supply power, and the chip only has Bluetooth LE.

**Switch options of the Mnemo-Terminal (Cardputer ADV) on and off:** from firmware 1.2.0 on SETUP shows every option with "an" (on) or "aus" (off). Select
with ; and ., Enter switches.

**Picking up wakes the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.68 on. Without a key press it goes dark again after 20 seconds.
Switch it on and off on SETUP, line "Anheben macht hell".

**Putting the Mnemo-Terminal (Cardputer ADV) down switches the display off:** from firmware 1.1.1 on, switch on "Ablegen macht dunkel" on SETUP. When it lies
still for 1 to 2.5 seconds after being put down, it goes dark. A key press after that keeps it on.

**Shopping list on the Cardputer ADV:** press Tab until EINKAUF. Typing an item and Enter creates
a proposal. It reaches the list only when you confirm it in the iPhone app.

**Status on the Cardputer ADV:** the page STATUS shows the time, processor, memory, services and
night shift of the server. Enter refreshes at once. From firmware 1.0.53 on, Fn + . shows more values
such as graphics cards, AI models, disks and network, Fn + ; goes back up.

**Notices on the Cardputer ADV (notifications):** from firmware 1.0.53 on, the device announces open
proposals and server warnings with a soft tone and a line at the bottom. The number at the top right
counts all of them. Fn + M opens the list, any other key closes it. Confirming is only possible in the
iPhone app. What appears here is chosen on the dashboard under
[Notifications](../02-dienste/mitteilungen.md).

**Removing or deleting notices on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.56 on, open the
list with Fn + M; the digit in front of an entry removes that one, Del removes all listed ones. This only
changes what the device shows: a proposal still waits in the iPhone app, and a fault is not fixed by it. If the
fault comes back after it was fixed, it is announced again. Settled entries disappear by themselves.

**Timers and alarms on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.57 on, say or type "Timer 8 Minuten
für die Nudeln" (8 minutes for the pasta) or "Weck mich um 7" (wake me at 7) on FRAGEN. When the time is up, the
device rings loudly, also dark, locked and without a network. Any key ends the alarm, otherwise it stops after 2
minutes. In the last hour the time left replaces the clock at the top, Fn + M shows all timers. To stop one:
"Stopp den Timer".

**When a timer does not ring on the Mnemo-Terminal (Cardputer ADV):** if the device is switched off, or if the timer
was set in the chat and the device has been dark or locked since. While it waits for an answer, it rings
afterwards.

**When the Cardputer ADV asks for notices:** about every 2 minutes, but not while you type or speak,
not while locked and not with a dark display. Missed ones follow after waking or unlocking.

**Set up Wi-Fi on the Cardputer ADV:** press Tab until SETUP. The key n adds a network: name, Enter,
password, Enter. Enter on the line WLAN shows the saved networks: ; and . select one, Enter edits it, d deletes it, p makes it
the preferred one. Del with empty input cancels.

**Delete stored answers on the Mnemo-Terminal (Cardputer ADV):** from firmware 1.0.58 on, press x on SETUP, type "ja"
(yes), Enter. This deletes all recordings and answers on the SD card. From this version on, private answers are not
kept at all, the device then shows "privat, nicht gespeichert" (private, not stored).

**Set a password on the Cardputer ADV:** press Tab until SETUP, press s (shown in the line
"Passwort"), type a new password of at least 4 characters, Enter. The terminal then locks at
start and with Fn + L. From firmware 1.0.68 on it locks with a dark display only if you switch that on with the line "Sperren, wenn es dunkel wird" on SETUP,
before that always after three minutes.

**Change or switch off the password on the Cardputer ADV:** on SETUP press s, enter the current
password first, then the new one. An empty new password switches the lock off.

**Fn + L on the Cardputer ADV (lock):** Fn + L locks the Mnemo-Terminal at once. If no password is
set yet, it asks for a new one from firmware 1.0.47 on.

**Fn + R and Fn + T on the Cardputer ADV:** Fn + R restarts the device. Fn + T starts the sound test
against clicks in the speaker.

**Unlock the Cardputer ADV:** type the password, Enter. From the third wrong try on the device waits
10 seconds, then longer each time, at most 5 minutes.

**Forgotten the password of the Cardputer ADV:** connect it by USB, open a serial console with 115200
baud and send `terminal-zuruecksetzen ja`. This deletes the password, the key and all Wi-Fi networks,
afterwards the Mnemo-Terminal has to be set up again.

---

## Verification

On the Cardputer ADV the page SETUP shows the connected Wi-Fi, the version and, in the line
"Passwort", whether one is set ("an" = on, "aus" = off).

---

## Common problems

**The display of the Cardputer ADV is dark:** it dims after 45 seconds and switches off after 90
seconds (before firmware 1.0.68: three minutes) to save the battery. Any key wakes it, that first key press is not taken as input.

**Speaking on the Cardputer ADV does not work:** it works only on the page FRAGEN, with an SD card in
the slot and while the device is unlocked.

**"Server startet gerade neu" (server is restarting) on the Cardputer ADV:** the device has already sent
the question twice. Wait a moment and ask again.

**The Cardputer ADV still runs firmware 1.0.45:** there the reading cannot be stopped, Fn + T plays only a
test tone, and instead of the line "Passwort" the right side says "Sperre an" or "Sperre aus" (lock on
or off). The key s is the same. Fn + L does nothing without a password.

**The page TASTEN is missing on the Cardputer ADV:** it lists all key combinations on the device itself and
comes with firmware 1.0.51. Before that, SETUP is the last page and Fn + Tab moves on like Tab.

**What has been tested on the Mnemo-Terminal (Cardputer ADV):** 1.0.54 is confirmed (2026-12-28): the firmware
runs on the device, including typed read-aloud requests. The other changes since 1.0.48 (notices, more status
values, Fn + Tab, no click on leaving the page) have individually been tested in the simulator only, and so have 1.0.55 to 1.0.60
(keeping the hotspot, too). The start sound of 1.0.62 and the charging display of 1.0.66 are confirmed on the device. With 1.2.1,
SETUP and podcasts (downloading, listening in the background) are confirmed on the device, too. Calendar, notes, lists and alarm clock were mostly tested in
the simulator.

**The Mnemo-Terminal (Cardputer ADV) restarts by itself:** firmware 1.1.0 to 1.2.0 could hang when a key woke it from sleep. Fixed from 1.2.1 on. After a
crash the reason is at the bottom of SETUP and in `/absturz.txt` on the SD card.

---

## Undo

Everything on the page SETUP can be changed there again. Only the reset by USB is final.

---

## Further reading

- [Handbook for the Mnemo-Terminal](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbook.en.md): everything in one place, with pictures
- [Mnemo-Terminal](mnemo-terminal.md): setup, remote access and technology
- [Extra projects – overview](../../../wiki/11-extra-projekte/uebersicht.md)
