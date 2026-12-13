# CSR editor

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/csr-editor.md)

Read, check, edit and re-sign a certificate signing request (CSR) in the
browser – no server in between: the private key never leaves your device.

---

## Goal

After this article you can split a CSR (fields, alternative names, key,
signature), change it and download it as a new PEM file – with a new key or
your existing one.

---

## Requirements

- You are on the home network or connected via VPN.
- A CSR in PEM format (starts with `-----BEGIN CERTIFICATE REQUEST-----`).
- For "existing key": the private key as PKCS#8 PEM
  (`-----BEGIN PRIVATE KEY-----`). Older formats are converted with
  `openssl pkcs8 -topk8 -nocrypt -in old.key -out new.key`.

---

## Step by step

1. Open the **"CSR editor"** tile on the dashboard (group System) or go to
   `https://mnemosyneum.fritz.box:1443/csr-editor/`.
2. Paste the CSR into the top field and click **"Aufteilen"** (split). Shown are:
   whether the signature is valid, key type and size, algorithm, the subject
   fields and the alternative names (DNS, IP, e-mail).
3. Change fields: empty fields are left out, OU may hold several values
   (comma-separated), umlauts work. Maintain alternative names with
   **"SAN hinzufügen"** (add) and **"Entfernen"** (remove).
4. **Choose the mode:**
   - **New key:** pick the type (RSA 2048/3072/4096, EC P-256/P-384).
   - **Existing key:** paste the private key. The page checks whether it
     matches the CSR ("Schlüssel passt zum CSR").
5. Click **"Erzeugen"** (create) and download the new CSR – with a new key also
   the key.

---

## Verification

```bash
openssl req -in new.csr -noout -verify -subject
```

reports `verify OK` and the subject as you entered it.

---

## Common problems

- **"Fehler beim Parsen: Invalid CSR"** (or "… Failed to parse CSR"): the
  BEGIN/END line is missing, the text is cut off, or it is a certificate rather
  than a request (`BEGIN CERTIFICATE`).
- **"Bitte laden Sie zuerst einen CSR mit "Aufteilen"" (split a CSR first):** a
  CSR must be split before "Erzeugen" – even if you only want to create a new one.
- **"passt nicht" (does not match) with an existing key** (instead of
  "Schlüssel passt zum CSR"): the key belongs to a
  different CSR. Compare `openssl req -in old.csr -noout -pubkey` with
  `openssl pkey -in old.key -pubout`.
- **"Fehler beim Importieren des Schlüssels: Invalid private key PEM":** the key is
  not PKCS#8 (`BEGIN RSA PRIVATE KEY`, `BEGIN EC PRIVATE KEY`) – convert it first
  (see prerequisites).
- **The downloaded key is unencrypted.** Store it safely, do not e-mail it; if
  needed encrypt it with `openssl pkcs8 -topk8 -v2 aes-256-cbc`.

---

## Undo

Not applicable, because the page stores nothing on the server. Delete downloaded
files; the original CSR stays unchanged.

---

## Further reading

- [Local agent](../06-mnemo/lokaler-agent.md) – the editor was built by the local
  coding agent against fixed acceptance tests
- Technical: `services/system/mnemo-tools/csr-editor/LIESMICH.md`, ADR-0141
