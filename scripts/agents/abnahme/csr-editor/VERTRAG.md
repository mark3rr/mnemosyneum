# Abnahme CSR-Editor – Vertrag für `csr.js`

Diese Datei und `abnahme.test.mjs` kommen vom Auftraggeber. Du kannst sie lesen,
aber nicht ändern: geprüft wird mit der Originalfassung außerhalb deines Ordners.
`finish` wird erst angenommen und das Projekt erst veröffentlicht, wenn
`abnahme.test.mjs` grün ist.

Ausgeführt wird mit Node 18 so (im Projektordner):

    node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs

Mit diesem Schalter gibt es `globalThis.crypto` wie im Browser. `csr.js` benutzt
deshalb **nur** `globalThis.crypto` (kein `import "node:crypto"`, kein `window`),
dann läuft derselbe Code im Browser und im Test.

## Wichtige Fallen (in der Referenz geprüft)

- `package.json` mit `{"type": "module"}` im Projektordner, sonst lädt Node `csr.js` nicht als ES-Modul.
- PKI.js findet `globalThis.crypto` nicht von selbst. Ganz oben in `csr.js`:
  `pkijs.setEngine("csr", new pkijs.CryptoEngine({ name: "csr", crypto: globalThis.crypto }));`
- SANs: `extension.parsedValue.altNames` (nicht `names`); IP (Typ 7) ist ein OctetString mit 4 Bytes.
- Neues Subjekt: PKI.js schreibt alle Felder in EIN RDN („CN=a+O=b“). Jedes Feld als eigenes
  `asn1js.Set` bauen, die `Sequence` mit `toBER()` kodieren und mit
  `new pkijs.RelativeDistinguishedNames({ schema: asn1js.fromBER(ber).result })` zuweisen.
- C als `PrintableString`, emailAddress als `IA5String`, Rest `Utf8String`.

## Exporte von `csr.js` (ES-Modul, im Projektordner)

Alle Funktionen sind `async`. PEM-Texte sind Strings mit `-----BEGIN ...-----`.

| Export | Ergebnis |
|---|---|
| `parseCsr(pem)` | `CsrInfo` (unten); wirft `Error` bei kaputtem PEM oder wenn es kein CSR ist |
| `generateKeyPair(spec)` | `CryptoKeyPair`; `spec` = `{type:"RSA", bits:2048\|3072\|4096}` oder `{type:"EC", curve:"P-256"\|"P-384"}` |
| `importPrivateKey(pem)` | `CryptoKeyPair` aus einem PKCS#8-PEM (`BEGIN PRIVATE KEY`), RSA oder EC; der öffentliche Schlüssel wird daraus abgeleitet |
| `keyMatchesCsr(keyPair, csrPem)` | `true`, wenn der öffentliche Schlüssel des Paars der im CSR ist |
| `createCsr(daten, keyPair)` | neuer CSR als PEM (`BEGIN CERTIFICATE REQUEST`), signiert mit SHA-256 |
| `exportPrivateKeyPem(privateKey)` | PKCS#8-PEM (`BEGIN PRIVATE KEY`) |

Schlüssel müssen exportierbar erzeugt/importiert werden (`extractable: true`).

### `CsrInfo` (Ergebnis von `parseCsr`)

```js
{
  subject: { C: "", ST: "", L: "", O: "", OU: [], CN: "", emailAddress: "" },
  sans: [ { type: "dns" | "ip" | "email", value: "..." } ],   // Reihenfolge wie im CSR
  publicKey: { type: "RSA", bits: 2048 } | { type: "EC", curve: "P-256" | "P-384" },
  signatureValid: true | false,
  signatureAlgorithm: "...",          // Name oder OID aus req.signatureAlgorithm.algorithmId, z. B.
                                      // "sha256WithRSAEncryption" / "1.2.840.113549.1.1.11"; nie "unknown"
  extensions: [ "2.5.29.15", ... ]    // OIDs aller Erweiterungen AUSSER subjectAltName (2.5.29.17)
}
```

Fehlende Subjekt-Felder sind `""`, `OU` ist immer ein Array. Texte sind
UTF-8-dekodiert (Umlaute). IP-Adressen als Text (`"192.0.2.10"`).

### `daten` (Eingabe von `createCsr`)

Dieselbe Form wie `subject` und `sans` oben: `{ subject: {...}, sans: [...] }`.
Leere Felder (`""`, leeres `OU`) kommen nicht in den CSR. Sind `sans` leer,
gibt es keine subjectAltName-Erweiterung.

## Die Webseite (Abschnitt Oberfläche)

`index.html` lädt `ui.js` als Modul (`<script type="module" src="./ui.js">`).
`ui.js` benutzt die Funktionen aus `./csr.js`. Alle Pfade sind relativ, es gibt kein CDN.

Die Tests „Oberfläche: …“ öffnen die Seite in Chromium, klicken sie durch und
prüfen jede heruntergeladene Datei mit openssl. Dafür braucht die Seite genau diese
IDs und Klassen:

| Element | Bedeutung |
|---|---|
| `textarea#csr-eingabe` | Hier wird der CSR als PEM eingefügt. |
| `button#aufteilen` | Liest den CSR mit `parseCsr` und füllt die Felder unten. Vorherige Werte werden dabei ersetzt. |
| `input#feld-C`, `#feld-ST`, `#feld-L`, `#feld-O`, `#feld-CN`, `#feld-emailAddress` | Bearbeitbare Subjekt-Felder. Ein leeres Feld kommt nicht in den CSR. |
| `input#feld-OU` | Mehrere OU, getrennt durch Komma und Leerzeichen, z. B. `IT, Web`. Beim Erzeugen wird am Komma getrennt. |
| `#sans` mit einer Zeile `.san` je SAN | Jede Zeile enthält `select.san-typ` (Werte `dns`, `ip`, `email`), `input.san-wert` und `button.san-entfernen`. Die Reihenfolge ist die aus dem CSR. |
| `button#san-hinzufuegen` | Hängt eine leere `.san`-Zeile ans Ende. |
| `#info-signatur` | `gültig` oder `ungültig`, je nach `signatureValid`. |
| `#info-schluessel` | z. B. `RSA 2048` oder `EC P-256`. |
| `#info-algorithmus` | Der Signaturalgorithmus, z. B. `sha256WithRSAEncryption` oder die OID, nie `unknown`. |
| `input[name=modus][value=neu]` und `[value=vorhanden]` | Radio-Buttons: Modus A (neuer Schlüssel) oder Modus B (vorhandener Schlüssel). |
| `select#schluessel-typ` | Werte `RSA-2048`, `RSA-3072`, `RSA-4096`, `EC-P-256`, `EC-P-384` (Modus A). |
| `textarea#schluessel-eingabe` | Hier wird der PKCS#8-Schlüssel eingefügt (Modus B). |
| `#schluessel-status` | Nach „Erzeugen“ in Modus B: `Schlüssel passt zum CSR`, wenn er zum eingelesenen CSR passt (`keyMatchesCsr`), sonst ein Text mit `passt nicht`. |
| `button#erzeugen` | Erzeugt mit `createCsr` einen CSR aus den aktuellen Feldern und schreibt das PEM nach `#ergebnis`. |
| `#ergebnis` | `textarea` oder `pre` mit dem neuen CSR. |
| `#download-csr` | Ein Klick lädt den neuen CSR herunter (`<a download>` mit Blob-URL). |
| `#download-key` | Ein Klick lädt in Modus A den neuen privaten Schlüssel herunter (PKCS#8). |
| `#fehler` | Fehlermeldungen als Text, z. B. bei kaputtem PEM. Bei Erfolg ist das Feld leer. Kein `alert()`. |

Die Seite darf keine JavaScript-Fehler werfen. Die Tests laufen ohne Netz gegen
`http://127.0.0.1:<port>/index.html`, ausgeliefert aus dem Projektordner.
