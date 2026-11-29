# Installing the Mnemosyneum certificate on iPhone/iPad

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/zertifikat-iphone-ipad.md)

How to teach your iPhone or iPad once to trust the Mnemosyneum server – required for
microphone access in Safari and for a connection without any security warning.

---

## Goal

After this article Safari on your iPhone/iPad no longer shows a security warning when
you open a Mnemosyneum address (e.g. `https://mnemo-chat.local/`).

---

## Requirements

- The iPhone/iPad is on the same home network (Wi-Fi) as the Mnemosyneum server.
- You know an address of the server, e.g. `https://mnemo-chat.local/` or
  `https://<server-ip>/`.
- This step is needed **once per device**, not per service – once the certificate is
  trusted, all Mnemosyneum addresses work without further setup.

**Why this is needed:** Mnemosyneum has no public internet address and therefore
can't get a certificate from a well-known public certificate authority (as a normal
website on the internet does). Instead the server issues its own certificate. For
your device to accept it, it must trust this self-hosted certificate authority (CA)
once. Full background: [TLS/HTTPS and certificates](tls-zertifikate.md).

---

## Step by step

1. On the iPhone/iPad open in **Safari**: `https://mnemo-chat.local/` (or any other
   Mnemosyneum address).
2. You get a warning that the connection isn't private ("This Connection Is Not
   Private"). That's normal – it only means the certificate authority isn't trusted
   yet, not that something is broken.
3. Open the fixed download address of the root certificate in Safari:
   **`https://mnemo-chat.local/downloads/root.crt`** (equivalent:
   `https://<server-ip>/downloads/root.crt`). The server delivers the file live –
   nobody needs to send you anything, and if the root certificate ever changes, the
   same address automatically delivers the current file.
4. Safari asks whether the downloaded profile should be installed ("Profile
   Downloaded"). Tap **Close**, then open **Settings** – a new entry **Profile
   Downloaded** appears at the top.
5. Tap **Profile Downloaded** → **Install** (confirm several times, enter
   passcode/Face ID).
6. **Important second step many forget:** go to **Settings → General → About →
   Certificate Trust Settings** and enable full trust for the newly installed
   certificate (**"Caddy Local Authority …"**). Installing alone is **not** enough –
   this extra switch is a separate confirmation step Apple deliberately requires.
7. Reload `https://mnemo-chat.local/` in Safari – the warning disappears.

---

## (Optional) Checking the fingerprint

If you want to be sure you're installing the certificate of **your own** Mnemosyneum
server (e.g. with several devices in the household): tap the certificate in step 5 to
show details, and compare the SHA-256 fingerprint with the value read on your server
(see [TLS/HTTPS and certificates](tls-zertifikate.md#sha-256-fingerprint)).

---

## Verification

`https://mnemo-chat.local/` (or any other Mnemosyneum address) loads without a
security warning, with a closed padlock in the address bar.

---

## Common problems

- **The warning remains after step 7:** check that **full** trust was really enabled
  in step 6 – "installed" and "trusted" are two separate steps on iOS/iPadOS.
- **`…/downloads/root.crt` shows an error page instead of the certificate file:** the
  Mnemosyneum proxy (`mnemo-proxy`) isn't running or was just restarted. Once the
  proxy runs again, the same address works again.
- **No "Profile Downloaded" entry in Settings:** Safari may only have displayed the
  file instead of offering it for download – check that you really opened the
  `/downloads/root.crt` address (not the normal start page).
- **The certificate changes again after a few hours:** normal – Caddy renews the
  actual (short-lived) certificate automatically; the **root** certificate you
  trusted stays unaffected, no new trust step needed. Only a real **root** change
  (very rare, about every 10 years or after data loss on the server) requires
  repeating this procedure.

---

## Undo

Select and remove the installed certificate profile under **Settings → General → VPN
& Device Management**. Safari then shows the original security warning again.

---

## Further reading

- [TLS/HTTPS and certificates](tls-zertifikate.md) – full background, fingerprint,
  error pictures
- [Certificate on macOS](zertifikat-macos.md)
- [Voice on iPhone and iPad](../07-sprache-ueberall/sprache-iphone.md) – what you can
  do with the microphone/voice **after** this step
