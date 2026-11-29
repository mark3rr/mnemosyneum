# Installing the Mnemosyneum certificate on macOS

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/zertifikat-macos.md)

How to teach your Mac once to trust the Mnemosyneum server – required for microphone
access in Safari and for a connection without any security warning.

---

## Goal

After this article Safari (and other browsers using the system keychain) on your Mac
no longer shows a security warning when you open a Mnemosyneum address.

---

## Requirements

- The Mac is on the same home network (Wi-Fi/cable) as the Mnemosyneum server.
- You know an address of the server, e.g. `https://mnemo-chat.local/` or
  `https://<server-ip>/`.
- You have administrator rights on the Mac (needed for the keychain step below).
- This step is needed **once per Mac**, not per service.

**Why this is needed:** Mnemosyneum has no public internet address and therefore
issues its own HTTPS certificate instead of getting one from a publicly known
certificate authority. For your Mac to accept it, it must trust this self-hosted
certificate authority (CA) once. Unlike iOS/iPadOS with certificate profiles, macOS
uses **Keychain Access** for this. Full background:
[TLS/HTTPS and certificates](tls-zertifikate.md).

---

## Step by step

1. In **Safari** on the Mac open the fixed download address of the root certificate:
   **`https://mnemo-chat.local/downloads/root.crt`** (equivalent:
   `https://<server-ip>/downloads/root.crt`). The file `root.crt` lands in your
   Downloads folder.
2. Double-click the downloaded file – this opens **Keychain Access** with a preview of
   the certificate (name: **"Caddy Local Authority …"**).
3. Drag the certificate into the **System** keychain (not "login", visible in the left
   column of Keychain Access) – this requires your administrator password. Only in the
   System keychain do other programs (not just your own user account) trust the
   certificate too.
4. Double-click the certificate in the System keychain, expand **Trust** and set "When
   using this certificate" to **Always Trust**.
5. Close the window – macOS asks for your administrator password again to confirm the
   change.
6. Reload `https://mnemo-chat.local/` in Safari – the security warning disappears.

---

## (Optional) Checking the fingerprint

To make sure you're installing the certificate of **your own** Mnemosyneum server:
double-click the certificate in Keychain Access, expand **Details** and compare the
SHA-256 fingerprint with the value read on your server (see
[TLS/HTTPS and certificates](tls-zertifikate.md#sha-256-fingerprint)). Alternatively
in Terminal:

```bash
openssl x509 -in ~/Downloads/root.crt -noout -fingerprint -sha256
```

---

## Verification

`https://mnemo-chat.local/` (or any other Mnemosyneum address) loads in Safari without
a security warning, with a closed padlock.

---

## Common problems

- **The warning remains after step 6:** check that the certificate really is in the
  **System** keychain (not "login") and that "Always Trust" (not just "Use System
  Defaults") is set.
- **Chrome/Firefox still warn, Safari doesn't:** Chrome on macOS uses the same system
  keychain as Safari – check that you fully restarted the browser after installing
  (not just closed the window). Firefox has its **own** certificate store by default,
  independent of the system – see "Firefox: own certificate store" below.
- **`…/downloads/root.crt` shows an error page instead of the certificate file:** the
  Mnemosyneum proxy (`mnemo-proxy`) isn't running or was just restarted.
- **The certificate changes again after a few hours:** normal – only the short-lived
  certificate actually in use is renewed continuously; the trusted **root**
  certificate stays unaffected.

### Firefox: own certificate store

By default Firefox does **not** use the macOS system keychain but its own certificate
store:

1. Firefox → Settings → Privacy & Security → at the very bottom **Certificates → View
   Certificates**.
2. Tab **Authorities** → **Import** → choose the downloaded `root.crt`.
3. Tick "Trust this CA to identify websites".

---

## Undo

Open Keychain Access, search for the certificate ("Caddy Local Authority …") and delete
it there (administrator password required). For Firefox: View Certificates →
Authorities → select the certificate → Delete.

---

## Further reading

- [TLS/HTTPS and certificates](tls-zertifikate.md) – full background, fingerprint,
  error pictures
- [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md)
- [Certificate on Windows](zertifikat-windows.md)
