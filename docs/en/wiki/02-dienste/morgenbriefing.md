# Morning briefing

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/morgenbriefing.md)

**In short:** Each person gets *one* short message in the morning with what they
want to know — at the chosen time, over the chosen channel. Everything is
configured from the dashboard tile **"Morning briefing"**.

## Set up

1. Dashboard → open the **"Morning briefing"** tile.
2. Enter the **administrator key** (Job API) at the top → **Laden** (load).
3. **+ Person**, then per person choose:
   - **Time** and **Active**.
   - **Channels:** push (all devices) and/or Telegram (with a `chat_id`).
   - **Content:** reminder lists and/or calendar appointments.
4. **Save**. **Test** sends one person a briefing right away.
5. The installer enables the timer once a config exists (or:
   `sudo systemctl enable --now mnemo-morgenbriefing.timer`).

## Good to know

- **Reminder lists** arrive through the Mac agent, see [Reminders](erinnerungen.md). If you choose a list here, the Mac transfers it from the moment
  you save. If the briefing says "noch nicht vom Mac übertragen" (not transferred by the Mac yet), the Mac has not been on since.
  Due dates are not sent.
- **Appointments** name the day: "Heute 20:30" (today), "Morgen 05:00" (tomorrow).
- **Bundled, once a day:** each person gets the briefing once a day at their set
  time. Missed it (server was off)? It is delivered on the next boot.
- **Several people:** as many as you like, each with their own time, channels and
  content.
- **Telegram** needs the bot (wiki "Telegram") and the person's `chat_id`.
  **Push** uses the existing Web Push (iPhone/Watch).
  - **Reading the full text:** as soon as you see the web app after a briefing, it shows a
    card "… – Tap to read" at the top; a tap opens the whole text (page `nachricht.html`,
    the text stays on the device). This deliberately does not depend on tapping the iOS
    notification -- iOS often does not pass that tap to the web app. The card appears
    once per briefing and for at most 12 hours.
  - **After a web-app update** (new `sw.js`) **close Safari completely** (swipe it away in
    the app switcher), not just the web app: the home-screen web app and Safari share the
    background service, which only reloads after that.
  - **If something does not work:** `push-diagnose.html` shows what the device recorded for
    the last notifications (received, stored, card shown and why) -- no content, on the
    device only.
- **iMessage** goes through the Mac: the server queues a job for the Mac app, which
  sends the briefing via Messages (target: phone number or Apple ID e-mail).
  **The Mac only sends to recipients allowed in the Mac app** (Settings → iMessage,
  one per line); it refuses other jobs, and an empty list sends nothing. Recipients can also be
  taken **from Contacts** there (search a name, "Freigeben"), and "Meine Nummer" shows your
  own card -- contacts are only read on the Mac and **never sent to the server**. On the first
  send macOS asks whether Mnemosyneum may control Messages -- you confirm that
  yourself. If the Mac is off, the job waits.
  **Status 2026-12-22:** Mac app built, the allow-list check tested; a real send is
  **not yet tested**.
- **WhatsApp** is planned but **not yet available** (needs a device bridge); the
  system then reports "not yet available".
- **Private stays private:** it only goes to the channels/people you configure.

Design and rationale: ADR-0197. Related: focus briefing (ADR-0194).
