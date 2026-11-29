# Installing the Mnemosyneum certificate on Windows

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/zertifikat-windows.md)

How to teach your Windows PC once to trust the Mnemosyneum server – required for a
connection without any security warning.

---

## Goal

After this article Edge and Chrome on your Windows PC no longer show a security
warning when you open a Mnemosyneum address.

---

## Requirements

- The PC is on the same home network (Wi-Fi/cable) as the Mnemosyneum server.
- You know an address of the server, e.g. `https://mnemo-chat.local/` or
  `https://<server-ip>/`.
- Administrator rights on the PC (for installing into the **local computer**
  certificate store below – recommended so that all user accounts and all browsers
  trust the certificate).
- This step is needed **once per PC**, not per service.

**Why this is needed:** Mnemosyneum has no public internet address and therefore
issues its own HTTPS certificate instead of getting one from a publicly known
certificate authority. For your PC to accept it, it must trust this self-hosted
certificate authority (CA) once. Full background:
[TLS/HTTPS and certificates](tls-zertifikate.md).

**Note on `mnemo-*.local` addresses:** Windows doesn't always resolve `.local` names
automatically like iPhone/Mac (no native Bonjour) – if it doesn't work for you, use
the IP address instead (`https://<server-ip>/` etc.). Certificate trust itself is
independent of this and works the same for both address forms.

---

## Step by step (recommended: double-click wizard)

1. Open in Edge or Chrome: `https://<server-ip>/downloads/root.crt` (or the
   `mnemo-chat.local` address if it resolves for you). The file `root.crt` lands in
   the Downloads folder.
2. Open the Downloads folder, **right-click** `root.crt` → **Install Certificate…**
   (on some Windows versions: double-click the file, then click **Install
   Certificate…** in the window that opens).
3. The **Certificate Import Wizard** opens. Choose **Local Machine** (not "Current
   User") – this requires a User Account Control (UAC) confirmation and makes sure
   every user account on this PC trusts the certificate, not just yours.
4. Choose **Place all certificates in the following store** → **Browse…** →
   **Trusted Root Certification Authorities** → OK → Next → Finish.
5. Windows shows a security warning ("Do you want to install this certificate?") with
   the certificate's thumbprint – **worth a look here** (see "Checking the
   fingerprint" below) before confirming with **Yes**.
6. Fully restart Edge/Chrome (not just close the window) and reload
   `https://mnemo-chat.local/` or `https://<server-ip>/` – the security warning
   disappears.

---

## Alternative: PowerShell/command prompt (for administrators)

As an alternative to the wizard, e.g. for setting up several PCs automatically, in an
**elevated** (run as administrator) command prompt:

```cmd
certutil -addstore -f "ROOT" %USERPROFILE%\Downloads\root.crt
```

Remove (if needed):

```cmd
certutil -delstore "ROOT" "Caddy Local Authority - 2026 ECC Root"
```

(Adjust the year in the name to your certificate.)

---

## Checking the fingerprint

To make sure you're installing the certificate of **your own** Mnemosyneum server,
compare the SHA-256 fingerprint with the value read on your server (see
[TLS/HTTPS and certificates](tls-zertifikate.md#sha-256-fingerprint)).

**Important before you try:** the downloaded `root.crt` file is **Base64 text** (PEM
format), not a pure binary file. `certutil -hashfile root.crt SHA256` (or any general
file hash tool) computes the hash **of the text file itself**, not of the certificate
inside – the result does **not** match the fingerprint, although both are "correct"
(different things are hashed). No reason to worry, but a common point of confusion.

**Correct way** – in PowerShell (actually parses the certificate before hashing):

```powershell
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2("$env:USERPROFILE\Downloads\root.crt")
$cert.GetCertHashString("SHA256")
```

The result should match the fingerprint exactly (without colons, in capitals).

---

## Verification

`https://mnemo-chat.local/` or `https://<server-ip>/` loads in Edge/Chrome without a
security warning, with a closed padlock in the address bar.

---

## Common problems

- **The warning remains although the certificate was installed:** check that it
  really ended up under **Local Machine** (not just "Current User") in the store
  **Trusted Root Certification Authorities** – open `certmgr.msc` (current user) or
  `certlm.msc` (local machine, requires administrator rights) and search for "Caddy
  Local Authority …".
- **Firefox still warns, Edge/Chrome don't:** Firefox does **not** use the Windows
  certificate store by default but its own. Firefox → Settings → Privacy & Security →
  **Certificates → View Certificates** → Authorities → **Import** → choose `root.crt`
  → tick "Trust this CA to identify websites".
- **`mnemo-chat.local` (or another `.local` name) doesn't open at all ("server not
  found"):** Windows doesn't always resolve `.local` mDNS names – use the IP address
  instead. This only affects name resolution, not certificate trust.
- **`…/downloads/root.crt` shows an error page instead of the certificate file:** the
  Mnemosyneum proxy (`mnemo-proxy`) isn't running or was just restarted.
- **The computed fingerprint doesn't match:** see the note under "Checking the
  fingerprint" above about file hash vs. certificate fingerprint before assuming a
  real problem.

---

## Undo

Open `certmgr.msc` (current user) or `certlm.msc` (local machine, administrator rights
needed) → **Trusted Root Certification Authorities → Certificates** → find "Caddy
Local Authority …" → right-click → **Delete**. For Firefox: View Certificates →
Authorities → select the certificate → Delete.

---

## Further reading

- [TLS/HTTPS and certificates](tls-zertifikate.md) – full background, fingerprint,
  error pictures
- [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md)
- [Certificate on macOS](zertifikat-macos.md)
