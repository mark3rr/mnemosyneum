# Voice dialogue with the knowledge base

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/sprachdialog.md)

How to ask a spoken question (as an audio file) with `mnemo voice` and get a spoken answer
back.

---

## Goal

After this article you can hand Mnemosyneum an audio file with a spoken question and get an
audio file with the spoken answer back.

---

## Requirements

Access to the server via SSH or Termius. An audio file (WAV) with a spoken German question –
the server has no microphone or speaker of its own, so you need the recording from another
device (phone, PC) and listen to the answer file there afterwards.

---

## Step by step

1. Transfer your audio file to the server (e.g. with `scp`).
2. Start the voice dialogue:
   ```
   mnemo voice /path/to/your-question.wav
   ```
3. As with every `mnemo` command that starts a job, you immediately get a job ID.
4. As soon as `mnemo status <id>` shows `FINISHED`, read the report:
   ```
   mnemo report <id>
   ```
   It shows the recognized question (speech recognition), the answer in plain text, the
   sources and the path of the answer audio file.
5. Download the answer audio file (`antwort.wav` in the job directory) and listen to it.

---

## Verification

The report shows a correctly recognized question, a matching answer with sources, and the job
directory contains a real, playable `antwort.wav` file.

---

## Common problems

- **The question under "Erkannte Frage (STT)" (recognized question) is wrong or
  nonsensical:** speech recognition isn't perfect, especially with unclear pronunciation or
  background noise. Record the question again, more clearly, if needed.
- **The answer says "I found nothing about this in the knowledge base":** either the question
  was recognized wrongly (see above), or the knowledge base really contains nothing matching –
  just like with [`mnemo ask`](frage-stellen.md).
- **`mnemo voice` reports "Audiodatei nicht gefunden" (audio file not found):** check the path
  to the WAV file – it must exist on the server itself (the file must have been transferred
  first).

---

## Undo

A voice dialogue changes nothing in the knowledge base – nothing to undo. A running job can
be cancelled with `mnemo cancel <id>`.

---

## Further reading

- [Asking the knowledge base](frage-stellen.md)
- [Searching knowledge](wissen-durchsuchen.md)
- [Monitoring status](status-ueberwachen.md)
- [Reading reports](reports-lesen.md)
