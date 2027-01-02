# Notifications

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/mitteilungen.md)

One page where you decide for every service whether it reports to you, on which way and on
which device.

---

## Goal

After this article only what you want to hear reports to you, and only where you want it.

---

## Requirements

- the administrator key for the dashboard
- for phone and tablet: the [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md) on the home
  screen, signed in for notifications once

---

## Step by step

1. On the dashboard open **More → Notifications** (or the tile, address
   `/mitteilungen.html`).
2. The switch on the right turns a service on or off. Below its name you see where it reports.
3. Tap the service and choose the ways. If a field is lit, the message arrives there.
4. **Test** sends a sample and tells you what worked.

Everything is saved at once. Under **Alarms** every alarm can be set on its own.

**The ways**

| Way | What arrives |
|---|---|
| Phone, tablet | the whole message, selectable per device |
| Native app | a notice from the Mnemosyneum app on iPhone, watch and Mac, for messages and proposals only |
| Mnemo-Terminal | only the name of the service, for twelve hours; away from home internet is enough |
| Spoken | on a speaker or voice satellite from Home Assistant |
| iPhone loud | sounds although the phone is silent, but never says what it is about |
| Telegram | through your [Telegram bot](telegram.md) |
| iMessage | to yourself, through the Mac |

Spoken, iPhone loud, Telegram and iMessage can be chosen once they are set under **Set up ways**. For
Telegram you pick the chat yourself, even if the bot knows several. Saving an empty iMessage
field removes the target. The number must also be on the allow-list of the Mac app.

**iPhone loud:** this needs the Home Assistant app on the iPhone. Allow critical alerts there once:
**Settings → Companion app → Notifications**. By default this way is only used for **Timers and alarms**, where it
sounds three times. It travels through servers of Home Assistant, Google and Apple, so it only says "Die Zeit ist
um" (time is up) or the name of the service.

**Quiet hours:** while they are on, messages wait and arrive afterwards. With **Also at night**
a service still comes through. For the alarms this is preset.

**Maintenance** (Wartung) reports what would otherwise fail silently: the Claude sign-in runs out in three days or has run
out, or the chat has lost your knowledge base. The message names the command that fixes it. You can enter it on the
[command line](../04-betrieb/kommandozeile.md).

**Morning briefing and workflows** have recipients of their own. You set them on their own
pages, and the quiet hours do not apply to them.

---

## Check the result

- **Test** says "sent" and the message arrives.
- **Recent messages** lists the last ten with time and way, without their content.

---

## Common problems

- **A way is missing:** it is not set up yet, see above.
- **A way does not work right now:** if no chosen way reaches you, the message comes as a push.
  If no device is signed in at all, only the page itself remains.
- **Spoken or on Telegram it only says "There is something new":** that is intended. Private
  content (messages, proposals, focus briefing, weekly report) only comes in full in the encrypted push.
- **iMessage does not arrive:** here "sent" only means that the job is waiting for the Mac.
  The Mac must be on and the Mnemosyneum app running.

---

## Undo

Flip the switch back. To start over, delete `config/mnemo/mitteilungen.json`; the defaults
apply again. The ways of single alarms stay, they are stored with the alarm.

---

## Further reading

- [Alarms](../04-betrieb/alarme.md)
- [Using the Mnemo-Terminal](../11-extra-projekte/mnemo-terminal-bedienung.md)
- Decision: ADR-0216 in `docs/DECISIONS.md`
