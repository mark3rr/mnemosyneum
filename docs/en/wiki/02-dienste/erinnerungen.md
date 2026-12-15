# Shared reminders

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/erinnerungen.md)

Ask about reminder lists from the iPhone – including lists shared with others,
such as a shopping list – in the chat and let the model add to them. Nothing is
written without your "yes".

---

## Goal

After this article you ask in the chat what is on a list, let the model add
something and confirm the change on the iPhone.

---

## Prerequisites

- The Mnemosyneum app on the iPhone is installed and connected.
- Shared lists do not reach Home Assistant (CalDAV does not deliver them), so the
  iPhone does the syncing.

---

## Step by step

1. **Choose lists:** in the app, tab **"Nachrichten"** → unlock with Face ID →
   section **"Erinnerungen"**. The first time, allow access to Reminders and pick
   the lists you want.
2. **Sync:** from then on the app sends the chosen lists to the server by itself –
   when it opens, when a list changes, and regularly in the background. **"Jetzt
   abgleichen"** does it at once.
3. **Ask in the chat:** in Open WebUI, for example: "What is on my list Einkaufen?"
4. **Let it add:** "Put milk on the list Einkaufen." The model only creates a
   **proposal**; you get a push notification.
5. **Confirm:** in the app (unlocked), section "Erinnerungen", accept the proposal
   with **"Ja"** or discard it with **"Nein"**. Only after "Ja" is the item on the
   list – for everybody it is shared with, too.

---

## Good to know

- **Only your choice:** the app reads only the lists you picked.
- **Upload without unlocking, writing only with yes:** the upload runs in the
  background without Face ID. Viewing and confirming proposals needs the unlocked
  app.
- **Shared lists contain other people's items.** They are then on your server too
  (`config/mnemo/erinnerungen/`, not in git).
- **How often it syncs in the background** is up to iOS – usually several times a
  day. Opening the app always brings it up to date.

---

## Via the Mac (autonomous, no Yes/No)

For individual lists the **Mac** can do the sync instead of the iPhone bridge
(the Mac agent runs all the time anyway). The agent
may then add and check off items in those lists **on its own** – without you
tapping "Yes" each time – and iCloud brings them to iPhone and iPad.

- **Turn on:** on the page **`/mac`** under "Erinnerungen", flip the switch and
  enter the list(s) (default "KI-Aufgaben"). Grant the Mac app "Reminders: Full
  Access" once.
- **Per list:** a list chosen this way runs **only** via the Mac; all others keep
  using the iPhone bridge with Yes/No – nothing is written twice.
- **Isolation:** the Mac only touches the named list(s); your private lists stay
  untouched. Everything is **off** by default.

---

## More

- [Messages](nachrichten.md)
- [Tools in the chat](chat-werkzeuge.md)
- Technical: ADR-0173, ADR-0178
