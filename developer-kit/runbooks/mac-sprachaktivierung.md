# Runbook: Mac voice activation (local wake word → chat)

Abort-safe build plan for Codex. Area 7 of the agent-platform expansion. Goal: a
**local** wake word in the Mac menu-bar app that, on hearing it, captures a
spoken question, gets an answer from the Ask service and shows (optionally
speaks) it — all on the owner's own machine/server, no cloud.

Important constraints:
- **Build/verify on a Mac only.** This repo's apps are XcodeGen-driven
  (`apps/apple/MnemoMac/project.yml` is the source; never hand-edit
  `Info.plist`/`pbxproj`). After each Swift/plist step: `cd apps/apple/MnemoMac
  && xcodegen generate` then build in Xcode. A Linux session cannot compile it,
  so a step's "verify" there is limited to `xcodegen generate` succeeding and a
  YAML/plist validation; the real build check happens on the Mac.
- **Keep the ASCII logo** (`apps/apple/MnemoMac/Design/logo-ascii.txt`, shared
  `ASCIILogo.swift`) untouched.
- Off by default: a menu toggle enables listening; the mic entitlement and a
  clear indicator are required.

> **Status 21.12.2026: the code builds on the Mac** (ADR-0192); lifecycle bugs
> found in review are fixed (see the ADR status). Still open: a test with a real
> voice (prompts, wake word, answer). Files:
> `Sources/Sprachaktivierung.swift` (wake word + on-device STT + state + TTS),
> the wiring in `Sources/MnemoMacApp.swift` (`VoiceWiring`, `fragenUeberPostfach`),
> the menu toggle in `Sources/Oberflaeche.swift`, the entitlement
> (`device.audio-input`) and the Info.plist usage strings in `project.yml`, and
> the wiki page `02-dienste/mac-sprache.md` DE/EN. **On a Mac:** `xcodegen
> generate`, build, and verify/adjust the audio/speech pipeline, the macOS
> permission prompts and the mailbox partner id "sprachmodell". The steps below
> are the design record; most are now reflected in the draft.

Reuse what exists: the Ask service answers questions
(`POST /v1/ask {question, kurz, language}`, see `scripts/rag/api_server.py`); the
Mac app already talks to the server via `ServerAPI.swift` with the installation's
own CA (`MnemoTrust`). The voice pipeline `scripts/rag/voice.py` is STT→RAG→TTS
but is file-based and has **no wake word** by design — the wake word belongs in
the client.

## Overall steps (Gesamtschritte)

1. Decide the wake-word engine (on-device) and the STT path; write it down.
2. project.yml: add the microphone/speech entitlements + usage strings.
3. A `Sprachaktivierung.swift` listener, **off by default**, with a menu toggle.
4. On wake: capture → text (STT) → `ServerAPI.ask` → show the answer.
5. Optional: speak the answer (TTS) and a listening indicator.
6. Docs: ADR, wiki DE/EN, assessment/TODO; translation check.

Each step is one commit. Steps 2–5 are Mac-only to verify; commit them anyway so
the owner/Codex can build on the Mac — an interruption never loses a step.

## Step 1 — decide engine + STT (no code)

- Wake word, on-device: prefer Apple's **Speech** framework (`SFSpeechRecognizer`
  with `requiresOnDeviceRecognition = true`) listening for a short phrase, or a
  small local model (openWakeWord) if a fixed phrase is wanted. Keep it local.
- STT for the actual question: same on-device Speech recognizer, or record a WAV
  and POST it to a server voice endpoint. Simplest first version: on-device
  Speech → text, then `/v1/ask`. Write the choice into this runbook and the ADR.

## Step 2 — entitlements (project.yml)

- In `apps/apple/MnemoMac/project.yml` / `Resources/MnemoMac.entitlements` add the
  microphone and speech-recognition entitlements under the hardened runtime, and
  the `NSMicrophoneUsageDescription` / `NSSpeechRecognitionUsageDescription`
  strings (DE/EN). Keep the hardened runtime on.
- **Verify:** `xcodegen generate` succeeds; plist is valid
  (`plutil -lint` on the Mac). **Commit** + **sync**.

## Step 3 — the listener, off by default

- Add `apps/apple/MnemoMac/Sources/Sprachaktivierung.swift`: an `ObservableObject`
  that starts/stops an `AVAudioEngine` tap and the recognizer. A stored toggle
  (off by default) in the menu (`Oberflaeche.swift`/`MnemoMacApp.swift`) turns it
  on; a visible indicator shows it is listening. No network yet — just log a
  detected wake word.
- File header + why-comments per the repo rules; English.
- **Verify (Mac):** toggling on asks for mic permission and logs on the wake word.
  **Commit** + **sync**.

## Step 4 — wake → ask → show

- On wake: capture the following utterance as text (step 1 STT), then call the
  Ask service through `ServerAPI` (reuse its session/CA; add an `ask(question:)`
  if none exists). Show the answer in a small panel/popover (a new lightweight
  view, or reuse `Hauptfenster`/`Postfach` styling).
- Handle errors as UI messages (server down, no speech) — never crash the app.
- **Verify (Mac):** wake word → spoken question → answer appears. **Commit** +
  **sync**.

## Step 5 — speak + indicator (optional)

- Optionally speak the answer: either `AVSpeechSynthesizer` (local, simplest) or
  the server's Piper voice. Add a clear "listening/answering" menu-bar indicator.
- **Verify (Mac):** answer is spoken; indicator reflects state. **Commit** +
  **sync**.

## Step 6 — docs

- New ADR (engine/STT choice, privacy: on-device, off by default). Wiki page
  `02-dienste/mac-sprache.md` (+ `docs/en/…`, keep the pair in sync). Update the
  assessment (area 7) and `docs/TODO.md`.
- Pull along the apps/README per the project rule if a user-facing capability
  list mentions it.
- **Verify:** `python3 scripts/check-uebersetzungen.py` all-current.
  **Commit** + **sync**; update `developer-kit/CONTEXT.md`.

## Do NOT

- Do not hand-edit `Info.plist` or `.pbxproj` — only `project.yml` + sources.
- Do not touch the ASCII logo files.
- Do not send audio or questions to any cloud service — on-device STT and the
  local Ask service only.
