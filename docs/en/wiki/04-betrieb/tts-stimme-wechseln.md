# Changing the speech output voice

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/tts-stimme-wechseln.md)

How the German voice Mnemosyneum uses to read answers aloud is set up, changed and reset
if needed.

---

> **In short:** choose the answer voice on the page
> [Own voice](../02-dienste/eigene-stimme.md). It then applies everywhere, also in Open WebUI and
> Home Assistant, and takes precedence over the choice there. This article describes the
> technology; its part about choosing applies only while no voice is chosen there.

---

## Goal

After this article you know which speech output technology Mnemosyneum uses, which voices
are installed, how to change the active voice directly in Open WebUI, how to install a new
voice and how to switch back to a previous one.

---

## Requirements

Access to Open WebUI as administrator. For installing a new voice, additionally access to
the server.

---

## Background: which technology is behind it?

Mnemosyneum reads answers aloud with **Piper** – a local, open-source text-to-speech
engine that runs entirely on your own server, without an internet connection or cloud
service. The same Piper voice selection applies in two places:

- in the [voice dialogue in the terminal](../06-mnemo/sprachdialog.md) (`mnemo voice`) –
  always uses the default voice (see below),
- when reading an answer aloud in [Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)
  (speaker icon next to an answer) – here you choose the voice yourself.

Open WebUI itself doesn't speak Piper. In between runs a small, always-active bridge
("TTS bridge", `mnemo-tts-bridge.service`) that takes Open WebUI's request and passes it to
Piper – invisible to you as a user; you hear the voice you selected in Open WebUI.

**The active voice isn't a hard-coded file name:** the TTS bridge detects every installed
voice automatically and Open WebUI shows them in a real drop-down. Changing the voice is a
click in Open WebUI's settings – no file or code change, no service restart.

---

## Which voices are installed?

Installed voices live as file pairs (`.onnx` + `.onnx.json`) under
`services/voice/piper-voices/` on the server. The default voice is
**`de_DE-thorsten-medium`** (Thorsten, male, medium quality, 22050 Hz) – used everywhere
(Open WebUI, `mnemo voice`, Home Assistant Assist). More voices can be installed at any
time (see below).

**Second speech engine OmniVoice** (optional, ADR-0115, ADR-0139): voices created
from a description ("female, young") or cloned from a short recording, more natural
than Piper. One folder per voice under
`services/smarthome/sprache/omnivoice/stimmen/de_DE/`. In Open WebUI they appear as
`omnivoice-<name>`, in Home Assistant as the "omnivoice" speech output (language
"de-DE"). Setup see [Voice via Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

- **With an NVIDIA graphics card** OmniVoice runs on the GPU: about 1.5 s per
  sentence (measured), good enough as the answer voice.
- **Without a graphics card** it needs ~18 s per sentence, then better only for
  announcements without time pressure.

**Central answer voice:** `"stimme"` in `config/mnemo/ki-modelle.json`, e.g.
`"omnivoice-lena"` or `"de_DE-thorsten-medium"` (template default). It applies to
`mnemo voice` and as the default for Open WebUI (`scripts/openwebui_seed_config.py
--force`) and Home Assistant (`scripts/sprache-einrichten.py`). If OmniVoice is not
reachable, Thorsten speaks automatically.

Which installed voice is **active** you see in Open WebUI itself (see next section).

---

## Step by step: changing the active voice

1. Open Open WebUI → **Admin Panel** → **Settings** → **Audio** → section **Text-to-Speech
   (TTS)**.
2. The **Voice** field opens a drop-down with all currently installed Piper voices – no
   free-text field.
3. Choose the voice you want, **Save**.
4. Done. The next answer you have read aloud (speaker icon) uses the new voice
   immediately – **no service restart, no file or code change** needed.

Open WebUI stores the selection permanently (in `services/ki/openwebui/data/webui.db`,
table `config`, key `audio.tts.voice`) – it survives restarts of Open WebUI or the server.

**For `mnemo voice` in the terminal** the drop-down doesn't apply – the terminal voice
dialogue always uses `DEFAULT_VOICE_ID` in `scripts/rag/voice.py`. It comes from
`"stimme"` in `config/mnemo/ki-modelle.json`, without that entry it is
`de_DE-thorsten-medium`. Changing the file is enough, no code edit needed.

---

## Step by step: installing a new voice

1. On the [Piper voice overview](https://github.com/rhasspy/piper/blob/master/VOICES.md)
   find the voice name and an actually existing quality level (format:
   `<language>_<country>-<voice>-<quality>`, e.g. `de_DE-thorsten-medium`). **Not every
   speaker/quality combination exists** – check against the actual list (e.g.
   `voices.json` in the `rhasspy/piper-voices` repository on Hugging Face) before
   downloading.
2. Download the two files (`<name>.onnx` and `<name>.onnx.json`) to
   `services/voice/piper-voices/` on the server, usually with:
   ```
   python3 -m piper.download_voices <name> --data-dir services/voice/piper-voices
   ```
   If downloading directly on the server isn't possible, the two files can be fetched via a
   running container with internet access (e.g. `openwebui`) and copied with `docker cp`
   into `services/voice/piper-voices/`.
3. Done – **no restart needed.** The new voice appears automatically in the drop-down as
   soon as you reload Open WebUI's admin settings page (the TTS bridge rescans the folder on
   every request).
4. Continue with "Changing the active voice" above to actually select it.

**Note:** voice files aren't added to the project repository (like AI models) – they live
only locally on the server. After setting up a server again, the voices you need must be
downloaded again (see [Restore](wiederherstellung.md)).

---

## Verification

- `systemctl status mnemo-tts-bridge.service` shows `active (running)`.
- In Open WebUI: Admin Panel → Settings → Audio → the voice drop-down lists all installed
  voices.
- Play any answer (speaker icon) – the selected voice is audible.
- In the terminal: run `mnemo voice` (see [Voice dialogue](../06-mnemo/sprachdialog.md)) –
  the default voice is audible (independent of the Open WebUI drop-down).
- If unsure whether the chosen voice really runs: `journalctl -u mnemo-tts-bridge.service
  -n 20` shows the last requests processed.

---

## Common problems

- **The voice from the drop-down isn't applied:** did you actually click **Save** after
  choosing? The selection is only written to `webui.db` on saving.
- **A newly installed voice doesn't appear in the drop-down:** reload the admin settings
  page once (F5). If it's still missing: check that both files (`.onnx` and `.onnx.json`,
  same file name) are in `services/voice/piper-voices/` and not empty.
- **No voice audible, the TTS bridge reports an error:** a requested voice ID matches no
  installed file any more (e.g. a deleted voice still selected in `webui.db`) – the bridge
  then falls back to the default voice automatically; it stays completely silent only if
  *no* voice is installed at all.
- **Crackling on the iPhone, only in Open WebUI's voice mode:** confirmed on
  2026-12-02. While the web page keeps the microphone open, iOS switches playback to
  telephony mode with echo cancellation, which crackles. The same answer via the
  speaker icon ("read aloud") and the audio files themselves are clean. Not fixable
  from the server; for spoken conversations use Assist in the Home Assistant app
  (native, same voice, same knowledge).

---

## Undo

1. In Open WebUI → Admin Panel → Settings → Audio → Voice: choose the previous voice from
   the drop-down, Save. No restart, no file change.
2. For the **default voice** (used by `mnemo voice` and every call without an explicit
   voice): set `"stimme"` in `config/mnemo/ki-modelle.json` to the voice ID you want
   (e.g. `"de_DE-thorsten-medium"` again), then
   `systemctl restart mnemo-tts-bridge.service`. For Home Assistant also run
   `scripts/sprache-einrichten.py --token-datei <file>`.

The old voice file doesn't need to be downloaded again unless it was deleted manually –
voice files aren't removed automatically when switching.

---

## Further reading

- [Voice in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)
- [Voice dialogue (terminal)](../06-mnemo/sprachdialog.md)
- [Open WebUI](../02-dienste/open-webui.md)
