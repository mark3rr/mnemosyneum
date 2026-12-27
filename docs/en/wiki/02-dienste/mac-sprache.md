# Ask the Mac by voice

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/mac-sprache.md)

The Mac app can listen for a **wake word**: say it, ask your question, and the
answer comes from the knowledge base — shown and spoken aloud in the
Voice Assist voice (the one chosen on the server, the same as the voice assistant; a local
voice if the server is unreachable). From app version 1.2 on, the Mac reads long answers piece by
piece: the first sentence starts soon, the rest loads meanwhile.
Everything runs **locally**: the wake word and the question are recognized on the
Mac itself, and nothing but the question goes to your own server. It is **off**
by default.

> **Status 2026-12-21:** the app builds with this feature; it has **not yet been
> tested** with a real voice (permission prompts, wake word, answer).

## Turn it on

1. In the menu bar (the Mnemosyneum icon) switch on **"Sprachaktivierung"**
   (voice activation).
2. The first time, macOS asks for **microphone** and **speech recognition** —
   allow both.
3. The status line shows it is listening for "Nemo". Say the wake word,
   then your question. After a short pause the question goes to the knowledge base.

The answer uses the same route as the window's chat (the "Sprachmodell" mailbox);
the first time you unlock the mailbox with Touch ID.

## Notes

- **Local:** recognition runs on-device (no cloud). If the Mac cannot do it, the
  app reports an error instead of falling back to any external server.
- **Only when you're there:** the microphone listens only while the screen is
  **unlocked, the login session is active and the display is awake**. Locking the
  Mac or the screen turning off pauses it automatically (status "paused"); it
  resumes on unlock.
- **Off means off:** nothing listens without the toggle; the state persists
  across restarts.
- The wake word is "Nemo" (easy to recognize; variants like "Hey Nemo"
  also count). Say it short and clearly.

Design and rationale: ADR-0192.
