# Voice on iPhone and iPad (Safari)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/07-sprache-ueberall/sprache-iphone.md)

How to use Open WebUI by voice on the iPhone or iPad – including the one-time setup step Safari
requires for it (detailed separate guide:
[Certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md)). The procedure is the
same on iPhone and iPad; a note for the Mac is at the end of this article.

> **Also possible: voice to your home and the knowledge base without a browser and without
> cloud** – via Assist in the Home Assistant app (speech bubble icon → microphone), see
> [Voice via Home Assistant](sprache-home-assistant.md). This article describes Open WebUI's
> voice function in the browser (chat with history).

---

## Goal

After this article you can ask Mnemosyneum a question by microphone in Safari on the iPhone or
iPad.

---

## Requirements

- The iPhone/iPad is on the same home network (Wi-Fi) as the Mnemosyneum server.
- You know the server's address (IP or name), e.g. the IP or – recommended, works
  automatically thanks to Bonjour – `mnemo-chat.local`. Both reach the same server; the
  certificate trust below is set up only once, whichever address you use.

**Important:** Safari only allows microphone access over a secured connection (`https://`).
Since this server has no certificate from a public authority (as a normal website on the
internet does), your iPhone must trust the server once – that's the main part of this guide.

---

## Step by step

### One-time setup: trust the server certificate

**This step has its own detailed guide:**
[Certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md) (including download
link, fingerprint check and troubleshooting). Complete it once before continuing here.

### Using Mnemosyneum by voice

1. Open `https://mnemo-chat.local/` (or `https://<server-address>/`) in Safari.
2. Follow [Voice in Open WebUI](sprache-open-webui.md) – tap the microphone icon, allow
   permission, speak.

---

## Verification

`https://<server-address>/` loads without a warning, the microphone icon can be tapped, Safari
asks for microphone permission and lets you grant it.

---

## Common problems

**Problems with the certificate itself** (warning remains, `root.crt` can't be downloaded or
similar): see [Certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md#common-problems)
– the following points concern only the microphone/voice function once the certificate is
trusted.

- **No microphone icon/no permission pop-up although the certificate is trusted:** restart the
  iPhone or close Safari completely and reopen it – iOS caches permission decisions per website
  session.
- **"Permission denied when accessing media devices" / "… microphone":** Open WebUI shows this
  message for two completely different causes without the text distinguishing them – see the
  [decision aid below](#decision-aid-what-is-really-causing-it).

### Decision aid: what is really causing it?

1. **Check the address bar first.** Does it really say `https://` with a padlock, without
   `:3000` or another port number at the end? If not (e.g. `http://<ip>:3000/` from an old
   bookmark or Safari history): that's the cause. Without a secured connection the browser
   doesn't provide the microphone at all – Safari shows exactly the same error as for a real
   permission denial, although the actual cause is different. Open `https://<server-address>/`
   (without a port) instead.
2. **The address is correct (`https://`, no port) and the message appears anyway:** now it's a
   real iOS permission. Check in order:
   - **Settings → Safari → Microphone** (global default for all websites) – if it says "Deny",
     Safari doesn't even ask but refuses immediately. Set it to "Ask" or "Allow".
   - **Settings → Screen Time → Content & Privacy Restrictions → Privacy → Microphone** – if
     Screen Time is active, microphone access for Safari may be blocked completely here,
     independently of Safari's own setting.
   - **Already denied once for this address:** Settings → Safari → scroll down to the
     website-specific settings (or in Safari itself: "aA" menu in the address bar → Website
     Settings) → reset the microphone permission for this address / set it to "Allow".
3. **All three are fine and it still doesn't work:** restart the iPhone (see above) and try
   again.

**Additional note:** does the message say exactly "… **media devices**" (not "… microphone")?
Then it came from the phone/headphone icon for the hands-free voice dialogue ("Call"), not from
the normal microphone icon in the text field ("Dictate"). Both lead to the same root cause for a
real permission problem, but the call function gives no further details – steps 1–3 above
remain the only way to narrow down the cause in that case.

---

## Voice on the Mac

To use Safari on the Mac for voice with Mnemosyneum: certificate trust works differently there
than on iOS (keychain instead of a certificate profile) – separate guide:
[Certificate on macOS](../04-betrieb/zertifikat-macos.md). Then exactly as above: open the
address, tap the microphone icon.

---

## Undo

Remove the installed certificate again: see "Undo" in
[Certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md) or
[Certificate on macOS](../04-betrieb/zertifikat-macos.md).

---

## Further reading

- [Certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md)
- [Certificate on macOS](../04-betrieb/zertifikat-macos.md)
- [TLS/HTTPS and certificates](../04-betrieb/tls-zertifikate.md)
- [Voice in Open WebUI](sprache-open-webui.md)
- [Voice on the Apple Watch](sprache-apple-watch.md)
