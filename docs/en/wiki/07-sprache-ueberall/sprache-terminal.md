# Voice in the terminal

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-terminal.md)

The voice path via the terminal – briefly summarized and placed next to the other voice paths.

---

## Goal

After this article you know that there's also a voice path directly via the terminal, and where
the detailed guide is.

---

## Requirements

Access to the server via SSH or Termius.

---

## Step by step

The terminal voice path (`mnemo voice <audio-file.wav>`) is described in detail in its own
article – instead of duplicating it, this article points there:

→ **[Voice dialogue with the knowledge base](../06-mnemo/sprachdialog.md)**

Short version: transfer an audio file with a spoken question to the server, run
`mnemo voice <file.wav>`, read the report with `mnemo report <id>` (text of the answer plus
the path to the answer audio file).

---

## The same path as everywhere else

The terminal voice path uses exactly the same technology as every other voice path in this
chapter – the same speech recognition (`faster-whisper`), the same speech output (Piper), the
same knowledge base and the same answer mechanism as [Open WebUI](sprache-open-webui.md),
[Home Assistant](sprache-home-assistant.md) and the [Apple Watch](sprache-apple-watch.md).
There's no special treatment for the terminal – just another way to get audio files in and
out.

---

## Verification, common problems, undo

See [Voice dialogue with the knowledge base](../06-mnemo/sprachdialog.md).

---

## Further reading

- [Voice dialogue with the knowledge base](../06-mnemo/sprachdialog.md) – the full guide
- [Voice in Open WebUI](sprache-open-webui.md)
- [Voice via Home Assistant](sprache-home-assistant.md)
