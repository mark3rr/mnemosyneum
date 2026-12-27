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

**Create a new voice**

1. Open the **Own voice** page in the dashboard (`/stimme.html`).
2. Under "Voice" choose **New voice …** and give it a name.
3. Tap **Start recording** and read the sentence shown in a calm voice. If you do
   not like it, tap **Another sentence**. The sentences are German because the
   answers are; a reference in another language adds an accent.
4. Tap **Stop recording**, then **Save recording**.
5. In the list tap **Choose** — from then on this voice speaks **everywhere**.

**Refine a voice**

1. Under "Voice" choose the name with **(refine)**.
2. Read a new sentence and save. The server checks length, loudness, background
   noise, distortion and whether the text matches.
3. If the recording is rated clearly better, it is marked **suggested**. **Nothing
   switches by itself.**
4. Your ear decides: under **Recordings** tap **Use** and you hear a sample right
   away. If you do not like it, choose the previous one again the same way.

---

## One voice for everything

The chosen voice speaks German everywhere: terminal, dashboard, Mac, chat window, `mnemo voice`,
alarms and in Home Assistant including its app and the Voice PE. Answers in another installed
language keep that language's voice. Alexa keeps speaking with its own.

If Home Assistant does not answer while you choose, the page says so. Then choose the voice again
later.

---

## Changing the speaking speed

On the same page, under **Speaking speed**, choose normal, a little faster, faster or very
fast. It applies to all voices from the next answer on, the pitch stays the same. In Home Assistant and on the Voice PE
the speed has no effect, the voice speaks at its normal rate there. After
choosing you hear a sample right away.

---

## What "refine" means

OmniVoice does not learn from many sentences, it imitates **one** short recording
(best 3 to 10 seconds). Joining many sentences would make the voice worse. More
recordings still help: each one raises the chance of a particularly good reference.
Whether the voice **resembles** you is not measured, only you can hear that.

Every answer is also brought to the same loudness, whichever voice speaks.

All recordings are kept (up to 30 per voice).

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
- **"Text and recording do not match":** read exactly the sentence shown.
- **"Too quiet":** move closer to the microphone. The server evens out the loudness, but
  a quiet recording lacks fine detail.
- **"Background noise" or "distorted":** a quieter room or more distance to the
  microphone, then record again.
- **Right after a change the sample takes longer:** the voice engine reloads,
  usually about ten seconds.

---

## Undo

On the page, **“Choose”** a different voice (or **delete** your own) — the answer
voice then falls back to the default Assist voice. Recordings stay only on your
server (not in Git/the package, not on the web).

---

## Further reading

- [Ollama](ollama.md) — the language model behind the answers
- [Home Assistant](home-assistant.md) — the voice control
