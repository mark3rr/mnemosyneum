# Using the Mnemo-Terminal: keys on the Cardputer ADV

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-terminal-bedienung.md)

User manual for the Mnemo-Terminal on the M5 Cardputer ADV: all pages, keys and key
combinations. The Cardputer ADV is used with its keyboard only, the display is not a
touchscreen. The device shows German labels.

---

## Goal

After this article you can type and speak questions on the Cardputer ADV, change pages, set
up Wi-Fi and a password, and lock the device.

---

## Requirements

- A [Mnemo-Terminal](mnemo-terminal.md) that is set up (keys as of firmware 1.0.45).
- For spoken questions on the Cardputer ADV: a microSD card in the slot.

---

## All key combinations at a glance

| Key on the Cardputer ADV | What it does |
|---|---|
| **Tab** | next page: STATUS, FRAGEN (ask), EINKAUF (shopping), SETUP |
| **Enter** | send the input; on STATUS: refresh now |
| **Del** | delete the last character |
| **hold Esc** (top left) | on FRAGEN: speak, releasing sends |
| **Fn + ;** | scroll up |
| **Fn + .** | scroll down |
| **Fn + L** | lock at once (only with a password set) |
| **Fn + R** | restart |
| **Fn + T** | test tone for the speaker |
| **any key** | wake a dark display |

---

## Step by step

**Change the page on the Cardputer ADV:** Tab moves on, after SETUP comes STATUS again. There is
no way back. Unfinished input is lost when you change the page.

**Type a question on the Cardputer ADV:** press Tab until FRAGEN, type the question, Enter. Scroll
long answers up with Fn + ; and down with Fn + .

**Speak a question on the Cardputer ADV:** press Tab until FRAGEN. Hold the Esc key at the top
left, wait until "Sprich jetzt ..." (speak now) appears at the bottom, speak, release. A
recording is at most 60 seconds. The answer is shown and read aloud.

**Shopping list on the Cardputer ADV:** press Tab until EINKAUF. Typing an item and Enter creates
a proposal. It reaches the list only when you confirm it in the iPhone app.

**Status on the Cardputer ADV:** the page STATUS shows the time, processor, memory, services and
night shift of the server. Enter refreshes at once.

**Set up Wi-Fi on the Cardputer ADV:** press Tab until SETUP. The key n adds a network: name, Enter,
password, Enter. Fn + ; and Fn + . select a saved network, Enter edits it, d deletes it, p makes it
the preferred one. Del with empty input cancels.

**Set a password on the Cardputer ADV:** press Tab until SETUP, press s (shown at the bottom as
"Sperre", lock), type a new password of at least 4 characters, Enter. The terminal then locks at
start, after three minutes without input and with Fn + L.

**Change or switch off the password on the Cardputer ADV:** on SETUP press s, enter the current
password first, then the new one. An empty new password switches the lock off.

**Unlock the Cardputer ADV:** type the password, Enter. From the third wrong try on the device waits
10 seconds, then longer each time, at most 5 minutes.

**Forgotten the password of the Cardputer ADV:** connect it by USB, open a serial console with 115200
baud and send `terminal-zuruecksetzen ja`. This deletes the password, the key and all Wi-Fi networks,
afterwards the Mnemo-Terminal has to be set up again.

---

## Verification

On the Cardputer ADV the page SETUP shows "Sperre an" (lock on) or "Sperre aus" (lock off) on the
right and the connected Wi-Fi above it.

---

## Common problems

**The display of the Cardputer ADV is dark:** it dims after 45 seconds and switches off after three
minutes to save the battery. Any key wakes it, that first key press is not taken as input.

**Speaking on the Cardputer ADV does not work:** it works only on the page FRAGEN, with an SD card in
the slot and while the device is unlocked.

**Fn + L on the Cardputer ADV does nothing:** no password is set yet.

---

## Undo

Everything on the page SETUP can be changed there again. Only the reset by USB is final.

---

## Further reading

- [Mnemo-Terminal](mnemo-terminal.md): setup, remote access and technology
- [Extra projects – overview](uebersicht.md)
