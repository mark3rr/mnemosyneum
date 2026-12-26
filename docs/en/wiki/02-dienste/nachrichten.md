# Messages

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/nachrichten.md)

Write from the iPhone and Mac apps to the chat model, the coding model and
your other devices – protected by Face ID or Touch ID.

---

## Goal

After this article you can hold a conversation with a model or a device in the
app, and you know who sees which messages.

---

## Prerequisites

- The Mnemosyneum app on the iPhone or the Mac app is installed and connected
  to the server.
- Face ID (or the passcode) is set up on the iPhone, Touch ID (or the password)
  on the Mac.

---

## Step by step

1. **Open:** iPhone: tab **"Nachrichten"**. Mac: the **"Postfächer"** section in
   the main window.
2. **Unlock:** confirm Face ID or Touch ID. Only then does the app open a session
   with the server. If the iPhone says "Nicht entsperrt" (not unlocked), tap the
   button again.
3. **Choose the recipient:**
   - **Chat model** – answers with the knowledge base and names up to three
     sources.
   - **Coding model** – for code; picks the fast or the large model by itself and
     knows the last eight messages of the conversation.
   - **iPhone, Mac, Watch** – messages to your other devices.
   - **This session (Claude)** – lands in the server session's mailbox and is read
     while a session is open.
4. **Write and send.** Model replies appear in the same conversation after a few
   seconds.
5. **Lock:** with the lock symbol, when closing, or when the app goes to the
   background. After **30 minutes** without activity the session ends by itself.

---

## Good to know

- **Notifications:** new messages to your iPhone, watch or Mac show up as "New
  message – from …". The text is not in the notification; it stays behind Face ID /
  Touch ID. A tap opens the messages, on the Mac straight with the Touch ID prompt.
  The watch shows the iPhone's notifications.
- **Mac window in the Dock:** while the window is open or minimised, the app is in
  the Dock too; after closing it only in the menu bar.

- **Fixed sender:** every session belongs to exactly one device. The iPhone can
  only send as "iPhone", the Mac only as "Mac". Nobody can pose as "Claude".
- **No actions from messages:** a message never starts anything by itself.
  Changes to files or lists always need your "yes".
- **Storage:** messages stay on your server only (`config/mnemo/nachrichten/`),
  not in git and not in off-site backups.

---

## More

- [Shared reminders](erinnerungen.md)
- [Tools in the chat](chat-werkzeuge.md)
- Technical: `docs/architecture/NACHRICHTEN.md`, ADR-0173
