# CSR editor

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/csr-editor.md)

Split an `openssl req` command as you would type it on the command line in the browser,
edit the fields and download the CSR as PEM (Base64) and optionally the private key –
without a server: the key never leaves your device.

---

## Goal

After this article you turn an openssl command into a finished CSR, even if you change
names, alternative names or the key type first.

---

## Requirements

- You are on the home network or connected via VPN.
- An `openssl req` command, e.g.

  ```bash
  openssl req -new -newkey rsa:2048 -nodes -keyout server.key -out server.csr \
    -subj "/C=DE/ST=Sachsen/L=Dresden/O=Firma GmbH/OU=IT/CN=www.example.de/emailAddress=admin@example.de" \
    -addext "subjectAltName=DNS:www.example.de,DNS:example.de,IP:192.0.2.10"
  ```

- For an existing key (`-key file.key`): the key as PKCS#8 PEM (`BEGIN PRIVATE KEY`).
  Older formats are converted with `openssl pkcs8 -topk8 -nocrypt -in old.key -out new.key`.

---

## Step by step

1. Open the **"CSR editor"** tile on the dashboard (group System) or go to
   `https://mnemosyneum.fritz.box:1443/csr-editor/`.
2. Paste the command into the top field – multi-line with `\` is fine – and click
   **"Zerlegen"** (split). The fields C, ST, L, O, OU, CN, e-mail, the alternative names
   and the key type are filled in.
3. Change fields: empty fields are left out, separate several OU with commas. Maintain
   alternative names with **"SAN hinzufügen"** (add) and **"Entfernen"** (remove). You
   can switch the key type (RSA 2048/3072/4096, EC P-256/P-384).
4. With `-key`, **"Vorhandener Schlüssel"** (existing key) is selected: paste the key.
5. **"CSR erzeugen"** (create) – the CSR appears under "Ergebnis". **"CSR herunterladen"**
   saves it under the name from `-out`, **"Schlüssel herunterladen"** the new key under
   the name from `-keyout`.

---

## Verification

```bash
openssl req -in server.csr -noout -verify -subject
openssl req -in server.csr -noout -pubkey | diff - <(openssl pkey -in server.key -pubout) && echo matches
```

reports `verify OK`, your subject and `matches`.

---

## Common problems

- **"Der Befehl muss mit openssl req beginnen"** or similar: e.g. an `openssl x509`
  command was pasted.
- **Message naming an option, e.g. `-config`:** that option is not supported. Supported
  are `-new -newkey -pkeyopt -key -keyout -out -subj -addext -nodes -noenc
  -sha256/384/512 -utf8 -batch`.
- **Message "Es fehlt -newkey oder -key":** the key part is missing in the command.
- **Message "Es fehlt eine Identität …":** the command has neither `-subj` nor an
  `-addext "subjectAltName=…"`. A command **with only a SAN** (no `-subj`) is valid and
  supported – the subject is then left empty.
- **Other `-addext` values** (e.g. `keyUsage`) are not applied; signing is always SHA-256.
- **"Schlüssel ungültig" (key invalid):** the pasted key is not PKCS#8 – convert it first.
- **The downloaded key is unencrypted.** Store it safely, do not e-mail it.

---

## Undo

Not applicable, because the page stores nothing on the server. Delete downloaded files.

---

## Download

Two links at the bottom of the page:

- **Single file** (`/csr-editor/csr-editor-standalone.html`): one HTML file with everything
  inside that runs by **double-click** – offline, no server, no Python.
- **Source package** (ZIP, `/csr-editor/csr-editor.zip`): one file per function to
  self-host; also contains the single-file version. It must be served
  (`python3 -m http.server`), since ES modules do not load over `file://`.

---

## Further reading

- [Local agent](../06-mnemo/lokaler-agent.md) – the page was built by the local coding
  agent against fixed acceptance tests
- Technical: `services/system/mnemo-tools/csr-editor/LIESMICH.md`, ADR-0141
