# Privacy in one place

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/datenschutz.md)

On one page you decide who may see your private knowledge, what leaves your house and what is kept.

---

## Goal

After this article you know every privacy switch and what it does.

---

## Requirements

- the administrator key for the dashboard

---

## Step by step

1. On the dashboard open **More → Privacy** (or the tile, address `/datenschutz.html`).
2. The top says in words what your switches add up to right now.
3. Change what does not suit you. Everything applies and is saved at once.

**Password for the dashboard:** without a password anybody in your network can open the pages. To protect them:

1. Enter a password of at least 8 characters twice under **Password for the dashboard**.
2. Tap **Set password**. This browser stays signed in, every other one asks for it from now on. Only with a password does the
   [command line](kommandozeile.md) open, too.
3. Sign in once on your other devices. **Stay signed in on this device** lasts 90 days after the last use. Without the
   tick the page locks itself after 15 minutes without a touch.

Sign out under **More → Sign out**. End foreign or forgotten browsers under **Signed-in browsers**. After wrong
attempts the waiting time grows. The iPhone app, the watch, the Mnemo-Terminal and voice devices have their own keys.
Only the dashboard window of the Mac app asks for the password once, like a browser. The iPhone app signs itself in,
see below.
Fritzing and the small tools of the dashboard are protected as well. Services such as Immich or Home Assistant have
their own login. The load figures and the names of the tiles stay open, because the terminal and the apps read them
without a key.

**iPhone app with Face ID** (version of 2 January 2027 or newer): the app opens only after Face ID, or the device code instead, and locks as soon as you
leave it. If the administrator key is entered under **More → Connections**, it signs in to the dashboard with it. Otherwise it asks for the
dashboard password **once** and keeps it behind Face ID in the key chain of this iPhone. If you change the password, it asks again.
Messages, the knowledge map and arrival alerts always need the administrator key. You can switch the lock off under **More → Connections →
Face ID beim Öffnen** (Face ID when opening).

**Who may see private knowledge?** Private is knowledge marked "privat" (see
[Knowledge objects](../03-wissenssystem/wissensobjekte.md)). **Every device can do everything**: house, weather,
timers and general knowledge. Here you only choose who may also answer from private knowledge, device by device. Voice
devices and phones from Home Assistant appear by themselves; new ones first count as **Other devices in Home
Assistant**. For Alexa, Telegram and the tools for other AI programs the page warns, because the answers pass through
foreign servers. A voice device answers anybody in the room, so the page asks first. With the switch off, voice devices still answer weather, general knowledge and house commands,
just nothing private. In the chat only the owner's account sees private knowledge.
**Mnemo-Voice away from home** is the self-built [voice device](../07-sprache-ueberall/voice-waveshare.md) when it asks over
the relay, without Home Assistant. It then uses the access of the Mnemo-Terminal, but has a switch of its own and never
reads the terminal's memory. The line appears as soon as the relay is set up.

**What may leave the house?**

- **Web search for unknown questions:** if your own knowledge has nothing, the question goes to search engines, never
  your knowledge. Health, money and similar topics are always excluded. Add words of your own, for example names,
  under **Words that are never searched for**.
- **External AI model:** only if you have [set one up](../02-dienste/externes-llm.md). It never gets anything private.

**What is kept?** The [memory of the Mnemo-Terminal](../02-dienste/erinnern-gedaechtnis.md): on or off, deleted after 30
days, 90 days or a year, or emptied at once. Also how many messages and job histories stay.

**Devices with a key:** lock a single device or service here, for example after a loss.

---

## Check the result

- The text at the top changes with your switches.
- If you take private knowledge away from the Mnemo-Terminal, it stops answering from it with the next question.

---

## Common problems

- **Forgot the password:** tap **Forgot the password?** on the sign-in page and set a new one with the administrator key.
  It is on the server in `config/mnemo/job-api-clients.json`.
- **The dashboard cannot be reached at all:** if the Job API does not answer, it stays locked. Check
  `systemctl status mnemo-job-api`.
- **A switch is grey:** the service is not set up.
- **The Telegram bot carries out no commands:** by default it only answers questions, because several people may be
  approved. **Telegram: commands and lists too** allows more.
- **Something is missing here:** [notifications](../02-dienste/mitteilungen.md), [iCloud](icloud-sync.md) and
  [backups](backups.md) have pages of their own. The weather forecast comes from Open-Meteo, which only gets the place.

---

## Undo

Flip the switch back. Deleted conversations do not return.

---

## Further reading

- [Lock the Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)
- Decisions: ADR-0221 and ADR-0106 in `docs/DECISIONS.md`
