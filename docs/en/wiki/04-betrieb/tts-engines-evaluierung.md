# TTS engines compared: Piper vs. Chatterbox Multilingual (evaluation)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/tts-engines-evaluierung.md)

A test report, not a production switch: Piper remains the speech output actually used. This
article documents an isolated test of Chatterbox Multilingual as a possible alternative.

---

## Goal

After this article you know what Chatterbox Multilingual is, why it was tested, where the
test results are, and why it is (for now) **not** used instead of Piper.

---

## What was tested, and why?

Piper is the speech output Mnemosyneum actually uses (see
[Changing the speech output voice](tts-stimme-wechseln.md)). To assess whether another,
modern text-to-speech engine with voice cloning and more languages would be worth a
switch, Chatterbox Multilingual (Resemble AI, 23 languages, voice cloning) was tried in a
completely separate test setup – with its own server and network, without touching the
production configuration.

## Result in brief

| Criterion | Piper (production) | Chatterbox Multilingual (test) |
|---|---|---|
| Response time per sentence (average) | 1.24 seconds | 36.17 seconds |
| Stability (10 requests in a row) | 10/10 successful | 10/10 successful |
| Intelligibility (automatic back-check) | clearly better | clearly worse |
| Runs on the GPU? | no (not needed) | no, deliberately CPU only in this test |
| Affects Ollama (the AI itself)? | – | no, GPU/VRAM stayed untouched |

On the server tested (6 assigned CPU cores, no GPU use for this test) Chatterbox was about
**29 times slower** than Piper and also less intelligible in the sample. For short spoken
answers in a running conversation (what speech output is used for today) that's a clear
disadvantage.

## Why might Chatterbox still be interesting?

Chatterbox supports voice cloning (creating a new voice from a short recording) and many
more languages than Piper. For use cases without real-time requirements (e.g. producing a
recording in advance) and with GPU support it might be faster and sound better than in
this test – that wasn't checked.

## Where is the raw data?

- Test sentences, scripts, measurements, all generated audio files:
  `generated/tts-benchmark-20260717/` (on the reference server)
- The test server itself (Compose file, configuration, model cache):
  `services/voice/chatterbox-sidecar/`, `compose/ki/chatterbox-tts-sidecar.yml`

## What does this mean for me as a user?

Nothing changes. You keep hearing Piper, as described in
[Changing the speech output voice](tts-stimme-wechseln.md). This article only documents a
completed test – there's no switch for it in Open WebUI.
