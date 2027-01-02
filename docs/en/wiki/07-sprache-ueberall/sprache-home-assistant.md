# Voice via Home Assistant (local, without cloud)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-home-assistant.md)

With Home Assistant's voice assistant "Assist" you talk directly to your home and your knowledge
base – completely on your own server: speech recognition (Whisper), answer (Home Assistant or
Mnemosyneum) and speech output (Piper) never leave your home network. Usable via the Home
Assistant app on iPhone and Apple Watch, the browser and voice satellites.

---

## Goal

You can ask by voice or text "How warm is it in the living room?", "Turn off the light in the
kitchen" or "What is Mnemosyneum?" and get the answer spoken – without Amazon, Google or Apple.
(The bundled sentences and the house/knowledge router are German; Assist itself supports many
languages.)

---

## Requirements

- Home Assistant runs (see [Home Assistant](../02-dienste/home-assistant.md)).
- The speech services run (the installer starts them):
  `docker compose -p smarthome -f compose/smarthome/sprache.yml up -d`
- Set up once (see below): integrations and the pipeline "Mnemosyneum".
- For iPhone/Apple Watch: the Home Assistant app, connected to your Home Assistant (on Wi-Fi or
  via VPN).

---

## Step by step

### How it works

```
Microphone (app, watch, satellite)
  → Home Assistant Assist, pipeline "Mnemosyneum"
     → speech recognition: Whisper (wyoming-whisper, on the server)
     → agent "Mnemosyneum" with a router:
          home question → built-in Assist agent (devices, rooms, sensors)
          otherwise     → Mnemosyneum knowledge base (short answer, ≤ 3 sentences)
     → speech output:      Piper (wyoming-piper, voice "Thorsten")
  → answer spoken and as text
```

A **home question** means: a command word at the start (schalte, mach, mache, stelle, dimme,
setze, aktiviere, deaktiviere – switch, make, set, dim, activate …), a room name from Home
Assistant or a device word (Licht, Temperatur, warm, Luftfeuchtigkeit, Steckdose, Rollladen,
Fenster, Tür – light, temperature, humidity, socket, shutter, window, door …). If Home Assistant
finds nothing, it says so honestly ("no lamp found") – the knowledge base is then deliberately
not asked; it could only read out old values from documents.

### One-time setup (administrator)

1. Create a **long-lived access token** in Home Assistant: your name at the bottom left → tab
   **Security** → "Long-lived access tokens" → "Create token" (name e.g. "voice setup").
2. Put the token into a file only root can read, e.g. `config/mnemo/ha-token.secret`
   (`chmod 600`).
3. Set up:
   ```
   sudo python3 scripts/sprache-einrichten.py --token-datei config/mnemo/ha-token.secret
   ```
   Creates (if not present) the "Wyoming" integrations for Whisper and Piper and the
   "Mnemosyneum" integration and sets the pipeline "Mnemosyneum" as default. Can be run
   repeatedly. Test first with `--probelauf` (dry run).
4. Delete the token afterwards when it's no longer needed (Profile → Security).

### Usage

**iPhone (Home Assistant app):** open the app → **speech bubble icon (Assist)** at the top right →
"Mnemosyneum" must be shown at the top → tap the microphone and speak. Faster: put Assist in a
widget or the Control Centre.

**Apple Watch (Home Assistant app on the watch):** open the app → Assist/microphone → speak.
Answer as text and spoken. Assist can be added to the watch face as a complication. If the watch
uses a different assistant: iPhone app → Settings → Companion App → Apple Watch → pipeline
"Mnemosyneum".

**Browser:** Home Assistant → speech bubble icon at the top right (text; the microphone needs
HTTPS).

Examples:

| You say | Answer from |
|---|---|
| "Wie warm ist es im Badezimmer?" / "Wie hoch ist die Luftfeuchtigkeit im Wohnzimmer?" | Home Assistant (the room's sensors) |
| "Welche Lichter sind an?" | Home Assistant |
| "Mache das Licht im Badezimmer aus" | Home Assistant (switches exposed devices) |
| "Schalte das Licht auf warmweiß" (warm white) | Mnemosyneum sets the lamps, see below |
| "Was ist das Mnemosyneum?" | knowledge base |

### Colours, shades of white and brightness

The sentences are German:

- **Whites:** Kerzenlicht (candle), warmweiß, neutralweiß, kaltweiß, Tageslicht (daylight) or a number ("auf 3000 Kelvin").
  "Gemütlich" (cosy) counts as warm white.
- **Colours:** rot, orange, gelb, gold, grün, türkis, blau, lila, violett, rosa, pink and magenta, also hellblau, dunkelblau,
  hellgrün and dunkelgrün.
- **Step by step:** "Mach das Licht wärmer" (warmer) or "kälter" (colder). A brightness may be added: "Licht auf blau, 40 Prozent".
- **Brightness:** "Stelle das Licht im Bad auf 50 Prozent", "heller" (brighter), "dunkler" (darker), "Dimme das Licht" (dim), "ganz hell"
  (full) or "ganz dunkel" (lowest). One step is 25 percent. "Dunkler" never switches off completely. Other names of a room
  (Badezimmer = "Bad") are entered in Home Assistant at the area as an alias.

If you name a room or a lamp, the wish counts there, otherwise in the room of the voice device. If Mnemosyneum does not know the
room, it asks. If something is lit in the room, only those lamps change, otherwise they are switched on. If a lamp cannot show
colours or does not answer, it says so.

### Custom voice commands (running a command)

Besides knowledge questions and home commands, a sentence can start a **custom command** on the
server – for example "Drucke den Einkaufszettel" (print the shopping list). That works on every
path that reaches Mnemosyneum: voice satellite, Assist in Home Assistant, iPhone and watch app.

The mapping lives in `config/mnemo/zugaenge/sprachbefehle.json` (root only, **not in the
installation package** – your own devices and projects stay private):

```json
[{ "stichwoerter": ["druck", "einkauf"],
   "befehl": ["python3", "scripts/mein-skript.py"],
   "antwort": "Ich drucke den Einkaufszettel." }]
```

- **stichwoerter** (keywords): all must appear in the sentence (as part of a word) – "druck"
  also matches "drucke" and "ausdrucken".
- **befehl** (command): a fixed argument list, runs in the background without a shell. Nothing
  from the spoken sentence gets into the command.
- **ausgabe_sprechen** (say the output): with `true` the system waits for the command and reads out the last line it
  prints, for example "Der Drucker antwortet nicht". The fixed answer is then not used.
- **antwort** (answer): read aloud immediately; command errors only appear in the journal
  (`journalctl -u mnemo-ask-api`).
- Changes to the file take effect immediately, without a restart.
- Order: weather and home questions (light, temperature, room names …) are caught first. Choose
  keywords that don't contain a home word.

**Triggering a shortcut on the iPhone:** for anything only the phone can do (e.g. Apple's
Reminders), there's `scripts/handy-kurzbefehl.py`. It sends a notification via the Home
Assistant app; tapping it starts the named iOS shortcut:

```json
{ "stichwoerter": ["druck", "einkauf"],
  "befehl": ["python3", "scripts/handy-kurzbefehl.py",
             "--geraet", "mobile_app_<name>", "--kurzbefehl", "<shortcut name>",
             "--text", "Tap to print the shopping list"],
  "antwort": "Ich habe es an dein Handy geschickt." }
```

That's not hands-free – iOS doesn't let shortcuts be started unnoticed from outside – but needs
no second list on the server.

### Second voice: OmniVoice (optional)

Besides Piper (Thorsten, fast) there's the speech output **OmniVoice**: voices from a description
or cloned from a 10–20-second recording, much more natural – but ~18 s per sentence on the CPU.
So Thorsten stays the pipeline's voice; OmniVoice suits announcements without time pressure (e.g.
in automations via `tts.speak` with `tts.omnivoice`).

- Start: `docker compose -p smarthome -f compose/smarthome/sprache.yml --profile omnivoice up -d`
  (downloads ~3.7 GB the first time). The model file must be under
  `services/smarthome/sprache/omnivoice/omnivoice/`: after the first (failing) start, copy
  `omnivoice.int4.onnx` and `.onnx.data` from the folder
  `hub/models--rhasspy--omnivoice-onnx/snapshots/…/` there (`cp -L`) and restart – onnxruntime
  rejects the cache's symlinks.
- Voices: per folder `stimmen/de_DE/<name>/` either `instruct.txt` with properties
  (`female, young adult, moderate pitch`; possible are gender, age, pitch, whisper) or
  `ref.wav` + `ref.txt` (recording and its text) for cloning.
- In Home Assistant: integration "Wyoming", host `127.0.0.1`, port `10201`.

### Voice satellites (replacement for Echo devices)

For hands-free talking in a room: ESPHome devices with microphone and speaker that detect the
wake word themselves and register in Home Assistant as Assist devices – e.g. "Home Assistant
Voice" (Preview Edition), ESP32-S3-BOX-3 or FutureProofHomes Satellite1. They automatically use
the default pipeline "Mnemosyneum". Bundled wake words: "Okay Nabu", "Hey Jarvis", "Hey Mycroft".
Tested with the Home Assistant Voice PE and the self-trained word "Nemo":
[Voice PE with the wake word "Nemo"](voice-pe-nemo.md).

**Making lamps easy to reach by voice:** Assist finds a lamp by its name, an alias or the room.
Give every lamp a speakable name or alias (Settings → Entities → lamp → Voice assistants →
Aliases, e.g. "Stehlampe eins") and assign it to an area; better don't expose grouped room lamps
of the Hue bridge to Assist, otherwise there are duplicate hits. Then "Schalte die Stehlampe eins
aus" and "Schalte das Licht im Wohnzimmer aus" work.

---

## Verification

- Settings → Voice assistants: pipeline **"Mnemosyneum"** is marked with a star as default;
  speech recognition "faster-whisper", speech output "piper", conversation agent "Mnemosyneum".
- Assist in the app: "Wie warm ist es im …?" answers with the reading, "Was ist das
  Mnemosyneum?" with knowledge from your own base.
- Troubleshooting: Settings → Voice assistants → Mnemosyneum → ⋮ → **Debug**: shows per run what
  was recognized and answered.

---

## Common problems

| Observation | Cause | Solution |
|---|---|---|
| "No text recognized" | nothing or too quietly spoken | tap the microphone, then speak; closer to the device |
| A word is misrecognized (e.g. "Mnemosyneum" → "in dem Museum") | unusual word, room echo, distance | speak closer to the device; add the word under `--initial-prompt` in `compose/smarthome/sprache.yml`; larger model (`--model`) |
| "The sensor in area … isn't delivering a value" right after a Home Assistant restart | battery sensors only report at the next measuring interval | wait a few minutes |
| "… antwortet gerade nicht. Ist der Strom an?" (does not answer) | the lamp is switched off at the wall or not in the Wi-Fi | give it power; it reports by itself after a short time |
| "… oder in der Govee-App fehlt die LAN-Steuerung" (LAN control missing) | the Govee lamp has power, but accepts nothing from the home network | switch it on in the Govee app, see [Govee lamps](../02-dienste/smarte-leuchtmittel.md#adding-govee-lamps) |
| It always asks "In welchem Raum?" (which room) | the voice device has no area in Home Assistant | enter the area at the voice device under Settings → Devices |
| "No lamp found in area …" | no (exposed) light in that room | assign the device to the area or expose it to Assist |
| Answer from Home Assistant instead of knowledge (or vice versa) | router chose wrongly | rephrase; the router's words are in `custom_components/mnemosyneum_conversation/weiche.py` |
| "Wie wird das Wetter morgen?" → "no area …" or made-up values | the built-in Assist intent only knows the fixed question "how is the weather?" (current value only) | **solved in the integration itself**: `custom_components/mnemosyneum_conversation/wetter.py` answers weather questions directly from the HA weather entity (current + forecast today/tomorrow, including rain). Requirement: a `weather.*` entity exists in HA (e.g. `weather.forecast_home`) |
| Knowledge questions take long | language model is being loaded (first time after a 15 min pause) | wait; faster afterwards |

---

## Undo

Settings → Voice assistants: choose another pipeline as default or delete "Mnemosyneum"; delete
the "Wyoming" and "Mnemosyneum" integrations under Devices & services; stop the services:
`docker compose -p smarthome -f compose/smarthome/sprache.yml down`.

---

## Further reading

- [Home Assistant](../02-dienste/home-assistant.md) – room climate sentences, token
- [Voice on the Apple Watch](sprache-apple-watch.md)
- [Voice on iPhone and iPad](sprache-iphone.md)
- [Voice via Alexa](sprache-alexa.md) – transitional solution
- [Voice PE with the wake word "Nemo"](voice-pe-nemo.md)
