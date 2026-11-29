# Voice via Alexa

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-alexa.md)

Talk to Mnemosyneum directly with any Echo device: "Alexa, frage Mnemo, was ist das
Mnemosyneum?" – the answer comes from your own knowledge base; questions about your home ("…
nach der Temperatur im Badezimmer") are answered by Home Assistant. Amazon only recognizes the
speech and reads aloud; your server produces the answer. The skill and its sentences are German
(skill language de-DE).

---

## Goal

You can ask your knowledge base questions and query room values from Home Assistant on all Echo
devices of your Amazon account, also several questions in a row, and you know how the connection
is built and how to check or switch it off.

---

## Requirements

- Your own Alexa skill "Mnemosyneum" in the Amazon developer account (free, your normal Amazon
  login, developer.amazon.com) in development mode (tab **Test** set to "Development").
  Publishing is **not** needed: the skill is then automatically active on all Echos of **the same
  Amazon account** (Alexa app → Skills & Games → Your Skills → "Developer"), provided their
  **device language is German**.
- On the server: the service `mnemo-alexa-bruecke` (Alexa bridge) and an HTTPS path through which
  Amazon reaches it (see "How it works" and "Setup from scratch").
- For home questions (optional): a Home Assistant access in `config/mnemo/alexa.json` (see
  "Querying and controlling your home").

---

## Step by step

### Speaking

Instead of "Alexa", your own wake word applies (e.g. "Echo"). The skill is called "Mnemosyneum" in
the app; it's invoked with **"Mnemo"**.

| You say | What happens | tested |
|---|---|---|
| "Alexa, **starte Mnemo**" (start Mnemo) | greeting, then questions without saying "Alexa" again | yes |
| "Alexa, **frage Mnemo**, was ist das Mnemosyneum?" | direct answer from the knowledge base | yes |
| "Alexa, frage Mnemo **nach der Temperatur im Badezimmer**" | reading from Home Assistant | yes |
| "**weiter**" (continue) | fetches an answer that took longer than ~6 s | yes (tests) |
| "stopp" / "nein" | ends | yes (tests) |

**Say "frage", not "frag":** in a test, Alexa interpreted "Alexa, frag Mnemo nach …" as a smart
home command itself ("no device named mnemo …"); the skill wasn't called at all. "frage Mnemo …"
or first "starte Mnemo" works reliably.

**How a question must start:** Amazon requires a fixed word at the start for free questions.
Recognized:

- question words: was, wie, wer, wo, wann, warum, wieso, weshalb, welche/r/s, wie viel, erzähl,
  erklär, kannst, gibt, ist, sind, hat, habe
- command words: schalte, mach, stelle, dimme, setze, aktiviere, deaktiviere
- articles: der, die, das, den, dem
- "frage …", "sag mir …", "ich möchte wissen …", "suche …"

"**nach**" is also in the language model, but in "frage Mnemo nach der Temperatur …" Alexa
swallows it as a conjunction – the skill receives "der Temperatur …" and recognizes it via the
articles. For you this just means: the sentence works the way you'd say it.

**If an Echo doesn't understand "Mnemo"** (pronounced like "Nemo"), write the invocation name the
way Alexa hears it: Build → Invocations → "nemo", Save, Build skill (or
`erzeugen.py --aufrufname nemo`).

### Querying and controlling your home (Home Assistant)

If a Home Assistant access is stored in `config/mnemo/alexa.json`
(`"home_assistant": {"url": "http://127.0.0.1:8123", "token": "…"}`), **home questions** go to
Home Assistant's voice assistant (Assist), everything else to the knowledge base:

| You say (after "starte Mnemo" or after "frage Mnemo …") | Answer from | tested |
|---|---|---|
| "Wie warm ist es im Badezimmer?" / "… nach der Temperatur im Badezimmer" | Home Assistant (the room's sensors) | yes |
| "Wie ist die Luftfeuchtigkeit im Kinderzimmer?" | Home Assistant | yes |
| "Welche Lichter sind an?" | Home Assistant | yes (directly to Assist) |
| "Schalte das Licht im Wohnzimmer ein" | Home Assistant switches | recognition yes, not yet confirmed via Alexa |
| "Kannst du die Heizung im Badezimmer einschalten?" / "… auf 22 Grad stellen" | Home Assistant (heating mode, target) | recognition yes, not yet confirmed via Alexa |
| "Schalte die Heizung im Badezimmer für 10 Minuten auf Lüften" | Home Assistant (ventilates, then previous state) | recognition and procedure yes, not yet confirmed via Alexa |
| "Was ist das Mnemosyneum?" / "Wer ist …?" | knowledge base | yes |

**Ventilation via Alexa:** the sentence must start with a word the Alexa language model knows (see
above) – "schalte …" works, "lüfte das Badezimmer …" doesn't: Alexa doesn't know "lüfte" as a
sentence start and then reports "I didn't understand that". In the Home Assistant app both forms
work.

A **home question** means: a command word (schalte, mach, stelle, dimme, setze, aktiviere,
deaktiviere), a room name from Home Assistant or a device word (Licht, Temperatur, warm,
Steckdose, Rollladen, Fenster, Tür …). If Home Assistant finds nothing, Alexa says so honestly
("no sensor found") – the knowledge base is then deliberately not asked; it could only read out
old values from documents.

- Room temperature/humidity come from custom sentences in Home Assistant (see
  [Home Assistant](../02-dienste/home-assistant.md), "Custom voice commands: room climate").
- Only devices exposed to Assist are switched (Settings → Voice assistants → Expose entities).
  Deliberately **don't** expose door locks, garage doors or similar there: anyone within earshot
  of an Echo could open them otherwise.
- New command words need a new language model (`erzeugen.py`, paste, Build skill).

### Custom voice commands (running a command)

Besides questions and home commands, the bridge can run a **custom command** on the server by
voice – e.g. "starte Mnemo … drucke den Kalender". The mapping lives in
`config/mnemo/zugaenge/sprachbefehle.json` (root only, **not in the installation package** – your
own devices/projects stay private):

```json
[{ "stichwoerter": ["druck", "kalender"],
   "befehl": ["python3", "scripts/mein-skript.py"],
   "antwort": "Erledigt." }]
```

- **stichwoerter** (keywords): all must appear in the utterance (as part of a word).
- **befehl** (command): runs in the background; errors only go to the journal, never as an
  announcement in the room.
- The **first word** (here "drucke"/"druck") must be in the language model as a carrier
  (`TRAEGER` in `alexa_bruecke.py`); then run `erzeugen.py` and **rebuild** the model in the skill
  (Build skill).

### Long answers

Alexa waits at most about 8 seconds. The answer is computed in the background; if it isn't ready
after 6 seconds (e.g. because the language model must be loaded first), Alexa says "Ich brauche
noch einen Moment. Sag einfach weiter." (I need a moment, just say continue) – after "weiter" the
answer comes. Answers are designed for two to three sentences.

### How it works

```
Echo ─► Amazon (speech recognition) ─HTTPS─► https://<own-domain>/<secret path>/
     ─► forwarding (e.g. web space + reverse SSH tunnel, built by the server)
     ─► Mnemosyneum 127.0.0.1:5075 (alexa_bruecke.py)
            ├─ home question ─► Home Assistant (Assist) ─┐
            └─ otherwise     ─► knowledge base ──────────┴─► answer back to Alexa
```

- **No port forwarding** needed on the router if the server builds the tunnel itself.
- **Every request is checked** per Amazon's rules: certificate chain from Amazon, signature over
  the unchanged content, timestamp (at most 150 s old), and only your own skill ID. Everything else
  is rejected.
- **Private stays private:** Alexa speaks out loud in the room – private knowledge objects (e.g.
  health) are therefore not used (`"privat": false` in `config/mnemo/alexa.json`).
- **Data-minimal:** questions and answers appear in no log – only "accepted/rejected" and the name
  of the recognized intent (e.g. `Absicht: Frage_artikel`) to find recognition problems.

### Security

The bridge is reachable from the internet via the forwarding. Therefore:

- **Only real requests from your skill:** certificate from Amazon (address, validity, chain to a
  trusted root), signature over the unchanged content, timestamp at most 150 s old, own skill ID.
  Everything else gets "403 nicht von Alexa" (not from Alexa). The secret path is only an extra
  hurdle; the actual security is the signature check.
- **No privileges:** the service runs as a throwaway user without rights (systemd `DynamicUser`),
  may only read, no `/home`, no devices, no new privileges
  (`systemd-analyze security mnemo-alexa-bruecke`: "OK"). It gets its configuration from systemd.
- **Overload:** size and time limit per connection, at most 8 concurrent requests; certificates
  only from Amazon's addresses, and failed fetches aren't retried for an hour.
- **Switching only via Assist:** the bridge itself switches nothing; with a Home Assistant access
  it passes home questions to Assist, which only controls exposed devices (own revocable token
  "Alexa-Brücke"). Private knowledge objects stay out, questions and answers appear in no log.
- **Remaining:** anyone within earshot of an Echo can ask – as usual with Alexa. The forwarding
  (e.g. the web space provider) sees questions and answers on their way; Amazon anyway (speech
  recognition).

### Setup from scratch

1. **Create a skill** (developer.amazon.com → Alexa Developer Console → "Create skill"): name
   "Mnemosyneum", German (DE), type "Custom", hosting **"Provision your own"**, "Start from
   scratch".
2. **Language model:** `python3 alexa/skill-package/erzeugen.py` writes
   `alexa/skill-package/interactionModels/custom/de-DE.json` and a copy for the dashboard. The page
   **Dashboard → `/alexa-sprachmodell.html`** explains every part (JSON itself has no comments) and
   copies the model with a button. Umlauts are written as `ä` – pure ASCII so nothing gets
   corrupted while copying. Paste into **Build → Interaction Model → JSON Editor**, **Save**,
   **Build skill**.
3. **Set up the HTTPS path:** an address with a valid certificate that forwards POST requests to
   `127.0.0.1:5075` – e.g. your own web space with a reverse tunnel, Home Assistant Cloud (Nabu
   Casa) or your own reverse proxy. Note the address as `endpunkt` in `config/mnemo/alexa.json`
   (template: `alexa/bruecke/alexa.example.json`).
4. **Endpoint** (Build → Endpoint): **HTTPS**, default region = value `endpunkt` from
   `config/mnemo/alexa.json`, certificate "My development endpoint has a certificate from a
   trusted certificate authority", **Save Endpoints**.
5. Enter the **skill ID** (shown on the endpoint page) as `skill_id` in `config/mnemo/alexa.json`.
6. **Service:** `sudo systemctl enable --now mnemo-alexa-bruecke` (only starts if
   `config/mnemo/alexa.json` exists).
7. **Test:** set the **Test** tab to "Development", type `starte mnemo` into the field (without
   "Alexa"/"Echo" in front, "ö" rather than "oe"), then `was ist das mnemosyneum`; with Home
   Assistant additionally `frage mnemo nach der temperatur im badezimmer`. Only test once the build
   reports "successful" – before that the simulator hangs or uses the old model.

---

## Verification

- `curl https://<own-domain>/<path>/` returns `{"status": "ok", "dienst": "mnemo-alexa-bruecke"}` –
  the whole path to the server works.
- A request without an Amazon signature (`curl -X POST …`) gets **403 "nicht von Alexa"** – the
  check works.
- `journalctl -u mnemo-alexa-bruecke` shows `Absicht: Frage_…` and `"POST / HTTP/1.1" 200` for
  every question. If it says `AMAZON.FallbackIntent`, no entry of the language model matched.
- Tests: `python3 -m unittest alexa/bruecke/test_alexa_bruecke.py`.

---

## Common problems

| Alexa says … | Cause | Solution |
|---|---|---|
| "Can't find a device named mnemo …" | Alexa interpreted "frag Mnemo …" as a smart home command; the skill wasn't called | say "**frage** Mnemo …" or first "starte Mnemo", then the question |
| "Das habe ich nicht verstanden. Beginne die Frage mit …" | no entry of the language model matched (journal: `Absicht: AMAZON.FallbackIntent`); often an old model in the skill | paste the model again via `/alexa-sprachmodell.html`, **Build skill**, wait for "Build successful" |
| "I don't know how to help with that" | wake word typed in the test field, "oeffne" instead of "öffne", or language model not built | only type `starte mnemo`; Build → **Build skill** |
| "There was a problem with the requested skill's response" | endpoint wrong/not saved, forwarding or bridge off | check the endpoint page; `systemctl status mnemo-alexa-bruecke` (and the tunnel if used) |
| Build error "invalid characters" (e.g. "erzÃ¤hl") | umlauts corrupted while copying | copy with the button on `/alexa-sprachmodell.html` |
| "Ich brauche noch einen Moment" for every question | language model not loaded or GPU busy (Open WebUI, night shift) | say "weiter"; the first question loads the model for 15 min |
| Journal: `abgewiesen: fremder Skill` (rejected: foreign skill) | skill ID in `alexa.json` doesn't match | take the skill ID from the endpoint page, restart the service |
| Journal: `abgewiesen: Zertifikatskette` (rejected: certificate chain) | system certificates outdated | `sudo apt install --reinstall ca-certificates` |

After a DSL reconnect (new IP) the tunnel rebuilds itself within about 1–2 minutes.

---

## Undo

- Switch off immediately: `sudo systemctl disable --now mnemo-alexa-bruecke` (or switch off the
  forwarding/tunnel – then Amazon can't reach the server any more).
- Delete the skill in the developer console.

---

## Further reading

- [Voice via Home Assistant](sprache-home-assistant.md) – the same knowledge base via Assist
- [Alexa and Home Assistant](alexa-home-assistant.md) – controlling lamps in both
- [Voice dialogue (terminal)](../06-mnemo/sprachdialog.md)
