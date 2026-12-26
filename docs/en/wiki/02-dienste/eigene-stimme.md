# Own voice

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/eigene-stimme.md)

Mnemosyneum can create your own voice from a short recording and then answer in
that voice — with one fixed timbre.

---

## Goal

After this article you have created your own voice from a recording and picked it
as the answer voice.

---

## Requirements

- The **OmniVoice** output runs (building block / compose profile `omnivoice`).
- Administrator key for the dashboard, a microphone or a clean audio file.

---

## Step by step

1. Open the **Own voice** page in the dashboard (`/stimme.html`).
2. Write the **sentence** you will read into the text box (OmniVoice needs the
   spoken text to clone the voice).
3. **Record 5–20 seconds** (quiet room) — or upload a recording in which exactly
   that sentence is spoken.
4. Give the voice a **name** and click **Create voice**. The voice engine
   reloads briefly.
5. In the list, **“Choose”** — from then on Mnemosyneum (terminal, voice, Mac)
   answers in that voice.

---

## Verification

The new voice appears in the list as “cloned” and as the “answer voice”; a
spoken answer then sounds steadily in that voice.

---

## Common mistakes

- **Slightly different voice per sentence:** that is the built-in *described*
  voice, re-synthesised each time. A **cloned** voice (from a recording) fixes it
  — that is what this page is for.
- **Recording in the browser fails:** missing microphone permission or no HTTPS —
  then upload an audio file.
- **Sounds unclean:** use a shorter, quiet recording without background noise;
  the entered text must match what is spoken.

---

## Undo

On the page, **“Choose”** a different voice (or **delete** your own) — the answer
voice then falls back to the default Assist voice. Recordings stay only on your
server (not in Git/the package, not on the web).

---

## Further reading

- [Ollama](ollama.md) — the language model behind the answers
- [Home Assistant](home-assistant.md) — the voice control
