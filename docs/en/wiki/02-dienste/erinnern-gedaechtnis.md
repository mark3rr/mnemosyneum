# Reminders and memory

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/erinnern-gedaechtnis.md)

Mnemosyneum reminds you of something at the right time. The Mnemo-Terminal also knows what you
talked about before.

---

## Goal

After this article you set reminders with one sentence and ask about earlier conversations.

---

## Requirements

- for messages on the phone: the [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md) with
  notifications switched on
- for the memory: a [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)

---

## Step by step

### Be reminded

Reminders are understood in German.

1. Type or say a sentence with a **time** and a **subject**, for example:
   - "Erinnere mich in 20 Minuten an den Ofen" (in 20 minutes, the oven)
   - "Erinnere mich morgen um 9 an den Anruf" (tomorrow at 9, the call)
   - "Erinnere mich am 3. Februar um 14 Uhr an die Steuer" (on 3 February at 2 pm, the taxes)
   - "Erinnere mich jeden Donnerstag um 19 Uhr an die Tonne" (every Thursday at 7 pm, the bin)
2. The answer names day and time. If something is wrong, delete the reminder and say it again.
3. A message arrives at that time. Choose where under [Notifications](mitteilungen.md), entry
   **Timed reminders**. It also arrives during quiet hours.

If the time is missing, Mnemosyneum asks "Wann?" (when). Without a clock time it is 9 am, "morgen
früh" means 8 am and "heute Abend" 7 pm.

**View and delete:** "Welche Erinnerungen habe ich?" and "Lösch die Erinnerung an den Ofen". Or on
the dashboard tile **Reminders**.

**Where it works:** on the Mnemo-Terminal, in the chat, with Home Assistant and its voice devices,
in the Mac app and on the dashboard page.

### Timers

- **Set:** "Timer 10 Minuten" or "Timer 8 Minuten für die Nudeln" (for the pasta). Several at a time work.
- **Ask:** "Wie lange läuft der Timer noch?" (how long is left)
- **Stop:** "Stopp den Timer" or "Stopp alle Timer" (all of them).

This works on the Mnemo-Terminal and in the chat. When the time is up, a message arrives at once. If a
speaker at home should say so as well, also choose **Spoken** for **Timers and alarms** under
[Notifications](mitteilungen.md). With the Home Assistant app on the iPhone it sounds three times there, even if
the phone is silent ([how to allow it](mitteilungen.md)). On the voice device of Home Assistant you set timers directly, it
then rings by itself.

### If the terminal misheard

What you say is corrected before it is answered, for example "Teil mal acht Minuten" to "Timer acht
Minuten". The top of the screen shows what was understood. If it is wrong, say or type **"Nein, ich meinte …"**
(no, I meant) and the right sentence. It is then answered again, and the same mistake is repaired by itself next
time. **Delete all conversations** on the dashboard also deletes these learned pairs.

### Alarms and timers on the iPhone

Not yet tested on an iPhone. The app "Mnemo" shows the card **Timers and alarms** on its dashboard. From iOS 26 on
it rings like Apple's alarm clock, also when the iPhone is silent or a focus is on.

1. Tap **5**, **10** or **15 min**, or write "Weck mich um 7" (wake me at 7, in German).
2. Allow alarms the first time.
3. Check the bell of the entry: if it is filled, iOS has accepted the alarm.

A timer set **elsewhere** (Mnemo-Terminal, chat) rings on the iPhone only if the app fetched it before. In the
background iOS decides when that happens; for short timers it is often too late. If in doubt, open the app briefly
and look at the bell. In the Shortcuts app the action is called **Mnemo-Timer stellen**.

### Ask about earlier conversations

On the Mnemo-Terminal, typed or spoken:

- "Was habe ich dich gestern gefragt?" (what did I ask you yesterday)
- "Worüber haben wir letzte Woche gesprochen?" (what did we talk about last week)
- "Weißt du noch, welches Buch du mir empfohlen hast?" (which book did you recommend)

**Have something noted:** "Merk dir, dass mein Auto auf Platz 14 steht" (remember that my car is in
space 14). Later "Wo steht mein Auto?" is enough.

**Have it forgotten:** "Vergiss das" deletes the last item, "Vergiss alles über das Auto"
everything that contains the word. On the dashboard you can switch the memory off or empty it.

---

## What is stored

- Questions and answers on the Mnemo-Terminal, for one year at most. Notes made with "Merk dir" stay
  until you delete them.
- Switching commands such as "Licht an" are not kept.
- Everything stays on this server and is only read by the local model. It does not enter the
  knowledge base or any log.
- Whoever holds the unlocked terminal can ask for it. Set a password, and
  [lock the terminal](../11-extra-projekte/mnemo-terminal.md) if it gets lost.

---

## Check the result

- "Erinnere mich in einer Minute an den Test": the message arrives within about 20 seconds of the
  time.
- "Was habe ich dich heute gefragt?" names your questions of today.

---

## Common problems

- **The phone does not ring:** without the card **Timers and alarms** in the app, before iOS 26 or without the
  permission, only a message arrives, and a silent phone stays silent.
- **The Mnemo-Terminal does not ring:** timers and "Weck mich um 7" (wake me at 7) ring there from firmware
  1.0.57 on (tested in the simulator), also dark and locked, but not switched off. It knows a timer from the chat
  only once it was awake and unlocked afterwards. Other reminders are only among its notices (Fn + M).
- **If the server was off,** the reminder comes at the start, with a note when it was due.
- **"Daran erinnere ich mich nicht" (I do not remember):** only what was asked on the terminal since
  this feature arrived on 28 December 2026 is kept. Conversations from the chat are not part of it.
- **Not in Apple Reminders:** these reminders are only on the server. For shared lists see
  [Shared reminders](erinnerungen.md).

---

## Undo

Delete a reminder as above. Memory: switch it off on the dashboard under **Reminders** and tap
**Delete all conversations**.

---

## Further reading

- [Notifications](mitteilungen.md)
- Decisions: ADR-0218 and ADR-0219 in `docs/DECISIONS.md`
