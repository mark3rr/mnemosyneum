# Language packs – more languages

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprachpakete.md)

Besides German, Mnemosyneum understands, writes and speaks other languages.
You choose which ones and install them when needed (ADR-0157).

---

## Goal

After this article you can install a language, use it in Home Assistant and
in the chat, and remove it again.

---

## Prerequisites

- A Job API key with administrator rights.
- For Home Assistant: a long-lived token in
  `config/mnemo/zugaenge/ha-sprachen.secret` (otherwise the camera tile's
  token `ha-kameras.secret` is used).

---

## Step-by-step guide

1. Open the **tile "Sprachen"** (languages, address `/sprachen`).
2. Under **Sprache hinzufügen** (add a language) search (e.g. "French",
   "Türkçe", "es"), choose a voice if there are several and tap
   **Installieren** (install). The voice (60-120 MB) is downloaded and checked
   against its checksum.
3. **Hörprobe** (listen) plays a sample sentence.
4. Use it:
   - **Home Assistant:** there is now the Assist pipeline "Mnemosyneum
     (Français)". Choose it for the voice assistant in the HA app or assign it
     to a satellite. Knowledge questions, house commands and fixed answers then
     come in that language.
   - **iPhone and Watch app:** Settings → "Sprache der Antworten" (answer
     language, default: device language). "Fragen" (ask) then answers in it.
   - **Chat (Open WebUI):** simply ask in that language. Mnemosyneum answers in
     the language of the question, and read-aloud automatically uses that
     language's voice.
5. **Entfernen** (remove) deletes voice and pipeline. German is the base
   language and stays.

---

## Verification

In HA under *Settings → Voice assistants* the new pipeline is listed. In the
chat, read-aloud speaks a French answer with the French voice.

---

## Common errors

- **"Home-Assistant-Pipeline nicht angelegt" (pipeline not created):** token
  missing or expired. Create the token file and install the language again.
- **Read-aloud uses the German voice:** the sentence is too short to detect
  the language, or the language is not installed.
- **Answer comes in German:** ask in the desired language in the chat. In HA,
  choose that language's pipeline.

---

## Undo

**Entfernen** on the page, or
`python3 scripts/sprachen/sprachpakete.py entfernen <code>`.

---

## Service reference

### Purpose

Multiple languages without the cloud: understanding (Whisper medium, ~100
languages), writing (chat model qwen3) and speaking (Piper voices, about 60
languages) all run locally.

### Architecture

- `scripts/sprachen/sprachpakete.py`: catalogue (Piper `voices.json`, refreshed
  weekly), install and remove, Assist pipelines through HA's websocket API, and
  the language detection for read-aloud.
- Page `/sprachen` of the Job API (`scripts/jobs/static/sprachen_ui.html`).
- The HA agent "Mnemosyneum" accepts all languages and passes the pipeline's
  language on to the Ask API, which then asks for the answer in that language.
- TTS bridge (`scripts/rag/tts_server.py`): it detects the language of an
  answer and uses the voice of the installed language. German keeps the central
  voice.

### Fact sheet

| | |
|---|---|
| Voices | `services/voice/piper-voices/` (not in Git; after a reinstall `sprachpakete.py nachladen`, which the installer runs) |
| State | `config/mnemo/sprachen.json` |
| HA | one pipeline per language, named "Mnemosyneum (<language>)" |
| Page | `/sprachen` (administrators only) |

### Known limitations

- The interfaces of the Mnemosyneum pages exist in German and English.
- The language detection for read-aloud is simple (scripts and frequent
  words); very short sentences keep the chosen voice.
- Answer quality depends on the language; common languages work well.

---
