# Voice on the Apple Watch

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-apple-watch.md)

How to have a question answered from the Apple Watch with a self-made shortcut.

> **Recommended: without Siri, completely local.** The Home Assistant app on the watch has
> Assist built in: open the app → microphone → speak. Recognition, answer and voice come from
> your own server (pipeline "Mnemosyneum"), including home questions like "How warm is it in
> the living room?". Setup and usage: [Voice via Home Assistant](sprache-home-assistant.md).
> The shortcut below remains as an alternative – it uses Siri, whose speech recognition runs
> at Apple.

---

## Goal

After this article you can ask a question on the Apple Watch (by Siri or a tap) and have the
answer read aloud right on your wrist.

---

## Requirements

- An iPhone with the **Shortcuts** app, paired with your Apple Watch.
- iPhone/watch are on the same home network as the Mnemosyneum server, **or** have access via
  another route (e.g. VPN) – no internet reachability needed.
- Your personal API key for the Ask API (ask the administrator – each device has its own key,
  stored on the server in `config/mnemo/api-clients.json`, entry `apple-watch`).
- **Note:** this article describes steps you must do yourself – the shortcut file can't be
  generated for you, since it can only be created in Apple's Shortcuts app and is tied to an
  Apple ID.

---

## Step by step

1. On the iPhone open the **Shortcuts** app → **+** (new shortcut).
2. Add the action **"Dictate Text"** (language: German or English).
3. Add the action **"Get Contents of URL"**:
   - Method: `POST`
   - URL: `https://<server-address>:5443/v1/ask`
   - Headers: `X-Mnemo-Api-Key` = `<your key>`, `Content-Type` = `application/json`
   - Request body (JSON):
     ```json
     { "question": "Dictated Text", "spoken": true, "top_k": 5 }
     ```
     (replace "Dictated Text" with the variable from step 2, don't enter it as literal text.)
4. Add the action **"Get Dictionary Value"**, key: `answer` (reads the answer from the JSON
   response).
5. Add the action **"Speak Text"**, text: the result from step 4.
6. Name the shortcut, e.g. "Ask Mnemosyneum", and enable **"Show on Apple Watch"** and
   **"Use with Siri"** in the shortcut settings.

### Usage

- On the watch: open the Shortcuts app → tap "Ask Mnemosyneum", or
- say "Hey Siri, Ask Mnemosyneum" (the name you chose in step 6 is also the Siri phrase).

---

## Verification

After tapping/saying it, you dictate your question, the watch briefly shows activity, and then
reads an answer aloud.

---

## Common problems

- **"Get Contents of URL" fails / times out:** check that iPhone/watch are really on the same
  network as the server, and that address/port (`:5443`) are correct.
- **Error because of an untrusted certificate:** as described in
  [Voice on the iPhone](sprache-iphone.md), the server certificate must be trusted once on the
  iPhone (then also applies to the paired watch). Shortcuts are stricter about untrusted
  certificates than Safari – do this step first.
- **"Get Dictionary Value" finds no key `answer`:** the Ask API probably returned an error (e.g.
  wrong API key) – check the headers from step 3 again carefully.
- **Error with `"code": "rate_limited"`:** too many requests in a short time – wait briefly and
  try again. Each device has its own per-minute limit.

---

## Undo

Delete the shortcut in the Shortcuts app (swipe left → trash icon) – that changes nothing on
the server.

---

## Further reading

- [Voice on the iPhone](sprache-iphone.md)
- [Asking the knowledge base](../06-mnemo/frage-stellen.md)
- [Voice dialogue (terminal)](../06-mnemo/sprachdialog.md)
