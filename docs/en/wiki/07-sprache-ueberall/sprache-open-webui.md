# Voice in Open WebUI

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-open-webui.md)

How to talk to Mnemosyneum in Open WebUI by voice instead of typing – ask by microphone, listen
to the answer.

---

## Goal

After this article you can ask a question in Open WebUI by microphone and have the answer read
aloud instead of typing and reading.

---

## Requirements

- Open WebUI runs and is reachable via **HTTPS** (`https://` in the address, not `http://`) –
  browsers only allow microphone access over a secured connection. See
  [Voice on the iPhone](sprache-iphone.md) for the one-time setup step (trusting the
  certificate) if you haven't done it yet.
- A microphone (built into a laptop/phone, or connected).

---

## Step by step

1. Open Open WebUI via **https://** (see requirements).
2. Click the microphone icon next to the text field in the chat window.
3. Allow the browser microphone access on first use (browser pop-up).
4. Speak your question. Open WebUI recognizes it automatically (local speech recognition,
   `faster-whisper` – the same technology [`mnemo voice`](../06-mnemo/sprachdialog.md) uses).
   Speech recognition is fixed to German here (`WHISPER_LANGUAGE=de`) instead of guessing the
   language per recording – otherwise short, unclear voice commands were occasionally
   misrecognized as English.
5. The recognized question is matched against the Mnemosyneum knowledge base automatically
   (see [Open WebUI](../02-dienste/open-webui.md)) and answered.
6. Click the speaker icon next to the answer to have it read aloud (local speech output via
   Piper – the same voice `mnemo voice` uses).

### Having a text spoken or read aloud

As on the [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal-bedienung.md): the text comes **word for word** in the
chosen voice, in other languages, too, and is played **by itself**.

| You write or say | It speaks |
|---|---|
| "Sag: Dobro jutro, kako si?" or "Sprich: Das Essen ist fertig" | exactly this text |
| "Lies das noch mal vor" (read that again) | the last answer |
| "Lies mir die Einkaufsliste vor", "Lies mir das Rezept … vor", "Lies mir den Artikel über … vor" | the shopping list, a recipe or an article, only with the owner's account |

"Sag mir, wie …" (tell me how …) stays an ordinary question and silent. To stop: tap the speaker icon.

---

## Verification

Your spoken question appears correctly as text in the chat, you get an answer with sources,
and you can have it read aloud by clicking the speaker icon.

---

## Common problems

- **"Sag: …" is answered instead of spoken:** the Mnemosyneum filter is off; then the chat does not know your knowledge
  base either. Run `scripts/openwebui_seed_config.py` on the server. A [notification](../02-dienste/mitteilungen.md)
  ("Wartung", maintenance) tells you about it as well.
- **The microphone icon doesn't react, no permission pop-up appears, or you see "Permission
  denied when accessing media devices":** you're probably connected via `http://` instead of
  `https://` – browsers then silently refuse microphone access, and Open WebUI shows **exactly
  the same** error as for a real permission denial by the user. Check the address bar:
  `https://`, padlock, no port number (in particular no `:3000`) at the end. On the iPhone
  there are two more real permission sources leading to the same message – see the
  [decision aid in "Voice on the iPhone"](sprache-iphone.md#decision-aid-what-is-really-causing-it).
  This exact wording ("media devices", not "microphone") comes from the **call function**
  (phone/headphone icon, hands-free voice dialogue) – the normal microphone icon in the text
  field shows a more precise message with error detail on a real permission denial.
- **The recognized question is wrong:** speech recognition isn't perfect, especially with
  unclear pronunciation or background noise – just try again.
- **No speaker icon next to the answer:** speech output is set up on the server side; contact
  the administrator if it's permanently missing.

---

## Undo

You can revoke the microphone permission in the browser settings (site settings for this
address). That changes nothing in the knowledge base.

---

## Further reading

- [Open WebUI](../02-dienste/open-webui.md)
- [Voice on the iPhone](sprache-iphone.md)
- [Voice dialogue (terminal)](../06-mnemo/sprachdialog.md)
- [Asking the knowledge base](../06-mnemo/frage-stellen.md)
