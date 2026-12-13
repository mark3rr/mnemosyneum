# PKI.js-Kurzblatt: einen CSR lesen

Das ist Doku zur Bibliothek in diesem Ordner, kein Projektcode. Jeder Schnipsel
steht lauffähig in `beispiel-lesen.mjs`, geprüft mit Node 18 gegen einen
openssl-CSR. Ausprobieren:

    node --experimental-global-webcrypto vendor/beispiel-lesen.mjs <datei.csr>

```js
import { pkijs, asn1js } from "./pkijs-asn1js.bundle.mjs";

// 1. Engine – einmal, ganz oben. Ohne das ist verify() nie true.
pkijs.setEngine("app", new pkijs.CryptoEngine({ name: "app", crypto: globalThis.crypto }));

// 2. PEM -> DER (ArrayBuffer) -> Objekt
const asn1 = asn1js.fromBER(der);               // der: ArrayBuffer
if (asn1.offset === -1) throw new Error("kein DER");
const req = new pkijs.CertificationRequest({ schema: asn1.result });

// 3. Namensfelder: ein Eintrag je Feld; .type ist der OID-String,
//    der Text steht in .value.valueBlock.value (OU kann mehrfach vorkommen)
for (const tv of req.subject.typesAndValues) tv.type, tv.value.valueBlock.value;
//    C 2.5.4.6, ST 2.5.4.8, L 2.5.4.7, O 2.5.4.10, OU 2.5.4.11, CN 2.5.4.3,
//    emailAddress 1.2.840.113549.1.9.1

// 4. Erweiterungen stehen im Attribut 1.2.840.113549.1.9.14 (extensionRequest)
const exts = new pkijs.Extensions({ schema: attribut.values[0] }).extensions;
//    e.extnID; subjectAltName = "2.5.29.17", Namen in e.parsedValue.altNames:
//    n.type 1 = E-Mail, 2 = DNS (n.value ist Text), 7 = IP:
//    Array.from(new Uint8Array(n.value.valueBlock.valueHexView)).join(".")

// 5. Öffentlicher Schlüssel
req.subjectPublicKeyInfo.algorithm.algorithmId;  // 1.2.840.113549.1.1.1 RSA, 1.2.840.10045.2.1 EC
req.subjectPublicKeyInfo.algorithm.algorithmParams.valueBlock.toString(); // EC: 1.2.840.10045.3.1.7 = P-256, 1.3.132.0.34 = P-384
//    RSA-Länge: Bytes von subjectPublicKeyInfo.parsedKey.modulus.valueBlock.valueHexView
//    ohne führende 0x00, mal 8

// 5b. Signaturalgorithmus (für signatureAlgorithm)
req.signatureAlgorithm.algorithmId;  // Signatur: 1.2.840.113549.1.1.11 sha256WithRSAEncryption,
                                     // 1.2.840.10045.4.3.2 ecdsa-with-SHA256, 1.2.840.10045.4.3.3 ecdsa-with-SHA384

// 6. Signatur prüfen (braucht 1.)
await req.verify();                               // true / false
```

Erwartete Ausgabe von `beispiel-lesen.mjs` für
`-subj "/C=DE/O=Bäckerei/OU=A/OU=B/CN=x.test"` mit `DNS:x.test,IP:10.1.2.3` und keyUsage:

    Feld 2.5.4.6 "DE"
    Feld 2.5.4.10 "Bäckerei"
    Feld 2.5.4.11 "A"
    Feld 2.5.4.11 "B"
    Feld 2.5.4.3 "x.test"
    Erweiterung 2.5.29.17
      Name 2 x.test
      Name 7 10.1.2.3
    Erweiterung 2.5.29.15
    Algorithmus 1.2.840.10045.2.1
    Kurve 1.2.840.10045.3.1.7
    Signatur gültig true

## Einen CSR schreiben

Lauffähig in `beispiel-schreiben.mjs` (geprüft mit Node 18; openssl: „verify OK“,
Subjekt `CN=beispiel.test,O=Bäckerei,C=DE`, SANs `DNS:beispiel.test, IP Address:192.0.2.1`,
der exportierte Schlüssel passt zum CSR):

    node --experimental-global-webcrypto vendor/beispiel-schreiben.mjs > neu.csr 2> neu.key
    openssl req -in neu.csr -noout -verify -text

Die Schritte darin: Engine – Schlüsselpaar (`extractable: true`) – Subjekt mit
einem SET je Feld über den BER-Umweg (sonst „CN=a+O=b“) – `subjectPublicKeyInfo.importKey` –
SAN als extensionRequest-Attribut – `sign(privateKey, "SHA-256")` – DER zu PEM –
Schlüssel als PKCS#8 (`exportKey("pkcs8", …)`).

## Einen vorhandenen Schlüssel benutzen (importieren, prüfen, neu signieren)

Lauffähig in `beispiel-schluessel.mjs`. Geprüft mit openssl-Schlüsseln RSA 2048, EC P-256 und
EC P-384: „passt: true“, der neu signierte CSR besteht `openssl req -verify`, der öffentliche
Schlüssel ist identisch, und ein falscher Schlüssel ergibt „passt: false“.

    node --experimental-global-webcrypto vendor/beispiel-schluessel.mjs schluessel.pem antrag.csr > neu.csr
    openssl req -in neu.csr -noout -verify

Die Schritte darin:
- Den Algorithmus aus dem PKCS#8 selbst lesen, mit `new pkijs.PrivateKeyInfo(...)` und `privateKeyAlgorithm.algorithmId`:
  - RSA → `{name:"RSASSA-PKCS1-v1_5", hash:"SHA-256"}`.
  - EC → Kurven-OID aus `algorithmParams` (P-256 = 1.2.840.10045.3.1.7, P-384 = 1.3.132.0.34) → `{name:"ECDSA", namedCurve}`.
- `importKey("pkcs8", …, alg, true, ["sign"])`.
- Den öffentlichen Schlüssel ableiten: Als JWK exportieren, `d, p, q, dp, dq, qi` löschen und als `["verify"]` wieder importieren. WebCrypto hat dafür keine eigene Funktion.
- Prüfen, ob der Schlüssel passt: `exportKey("spki", publicKey)` Byte für Byte mit `csr.subjectPublicKeyInfo.toSchema().toBER(false)` vergleichen.
- Neu signieren mit `csr.sign(privateKey, "SHA-256")`.

`BEGIN EC PRIVATE KEY` oder `BEGIN RSA PRIVATE KEY` ist kein PKCS#8. Umwandeln mit
`openssl pkcs8 -topk8 -nocrypt -in alt.key -out neu.key`.
